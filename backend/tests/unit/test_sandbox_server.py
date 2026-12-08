"""The code sandbox server: runs a script with the attached files, limits it, and answers over its socket.

Linux only (Unix sockets, peer credentials, resource limits); CI runs these. In CI the server is not root,
so jobs run as the same user: the drop to nobody is exercised in the sandbox container itself.
"""

import asyncio
import base64
import sys
import threading

import pytest

if not sys.platform.startswith("linux"):
    pytest.skip("the sandbox runs on Linux", allow_module_level=True)

from app.errors import HubError  # noqa: E402
from app.sandbox import client, server  # noqa: E402


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    # Under /tmp itself: when the tests run as root, jobs run as nobody and must reach the folder.
    monkeypatch.setattr(server, "JOBS", f"/tmp/hub-sandbox-test-{tmp_path.name}")
    yield tmp_path
    import shutil
    shutil.rmtree(server.JOBS, ignore_errors=True)


def test_a_script_reads_the_attached_files(jobs):
    result = server.run_job("import csv\nrows = list(csv.reader(open('harga.csv')))\nprint(sum(int(r[1]) for r in rows[1:]))",
                            [("harga.csv", b"sku,harga\nA,1000\nB,2500\n")], 10)
    assert result["exit_code"] == 0 and result["stdout"].strip() == "3500" and not result["timed_out"]
    # Nothing is left behind.
    import os
    assert os.listdir(server.JOBS) == []


def test_errors_long_output_and_endless_scripts_are_contained(jobs):
    failed = server.run_job("raise ValueError('rusak')", [], 10)
    assert failed["exit_code"] == 1 and "ValueError: rusak" in failed["stderr"]
    flood = server.run_job("print('x' * 200000)", [], 10)
    assert len(flood["stdout"]) == server.MAX_OUTPUT and flood["truncated"]
    endless = server.run_job("while True:\n    pass", [], 1)
    assert endless["timed_out"]
    sleeper = server.run_job("import time\ntime.sleep(30)", [], 1)
    assert sleeper["timed_out"] and sleeper["duration_ms"] < 15000


@pytest.mark.parametrize("body", [
    {"code": ""}, {"code": "x" * (server.MAX_CODE + 1)}, {"code": "print(1)", "timeout": 0},
    {"code": "print(1)", "timeout": server.MAX_TIMEOUT + 1}, {"code": "print(1)", "files": [{"name": "a"}]},
    {"code": "print(1)", "files": [{"name": "a.csv", "data": ""}, {"name": "a.csv", "data": ""}]},
])
def test_malformed_jobs_are_refused(body):
    with pytest.raises(server.JobError):
        server.parse(body)


def test_file_names_cannot_leave_the_job_folder_or_replace_the_script():
    data = base64.b64encode(b"x").decode()
    _code, files, _timeout = server.parse({"code": "print(1)", "files": [
        {"name": "../../etc/passwd", "data": data}, {"name": server.SCRIPT, "data": data}]})
    assert files == [("passwd", b"x"), ("job.py", b"x")]


def test_the_hub_client_talks_to_the_server_over_its_socket(jobs, monkeypatch):
    socket_path = str(jobs / "sandbox.sock")
    monkeypatch.setattr(server, "SOCKET", socket_path)
    running = server.Server(socket_path, server.Handler)
    thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    try:
        result = asyncio.run(client.run(socket_path, "print(open('a.txt').read().upper())", [("a.txt", b"halo")], 10))
        assert result["stdout"].strip() == "HALO"
        with pytest.raises(HubError) as caught:
            asyncio.run(client.run(socket_path, "print(1)", [("a", b"1"), ("a", b"2")], 10))
        assert caught.value.code == "VALIDATION_FAILED"
    finally:
        running.shutdown()
        running.server_close()
    with pytest.raises(HubError) as caught:
        asyncio.run(client.run(socket_path, "print(1)", [], 10))
    assert caught.value.code == "SANDBOX_UNAVAILABLE"


def test_files_saved_in_out_come_back_but_links_pipes_and_other_types_do_not(jobs):
    code = (
        "import os\n"
        "open('out/laporan.docx', 'wb').write(b'PK docx')\n"
        "open('out/grafik.png', 'wb').write(bytes([137]) + b'PNG')\n"
        "open('out/virus.exe', 'wb').write(b'MZ')\n"
        "open('out/.hidden.csv', 'w').write('a')\n"
        "os.symlink('/etc/passwd', 'out/passwd.txt')\n"
        "os.mkfifo('out/pipe.csv')\n"
        "open('secret.txt', 'w').write('x')\n"
        "os.link('secret.txt', 'out/linked.txt')\n"
    )
    result = server.run_job(code, [], 10)
    assert result["exit_code"] == 0, result["stderr"]
    returned = {item["name"]: base64.b64decode(item["data"]) for item in result["files"]}
    assert returned == {"grafik.png": b"\x89PNG", "laporan.docx": b"PK docx"}
    skipped = " ".join(result["files_skipped"])
    for name in ("virus.exe", ".hidden.csv", "passwd.txt", "pipe.csv", "linked.txt"):
        assert name in skipped


def test_a_job_that_swaps_out_for_a_link_returns_nothing(jobs):
    result = server.run_job("import os, shutil\nshutil.rmtree('out')\nos.symlink('/etc', 'out')", [], 10)
    assert result["files"] == [] and result["exit_code"] == 0
