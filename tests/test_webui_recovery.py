"""Synthetic interruption evidence. No network access, signals or model imports."""

import json
import os
import signal
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from webui.recovery import RecoveryError, checked_resume, interrupted_after_attention


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.checkpoints = self.out / "checkpoints"
        self.checkpoints.mkdir()
        self.prefix = ["manifest", "schema", "corpus", "attention"]
        self.files = ["00_manifest.json", "01_schema.json", "02_corpus.json", "03_attention.json"]
        for name in self.files:
            (self.checkpoints / name).touch()
        self.child = self.interruption(os.name == "nt")
        self.recorded = {"deterministic_sha256": "a" * 64}
        self.bundle = {**self.recorded, "run_meta": {"resumed_stages": self.prefix.copy()}}
        self.pipeline = SimpleNamespace(
            STAGES=self.prefix + ["crosscheck", "bm25", "evaluate"],
            run=Mock(return_value=self.bundle), verify_bundle_self=Mock(return_value=True),
        )

    @staticmethod
    def interruption(windows):
        method = "TerminateProcess" if windows else "SIGKILL"
        return SimpleNamespace(
            returncode=15 if windows else -9,
            stdout=f"[run] stage attention done\n[kill]   simulating hard interruption ({method}) after stage 'attention'\n",
        )

    def recover(self):
        return checked_resume(self.child, self.out, self.out / "data", self.pipeline, self.recorded)

    def test_real_prefix_and_structured_reuse_required(self):
        result = self.recover()
        self.assertIs(result["killed"], True)
        self.assertIs(result["match"], True)
        self.assertEqual(result["resumed_stages"], self.prefix)
        self.assertEqual(result["checkpoints_before_resume"], self.files)
        self.assertIs(self.pipeline.run.call_args.kwargs["resume"], True)

    def test_platform_exit_codes_are_distinct(self):
        self.assertTrue(interrupted_after_attention(self.interruption(True), windows=True))
        self.assertFalse(interrupted_after_attention(self.interruption(False), windows=True))
        if hasattr(signal, "SIGKILL"):
            self.assertTrue(interrupted_after_attention(self.interruption(False), windows=False))
            self.assertFalse(interrupted_after_attention(self.interruption(True), windows=False))

    def test_crash_or_normal_exit_must_not_trigger_a_fresh_run(self):
        for code in (0, 1, -15, 137):
            with self.subTest(code=code), self.assertRaises(RecoveryError):
                self.child.returncode = code
                self.recover()
        self.pipeline.run.assert_not_called()

    def test_unexpected_kill_or_wrong_stage_is_rejected(self):
        for stdout in ("", self.child.stdout.replace("attention", "schema"), self.child.stdout + "unexpected\n"):
            with self.subTest(stdout=stdout), self.assertRaises(RecoveryError):
                self.child.stdout = stdout
                self.recover()
        self.pipeline.run.assert_not_called()

    def test_hole_and_extra_checkpoint_fail_before_resume(self):
        for name in ("04_crosscheck.json", "03_stale.json"):
            extra = self.checkpoints / name
            extra.touch()
            with self.subTest(name=name), self.assertRaises(RecoveryError):
                self.recover()
            extra.unlink()
        (self.checkpoints / "01_schema.json").unlink()
        with self.assertRaises(RecoveryError):
            self.recover()
        self.pipeline.run.assert_not_called()

    def test_identical_digest_cannot_mask_recomputed_or_reordered_stages(self):
        for stages in (None, [], self.prefix[:-1], self.prefix[::-1]):
            with self.subTest(stages=stages), self.assertRaises(RecoveryError):
                self.bundle["run_meta"]["resumed_stages"] = stages
                self.recover()

    def test_inconsistent_receipt_is_rejected(self):
        for checks in ([True, False], [False]):
            with self.subTest(checks=checks), self.assertRaises(RecoveryError):
                self.pipeline.verify_bundle_self.side_effect = checks
                self.recover()

    def test_valid_different_receipt_reports_mismatch(self):
        self.bundle["deterministic_sha256"] = "b" * 64
        self.assertIs(self.recover()["match"], False)

    def test_malformed_checkpoint_fails_without_a_retry(self):
        self.pipeline.run.side_effect = json.JSONDecodeError("bad checkpoint", "{", 0)
        with self.assertRaisesRegex(RecoveryError, "validation"):
            self.recover()
        self.pipeline.run.assert_called_once()
        self.pipeline.verify_bundle_self.assert_not_called()

    def test_missing_or_malformed_resume_metadata(self):
        for data in (None, "bad", {}, {"run_meta": None}, {"run_meta": []}):
            self.pipeline.run.return_value = data
            with self.subTest(data=data), self.assertRaises(RecoveryError):
                self.recover()

    def test_empty_output_on_failure(self):
        self.child.stdout = ""
        self.child.returncode = 1
        with self.assertRaises(RecoveryError):
            self.recover()
        self.pipeline.run.assert_not_called()
