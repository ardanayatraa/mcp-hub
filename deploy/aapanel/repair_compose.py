"""Operator-only repair of repeated dollar escaping in the dormant ready service.

No Docker commands, database changes, or edits to the original Compose file.
Keep the original frozen document and a private state backup for recovery.
"""

import copy
import json
import os
import re
import sys
import uuid
from pathlib import Path

from deploy import DeploymentError, SHA, atomic_json, locked
from docker_deploy import MAX_COMPOSE_BYTES, private_file, read_frozen_compose


def compact_ready(document):
    result = copy.deepcopy(document)
    ready = result.get("services", {}).get("ready", {})
    command = ready.get("command")
    if (not isinstance(command, list) or len(command) != 3 or command[:2] != ["sh", "-c"]
            or not isinstance(command[2], str)):
        raise DeploymentError("REVIEW_READY_COMMAND_REPAIR_REQUIRED")
    text = command[2]
    runs = list(re.finditer(r"\$+", text))
    # Only the known three display variables may be compacted, never arbitrary
    # shell/secret strings, and never a PID expansion or another application's command.
    names = []
    for match in runs:
        name = re.match(r"[A-Z_]+", text[match.end():match.end()+40])
        count = match.end()-match.start()
        if name is None or count < 2 or count & (count-1):
            raise DeploymentError("REVIEW_READY_COMMAND_REPAIR_REQUIRED")
        names.append(name.group())
    if sorted(names) != ["ADMIN_INITIAL_PASSWORD", "HUB_HTTPS_PORT", "HUB_HTTPS_PORT"]:
        raise DeploymentError("REVIEW_READY_COMMAND_REPAIR_REQUIRED")
    command[2] = re.sub(r"\$+", "$$", text)
    return result


def private_directory(path):
    info = path.stat()
    if path.is_symlink() or not path.is_dir() or info.st_uid != 0 or info.st_mode & 0o022:
        raise DeploymentError("PRIVATE_SERVER_LAYOUT_REQUIRED")


def repair(base):
    base = Path(base)
    if not base.is_absolute():
        raise DeploymentError("ABSOLUTE_SERVER_PATH_REQUIRED")
    private_directory(base)
    shared = base / "shared"
    private_directory(shared)
    with locked(shared / "deploy.lock"):
        state_file = private_file(shared / "docker-state.json")
        state = json.loads(state_file.read_text())
        if not SHA.fullmatch(state.get("current", "")):
            raise DeploymentError("INVALID_DEPLOYMENT_STATE")
        source = private_file(state["compose"])
        if source.parent.resolve() != shared.resolve() or source.stat().st_size > 128*1024**2:
            raise DeploymentError("REVIEW_COMPOSE_REPAIR_REQUIRED")
        original = json.loads(source.read_text())
        compact = compact_ready(original)
        if len(json.dumps(compact).encode()) > MAX_COMPOSE_BYTES:
            raise DeploymentError("OTHER_OVERSIZED_COMPOSE_VALUES_REQUIRE_REVIEW")
        if compact == original:
            return {"status": "already_compact", "bytes": source.stat().st_size}
        identifier = uuid.uuid4().hex
        target = shared / (state["current"] + "-repaired-" + identifier + ".json")
        backup = shared / ("docker-state-before-repair-" + identifier + ".json")
        atomic_json(target, compact)
        read_frozen_compose(target, original.get("name"))
        atomic_json(backup, state)
        # Switch the pointer only after the repaired document and backup exist.
        # The old document, images, database, and running containers stay untouched.
        atomic_json(state_file, {**state, "compose": str(target)})
        return {"status": "repaired", "before_bytes": source.stat().st_size,
                "after_bytes": target.stat().st_size, "current": state["current"]}


if __name__ == "__main__":
    try:
        if os.name != "posix" or os.geteuid() != 0 or len(sys.argv) != 2:
            raise DeploymentError("ROOT_OPERATOR_AND_BASE_PATH_REQUIRED")
        os.umask(0o077)
        print(json.dumps(repair(sys.argv[1])))
    except DeploymentError as error:
        print(json.dumps({"status": "failed", "code": str(error)}))
        sys.exit(1)
