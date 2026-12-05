"""Run the saved Postman regression against a disposable Hub and a local source simulation.

First: postman simulation run postman/simulations/embed-assistants.sim.yaml --port 19451 --no-history
Then: backend/.venv/Scripts/python scripts/verify_embed_staging.py --source-url http://127.0.0.1:19451/source

No development/production configuration or database is read or modified. The
model is scripted; upstream HTTP uses the actual pinned transport and real sockets.
"""

import argparse
import copy
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(1, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-url", default="http://127.0.0.1:19451/source")
    args = parser.parse_args()
    source = urlsplit(args.source_url)
    if source.scheme != "http" or source.hostname != "127.0.0.1" or not source.port:
        raise SystemExit("Only a local 127.0.0.1 simulation URL is accepted")
    password = secrets.token_urlsafe(24)
    os.environ.update({
        "ENVIRONMENT": "test", "DATABASE_URL": "sqlite+pysqlite:///:memory:",
        "SECRET_ENCRYPTION_KEY": "WyzcJBTgZUDuBhqKXe8GWpoJSvp2nR5J9ag3X5fMf5g=",
        "SESSION_SIGNING_KEY": secrets.token_urlsafe(32), "ADMIN_INITIAL_PASSWORD": password,
        "MFA_REQUIRED": "false", "COOKIE_SECURE": "false", "ALLOW_INSECURE_HTTP": "true",
        "EGRESS_ALLOW_LOOPBACK": "true", "EGRESS_ALLOWED_HOSTS": "127.0.0.1",
        "EGRESS_ALLOWED_PORTS": str(source.port), "ALLOWED_HOSTS": "127.0.0.1",
        "ALLOWED_ORIGINS": "http://127.0.0.1:8000", "ANTHROPIC_API_KEY": "fixture-key",
        "REDIS_URL": "", "SECRET_ENCRYPTION_KEY_PREVIOUS": "", "COOKIE_NAME": "hub_session",
        "MCP_PUBLIC_URL": "http://127.0.0.1:8000/mcp", "MCP_ISSUER_URL": "http://127.0.0.1:8000",
        "LOG_LEVEL": "ERROR", "PURGE_INTERVAL_HOURS": "0",
    })
    import httpx
    import uvicorn
    import yaml
    from app.config import Settings

    Settings.model_config["env_file"] = None

    from app.chat import providers
    from app.main import create_app
    from app.persistence import session as db_session
    from app.persistence.base import Base
    from app.persistence.models import AdminUser
    from app.security.passwords import hash_password
    from tests.integration.test_embed_assistants import SPEC

    class Scripted(providers.Conversation):
        def __init__(self, write):
            self.names, self.index, self.write = {}, 0, write

        async def step(self, on_text, *, allow_tools=True):
            self.index += 1
            if self.index == 1:
                return providers.Step(calls=[providers.ToolCall("call_fixture", "shop__management__update" if self.write else "shop__products__list",
                                                               {"id": 1, "status": "active"} if self.write else {})])
            await on_text("Review the action card." if self.write else "Coffee.")
            return providers.Step()

        def add_results(self, results):
            if any(item.is_error for item in results):
                raise RuntimeError("The scripted tool failed: " + results[0].content)

    providers.start = lambda *a, **kw: Scripted("ubah" in kw["messages"][-1]["content"].lower())
    application = create_app()
    Base.metadata.create_all(db_session.engine)
    with db_session.open_session() as db:
        db.add(AdminUser(email="admin@localhost", password_hash=hash_password(password), role="super_admin", is_root=True))
        db.commit()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(application, log_level="error", access_log=False))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("Disposable Hub did not start")
            time.sleep(0.05)
        with httpx.Client(base_url=base, timeout=30) as client:
            response = client.post("/api/admin/v1/auth/login", json={"email": "admin@localhost", "password": password})
            response.raise_for_status()
            csrf = response.json()["data"]["csrf_token"]

            def admin(method, path, body=None):
                response = client.request(method, "/api/admin/v1" + path, headers={"X-CSRF-Token": csrf}, json=body)
                response.raise_for_status()
                return response.json()["data"]

            httpx.post(args.source_url + "/control", json={"role": "owner", "writes": 0, "methods": [], "publicTokenLeaks": 0}).raise_for_status()
            created = admin("POST", "/connectors", {"name": "Shop", "app_key": "shop", "environment": "dev",
                              "base_url": args.source_url, "connector_type": "custom_api", "auth_type": "none"})
            cid = created["id"]
            spec = copy.deepcopy(SPEC)
            for item in spec["sources"].values():
                item["base_url"] = args.source_url
            admin("PUT", f"/connectors/{cid}/custom-api", spec)
            assert admin("POST", f"/connectors/{cid}/test")["status"] == "ok"
            admin("POST", f"/connectors/{cid}/activate")
            admin("PATCH", f"/connectors/{cid}/chat", {"enabled": True})
            customer = admin("PUT", f"/connectors/{cid}/embed", {"enabled": True, "allowed_origins": [base]})
            owner = admin("PUT", f"/connectors/{cid}/embed?audience=admin", {"enabled": True, "allow_actions": True, "allowed_origins": [base]})
            owner_path = "/api/embed/v1/w/" + owner["public_id"]

            def sign_in():
                response = client.post(owner_path + "/sign-in-token", json={"token": "fixture_admin_token_12345678"})
                response.raise_for_status()
                return response.json()["data"]["session"]

            session, other = sign_in(), sign_in()
            headers = {"Authorization": f"Bearer {session}"}
            client.post(owner_path + "/turn", headers=headers, json={"message": "Show products"}).raise_for_status()
            actions = []
            for _ in range(3):
                response = client.post(owner_path + "/turn", headers=headers, json={"message": "Ubah status record"})
                response.raise_for_status()
                blocks = response.text.split("\n\n")
                actions.append(next(json.loads(block.split("data: ", 1)[1])["id"] for block in blocks if block.startswith("event: action\n")))
            assert httpx.get(args.source_url + "/control").json()["writes"] == 0
            guest = client.post("/api/embed/v1/w/" + customer["public_id"] + "/guest-session").json()["data"]["session"]
            values = {"baseUrl": base, "sourceUrl": args.source_url, "connectorId": cid,
                      "customerId": customer["public_id"], "adminId": owner["public_id"],
                      "adminCookie": client.cookies.get("hub_session"), "csrf": csrf,
                      "adminSession": session, "otherSession": other, "guestSession": guest,
                      "actionId": actions[0], "cancelId": actions[1], "revokedId": actions[2]}
            with tempfile.TemporaryDirectory(prefix="hub-embed-staging-") as directory:
                environment = Path(directory) / "local.environment.yaml"
                environment.write_text(yaml.safe_dump({"name": "Disposable Embed verification", "values": [
                    {"key": key, "value": value, "enabled": True, "type": "default"} for key, value in values.items()]}))
                result = subprocess.run([shutil.which("postman") or "postman", "collection", "run",
                                         str(ROOT / "postman/collections/embed-assistants"), "-e", str(environment),
                                         "--report-events=false"], cwd=ROOT, check=False)
                if result.returncode:
                    raise SystemExit(result.returncode)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


if __name__ == "__main__":
    main()
