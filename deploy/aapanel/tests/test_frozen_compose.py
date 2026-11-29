"""Regression coverage for exponentially escaped dormant Compose commands."""

import contextlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import docker_deploy as docker
import repair_compose as repair


def document(dollars=1):
    prefix = "$" * dollars
    return {"name": "mcp-hub-local", "services": {
        "backend": {"image": "old-backend", "environment": {"LITERAL": "canary${DO_NOT_EXPAND}$$"}},
        "ready": {"command": ["sh", "-c", f'printf "%s %s %s" "{prefix}HUB_HTTPS_PORT" "{prefix}HUB_HTTPS_PORT" "{prefix}ADMIN_INITIAL_PASSWORD"']}},
        "volumes": {"original": {"name": "unchanged"}}}


class FrozenComposeTest(unittest.TestCase):
    def test_twenty_save_load_cycles_do_not_grow_commands_or_expand_secrets(self):
        original = document()
        frozen = docker.compose_literals(original)
        before = json.dumps(frozen)
        for _ in range(20):
            frozen = docker.compose_literals(docker.decode_compose_literals(frozen))
        self.assertEqual(before, json.dumps(frozen))
        self.assertEqual(original, docker.decode_compose_literals(frozen))

    def test_reader_decodes_frozen_literals_without_calling_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "frozen.json"
            file.write_text(json.dumps(docker.compose_literals(document())))
            with patch.object(docker, "private_file", side_effect=Path), patch.object(docker.subprocess, "run") as run:
                self.assertEqual(document(), docker.read_frozen_compose(file, "mcp-hub-local"))
            run.assert_not_called()

    def test_oversized_compose_is_rejected_before_reading_or_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "large.json"
            with file.open("wb") as output:
                output.truncate(docker.MAX_COMPOSE_BYTES + 1)
            with patch.object(docker, "private_file", side_effect=Path), patch.object(Path, "read_text") as read:
                with self.assertRaisesRegex(docker.DeploymentError, "FROZEN_COMPOSE_TOO_LARGE"):
                    docker.read_frozen_compose(file, "mcp-hub-local")
            read.assert_not_called()

    def test_reader_rejects_a_different_project_or_unresolved_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "frozen.json"
            models = [document(), {**document(), "include": ["other.yaml"]}]
            for key, value in (("env_file", ["secrets.env"]), ("extends", {"file": "other.yml"}), ("environment", ["KEY=value"])):
                model = document()
                model["services"]["backend"][key] = value
                models.append(model)
            for index, model in enumerate(models):
                file.write_text(json.dumps(model))
                with self.subTest(index=index), patch.object(docker, "private_file", side_effect=Path):
                    with self.assertRaises(docker.DeploymentError):
                        docker.read_frozen_compose(file, "another-project" if index == 0 else "mcp-hub-local")


class RepairTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.shared = self.base / "shared"
        self.shared.mkdir()
        self.source = self.shared / "old-candidate.json"
        self.source.write_text(json.dumps(document(2**12)))
        self.state = {"current": "a"*40, "compose": str(self.source), "images": {"backend": "original-image"}, "backup": "original-backup"}
        self.state_file = self.shared / "docker-state.json"
        self.state_file.write_text(json.dumps(self.state))
        self.patches = [patch.object(repair, "private_directory"), patch.object(repair, "private_file", side_effect=Path),
                        patch.object(docker, "private_file", side_effect=Path),
                        patch.object(repair, "locked", side_effect=lambda _: contextlib.nullcontext())]
        for item in self.patches:
            item.start()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp.cleanup()

    def test_repair_preserves_original_and_only_switches_pointer_after_backup(self):
        before = self.source.read_bytes()
        with patch.object(docker.subprocess, "run") as run:
            result = repair.repair(self.base)
        run.assert_not_called()
        self.assertEqual("repaired", result["status"])
        self.assertLess(result["after_bytes"], result["before_bytes"])
        self.assertEqual(before, self.source.read_bytes())
        state = json.loads(self.state_file.read_text())
        self.assertEqual(self.state, {**state, "compose": self.state["compose"]})
        compact = json.loads(Path(state["compose"]).read_text())
        expected = document(2)
        self.assertEqual(expected, compact)
        backups = list(self.shared.glob("docker-state-before-repair-*.json"))
        self.assertEqual(self.state, json.loads(backups[0].read_text()))
        self.assertEqual("already_compact", repair.repair(self.base)["status"])

    def test_unrecognized_shell_expansion_cannot_change_state(self):
        model = document(16)
        model["services"]["ready"]["command"][2] += ' "$$OTHER_VARIABLE"'
        self.source.write_text(json.dumps(model))
        before = self.state_file.read_bytes()
        with self.assertRaisesRegex(docker.DeploymentError, "REVIEW_READY_COMMAND"):
            repair.repair(self.base)
        self.assertEqual(before, self.state_file.read_bytes())
        self.assertEqual([], list(self.shared.glob("*-repaired-*.json")))

    def test_failed_state_backup_keeps_the_original_pointer(self):
        before = self.state_file.read_bytes()
        real_write = repair.atomic_json
        def write(path, value):
            if path.name.startswith("docker-state-before-repair"):
                raise OSError("disk full")
            real_write(path, value)
        with patch.object(repair, "atomic_json", side_effect=write), self.assertRaises(OSError):
            repair.repair(self.base)
        self.assertEqual(before, self.state_file.read_bytes())

    def test_other_oversized_values_are_not_silently_dropped(self):
        model = document(8)
        model["services"]["backend"]["command"] = "x" * docker.MAX_COMPOSE_BYTES
        self.source.write_text(json.dumps(model))
        with self.assertRaisesRegex(docker.DeploymentError, "OTHER_OVERSIZED_COMPOSE"):
            repair.repair(self.base)
        self.assertEqual(self.state, json.loads(self.state_file.read_text()))


if __name__ == "__main__":
    unittest.main()
