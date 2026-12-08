"""The code sandbox: runs Python the chat assistant wrote, one job at a time, in a container of its own.

Start it with `python -m app.sandbox.server` in a container that has no network (network_mode: none), a
read-only root file system, a tmpfs /tmp, and only the SETUID, SETGID and KILL capabilities. It runs as
root only to hand each job to an unprivileged user (nobody), kill whatever the job left running and clean
up after it. The Hub reaches it through a Unix socket on a volume the two containers share; connections
from the job user itself are refused.

Every job gets a fresh folder with the user's attached files, CPU, memory, file-size and process limits and
a wall-clock timeout. Only the first part of stdout and stderr comes back, with the files the script saved in
its out/ folder (documents, sheets, images; a few, size-capped). Uses the standard library only.
"""

import base64
import binascii
import json
import os
import re
import resource
import shutil
import signal
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler

SOCKET = os.environ.get("SANDBOX_SOCKET", "/run/sandbox/sandbox.sock")
JOBS = os.environ.get("SANDBOX_JOBS", "/tmp/jobs")
NOBODY = 65534
MAX_REQUEST = 16 * 1024 * 1024
MAX_CODE = 20_000
MAX_FILES = 5
MAX_OUTPUT = 40_000
MAX_TIMEOUT = 60
MEMORY = 1024 * 1024 * 1024
FILE_SIZE = 32 * 1024 * 1024
SCRIPT = ".job.py"
# Files the script leaves in out/ go back to the user.
OUT = "out"
OUT_TYPES = (".docx", ".xlsx", ".pptx", ".pdf", ".csv", ".txt", ".json", ".md", ".png", ".jpg", ".jpeg")
MAX_OUT_FILES = 5
MAX_OUT_BYTES = 5 * 1024 * 1024
MAX_OUT_TOTAL = 12 * 1024 * 1024
NAME_RE = re.compile(r"[^\w.\- ()]+", re.UNICODE)
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8",
       "MPLBACKEND": "Agg", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}


class JobError(Exception):
    pass


def _privileged() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def _demote(timeout: int):
    """Runs in the child before exec: drop to nobody (when started as root) and apply the limits."""

    def apply():
        if _privileged():
            os.setgroups([])
            os.setgid(NOBODY)
            os.setuid(NOBODY)
        resource.setrlimit(resource.RLIMIT_CPU, (timeout, timeout + 1))
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_SIZE, FILE_SIZE))
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if _privileged() or os.getuid() == NOBODY:
            resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))

    return apply


def _reap() -> None:
    """Collect finished processes. The server adopts orphaned job processes, so it must reap them, or they stay
    as zombies that still count against the job user's process limit."""

    while True:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            return


def _alive(entry: str) -> bool:
    try:
        with open(f"/proc/{entry}/stat", "rb") as handle:
            return handle.read().rsplit(b")", 1)[-1].split()[0] != b"Z"
    except (OSError, IndexError):
        return False


def _kill_strays() -> None:
    """Kill every process of the job user: a job may fork into the background or start a new session."""

    if not _privileged():
        return
    for _ in range(40):
        found = False
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                if os.stat(f"/proc/{entry}").st_uid != NOBODY or not _alive(entry):
                    continue
                found = True
                os.kill(int(entry), signal.SIGKILL)
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
        _reap()
        if not found:
            return
        time.sleep(0.05)


def _clean(work: str) -> bool:
    """Remove the job folder. Files the job made belong to nobody, so nobody deletes them first."""

    if _privileged():
        subprocess.run([sys.executable, "-I", "-c",
                        "import os, shutil, sys\n"
                        "for name in os.listdir(sys.argv[1]):\n"
                        "    path = os.path.join(sys.argv[1], name)\n"
                        "    if os.path.isdir(path) and not os.path.islink(path):\n"
                        "        shutil.rmtree(path, ignore_errors=True)\n"
                        "    else:\n"
                        "        os.unlink(path)\n", work],
                       preexec_fn=_demote(10), env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=30, check=False)
    shutil.rmtree(work, ignore_errors=True)
    return not os.path.exists(work)


