"""Offline Space contract and reconciliation tests."""
import unittest
from unittest.mock import patch

import space_sync as sync


class SpaceSyncTests(unittest.TestCase):
    def setUp(self):
        self.base = {"app.py": "a" * 40, "README.md": "b" * 40}
        self.head = {**self.base, "app.py": "c" * 40, "new.py": "d" * 40}

    def test_card_mapping_and_repository_controls(self):
        data = {**self.base, "Dockerfile": "e" * 40, sync.CARD: "f" * 40,
                "ops/space_sync.py": "1" * 40, ".github/workflows/test.yml": "2" * 40}
        self.assertEqual(sync.project(data), {
            "app.py": "a" * 40, "Dockerfile": "e" * 40, "README.md": "f" * 40})

    def test_mixed_edits_and_additions(self):
        self.assertEqual(sync.plan_sync(self.base, self.head, self.base), ["app.py", "new.py"])
        remote = {**self.base, "new.py": "d" * 40, ".gitattributes": "1" * 40}
        self.assertEqual(sync.plan_sync(self.base, self.head, remote), ["app.py"])

    def test_already_deployed(self):
        self.assertEqual(sync.plan_sync(self.base, self.head, self.head), [])

    def test_rejects_unknown_remote_bytes_and_missing_files(self):
        for remote in ({**self.base, "app.py": "0" * 40}, {"app.py": "a" * 40},
                       {**self.base, "other": "3" * 40}, {**self.base, "new.py": "3" * 40}):
            with self.subTest(remote=remote), self.assertRaises(ValueError):
                sync.plan_sync(self.base, self.head, remote)

    def test_rejects_deletions_even_when_already_absent(self):
        for remote in (self.base, self.head):
            with self.assertRaises(ValueError):
                sync.plan_sync(self.head, self.base, remote)

    def test_rejects_bad_paths(self):
        for path in ("../foo", "a\nb", "a//b", "/abs", "A.PY", ".env", "live_cache/raw",
                     "private/key", "logs/x", ".git/config", "nested/a.pem", "x\\y"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                sync.project({"a.py": "1" * 40, sync.CARD: "a" * 40,
                              "Dockerfile": "b" * 40, path: "c" * 40})

    def test_rejects_incomplete_input(self):
        with self.assertRaises(ValueError):
            sync.plan_sync({}, {}, {})
        with self.assertRaises(ValueError):
            sync.project(self.base)

    def test_running_stale_build_cannot_pass(self):
        info = {"id": sync.SPACE, "sha": "a" * 40, "private": False, "sdk": "docker",
                "runtime": {"stage": "RUNNING", "sha": "b" * 40}}
        with patch.object(sync, "read_json", return_value=info), self.assertRaises(ValueError):
            sync.deployed()

    def test_rejects_partial_hub_inventory(self):
        info = {"id": sync.SPACE, "sha": "a" * 40, "private": False, "sdk": "docker",
                "runtime": {"stage": "RUNNING", "sha": "a" * 40}, "siblings": [{"rfilename": "app.py"}]}
        with patch.object(sync, "read_json", side_effect=[info, []]), self.assertRaises(ValueError):
            sync.deployed()

    def test_healthy_claim_cannot_hide_tampered_receipt(self):
        responses = [{"ok": True, "deterministic_sha256": sync.LINUX},
                     {"deterministic": {"changed": True}, "deterministic_sha256": sync.LINUX}]
        with patch.object(sync, "read_json", side_effect=responses), self.assertRaises(ValueError):
            sync.verify_receipt()