def _read(path: str) -> tuple[str, bool]:
    with open(path, "rb") as handle:
        data = handle.read(MAX_OUTPUT * 4 + 1)
    text = data.decode("utf-8", "replace")
    cut = len(text) > MAX_OUTPUT or len(data) > MAX_OUTPUT * 4
    return text[:MAX_OUTPUT], cut


def _outputs(work: str) -> tuple[list[dict], list[str]]:
    """The files the job saved in out/. The job owns that folder, so nothing in it is trusted: the folder and
    each file are opened without following links, and only plain files of the job user with a single link are
    read (no device, pipe, symlink or hard link to someone else's file)."""

    files, skipped, total = [], [], 0
    try:
        folder = os.open(os.path.join(work, OUT), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return files, skipped
    try:
        for name in sorted(os.listdir(folder))[:50]:
            if name.startswith(".") or not name.lower().endswith(OUT_TYPES) or len(name) > 100:
                skipped.append(f"{name[:100]}: not a document, sheet or image type that can be sent")
                continue
            if len(files) >= MAX_OUT_FILES:
                skipped.append(f"{name}: at most {MAX_OUT_FILES} files")
                continue
            try:
                handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            except OSError:
                skipped.append(f"{name}: could not be read")
                continue
            try:
                info = os.fstat(handle)
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or (_privileged() and info.st_uid != NOBODY)):
                    skipped.append(f"{name}: not a plain file")
                    continue
                if info.st_size > MAX_OUT_BYTES or total + info.st_size > MAX_OUT_TOTAL:
                    skipped.append(f"{name}: larger than {MAX_OUT_BYTES // (1024 * 1024)} MB")
                    continue
                data = b""
                while len(data) <= info.st_size:
                    chunk = os.read(handle, 1024 * 1024)
                    if not chunk:
                        break
                    data += chunk
                if not data or len(data) > MAX_OUT_BYTES:
                    skipped.append(f"{name}: empty or too large")
                    continue
                total += len(data)
                files.append({"name": _name(name), "data": base64.b64encode(data).decode("ascii")})
            finally:
                os.close(handle)
    finally:
        os.close(folder)
    return files, skipped


def _name(value) -> str:
    name = NAME_RE.sub("_", str(value or "").replace("\\", "/").rsplit("/", 1)[-1]).strip(" .")[:100]
    # Leading dots go, so no file can be the script (.job.py) or hidden.
    if not name:
        raise JobError("A file name is invalid")
    return name


def run_job(code: str, files: list[tuple[str, bytes]], timeout: int) -> dict:
    """Run one script. Returns exit_code, stdout, stderr, timed_out and the time it took."""

    os.makedirs(JOBS, mode=0o711, exist_ok=True)
    work = tempfile.mkdtemp(prefix="job-", dir=JOBS)
    logs = tempfile.mkdtemp(prefix="out-", dir=JOBS)
    started = time.monotonic()
    try:
        # The job user writes here; the logs folder stays the server's own.
        os.chmod(work, 0o777)
        os.mkdir(os.path.join(work, OUT))
        os.chmod(os.path.join(work, OUT), 0o777)
        for name, data in files:
            path = os.path.join(work, name)
            with open(path, "wb") as handle:
                handle.write(data)
            os.chmod(path, 0o644)
        script = os.path.join(work, SCRIPT)
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(code)
        os.chmod(script, 0o644)
        environment = {**ENV, "HOME": work, "TMPDIR": work, "MPLCONFIGDIR": work}
        timed_out = False
        with open(os.path.join(logs, "stdout"), "wb") as out, open(os.path.join(logs, "stderr"), "wb") as err:
            process = subprocess.Popen([sys.executable, "-I", "-B", SCRIPT], cwd=work, env=environment,
                                       stdin=subprocess.DEVNULL, stdout=out, stderr=err, close_fds=True,
                                       start_new_session=True, preexec_fn=_demote(timeout))
            try:
                exit_code = process.wait(timeout=timeout + 5)
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                exit_code = process.wait()
        # Out of CPU time: the kernel stops it with SIGXCPU (then SIGKILL).
        if exit_code in (-signal.SIGXCPU, -signal.SIGKILL) and time.monotonic() - started >= timeout - 1:
            timed_out = True
        _kill_strays()
        stdout, stdout_cut = _read(os.path.join(logs, "stdout"))
        stderr, stderr_cut = _read(os.path.join(logs, "stderr"))
        files, skipped = _outputs(work)
        return {"exit_code": exit_code, "stdout": stdout, "stderr": stderr, "timed_out": timed_out,
                "truncated": stdout_cut or stderr_cut, "duration_ms": int((time.monotonic() - started) * 1000),
                "files": files, "files_skipped": skipped}
    finally:
        _kill_strays()
        shutil.rmtree(logs, ignore_errors=True)
        if not _clean(work):
            # Something the job left cannot be removed: start over with an empty /tmp.
            Server.restart = True


def parse(body) -> tuple[str, list[tuple[str, bytes]], int]:
    if not isinstance(body, dict) or not isinstance(body.get("code"), str) or not body["code"].strip():
        raise JobError("Send the Python code to run")
    if len(body["code"]) > MAX_CODE:
        raise JobError(f"The code is longer than {MAX_CODE} characters")
    timeout = body.get("timeout", 30)
    if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT:
        raise JobError(f"timeout must be 1 to {MAX_TIMEOUT} seconds")
    raw = body.get("files") or []
    if not isinstance(raw, list) or len(raw) > MAX_FILES:
        raise JobError(f"Send at most {MAX_FILES} files")
    files, seen = [], set()
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("data"), str):
            raise JobError("Each file needs a name and base64 data")
        name = _name(item.get("name"))
        if name in seen:
            raise JobError(f"Two files are named {name}")
        seen.add(name)
        try:
            files.append((name, base64.b64decode(item["data"], validate=True)))
        except (binascii.Error, ValueError) as exc:
            raise JobError(f"{name} is not valid base64 data") from exc
    return body["code"], files, timeout


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "hub-sandbox"

    def log_message(self, format, *args):  # noqa: A002 - the code and its output never reach the logs
        return

    def address_string(self) -> str:
        return "hub"

    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self) -> None:  # noqa: N802
        self._send(200, {"status": "ok"}) if self.path == "/health" else self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/run":
            return self._send(404, {"error": "not found"})
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or not 0 < int(length) <= MAX_REQUEST:
            return self._send(413, {"error": "The request is too large"})
        try:
            code, files, timeout = parse(json.loads(self.rfile.read(int(length))))
        except (JobError, ValueError) as exc:
            return self._send(422, {"error": str(exc)})
        try:
            result = run_job(code, files, timeout)
        except OSError:
            return self._send(500, {"error": "The sandbox could not run the code"})
        self._send(200, result)


class Server(socketserver.UnixStreamServer):
    request_queue_size = 32
    restart = False

    def verify_request(self, request, client_address) -> bool:
        # The job user may reach this socket too; only the Hub (or root) is served.
        try:
            _pid, uid, _gid = struct.unpack("3i", request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                                     struct.calcsize("3i")))
        except (OSError, AttributeError):
            return False
        return uid != NOBODY

    def service_actions(self) -> None:
        if Server.restart:
            # The container restarts with a fresh tmpfs.
            os._exit(3)


def _adopt_orphans() -> None:
    """Become the parent of every process a job leaves behind (PR_SET_CHILD_SUBREAPER), to kill and reap them."""

    try:
        import ctypes

        ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0)
    except (OSError, AttributeError):
        pass


def main() -> None:
    _adopt_orphans()
    folder = os.path.dirname(SOCKET)
    os.makedirs(folder, exist_ok=True)
    if os.path.exists(SOCKET):
        os.unlink(SOCKET)
    os.makedirs(JOBS, mode=0o711, exist_ok=True)
    server = Server(SOCKET, Handler)
    # The Hub runs as another user; the folder itself stays writable by root only.
    os.chmod(SOCKET, 0o666)
    if _privileged():
        os.chmod(folder, 0o755)
    print(f"Sandbox listening on {SOCKET}", flush=True)
    server.serve_forever(poll_interval=1)


if __name__ == "__main__":
    main()
