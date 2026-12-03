"""Frozen RAG definitions, input tamper guards and output/manual boundaries."""
import csv
import hashlib
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.collect.common import REPO_ROOT
from src.trend import rag_acceptance as R


class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta, cls.a, cls.b, cls.graph, cls.groups = R.verify(REPO_ROOT)

    def test_twenty_cases_cover_required_groups_and_bilingual_oracles(self):
        self.assertEqual((len(self.a), len(self.b)), (10, 10))
        self.assertEqual({q["group"] for q in self.a + self.b}, R.GROUPS)
        self.assertEqual(len({q["id"] for q in self.a + self.b}), 20)
        for pair in ("A-P1", "A-P2"):
            qs = [q for q in self.a if q.get("pair_id") == pair]
            self.assertEqual({q["lang"] for q in qs}, {"vi", "en"})
            self.assertEqual(qs[0]["oracle"], qs[1]["oracle"])

    def test_cypher_parameter_inventory_is_explicit(self):
        for q in self.a:
            for c in (q["oracle"], q.get("cypher_check", {})):
                if "cypher" not in c:
                    continue
                declared = {"project_id"}
                if c.get("community"): declared.add("author_ids")
                if c.get("groups_from_h9"): declared.add("groups")
                if c.get("topic_from_oracle"): declared.add("topic_id")
                self.assertEqual(set(re.findall(r"\$([A-Za-z_][A-Za-z0-9_]*)", c["cypher"])), declared, q["id"])
        self.assertIn("C065", self.groups)
        self.assertNotIn("L999", self.groups)

    def test_question_tamper_is_rejected_before_loading_data(self):
        with tempfile.TemporaryDirectory(dir=REPO_ROOT / ".venv-a4") as tmp:
            root = Path(tmp).resolve()
            self.assertTrue(root.is_relative_to(REPO_ROOT / ".venv-a4"))
            for path in [R.MANIFEST, *self.meta["inputs"]]:
                target = root / path; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPO_ROOT / path, target)
            target = root / self.meta["questions_A"]
            target.write_bytes(target.read_bytes() + b"\n")
            with patch.object(R.leaders, "load", side_effect=AssertionError("must reject first")):
                with self.assertRaisesRegex(ValueError, "input changed"):
                    R.verify(root)

    def test_existing_B_results_cannot_be_overwritten(self):
        fake = self.meta, self.a, self.b, self.graph, self.groups
        with patch.object(R, "verify", return_value=fake):
            with self.assertRaisesRegex(ValueError, "never overwrite B results"):
                R.evaluate(REPO_ROOT, "outputs/trend/rag")
            with tempfile.TemporaryDirectory(prefix="rag-guard-", dir=REPO_ROOT / "outputs/trend") as tmp:
                folder = Path(tmp).resolve(); self.assertTrue(folder.is_relative_to(REPO_ROOT / "outputs/trend"))
                (folder / "keep.txt").write_text("keep", encoding="utf8")
                with self.assertRaises(ValueError):
                    R.evaluate(REPO_ROOT, folder.relative_to(REPO_ROOT).as_posix())
                self.assertEqual((folder / "keep.txt").read_text("utf8"), "keep")


class ResultTests(unittest.TestCase):
    def test_committed_preview_retains_manual_blanks_and_exact_artifact_hashes(self):
        folder = REPO_ROOT / "outputs/trend/rag_20_check"
        receipt = json.loads((folder / "receipt.json").read_text("utf8"))
        for entry in receipt["files"]:
            self.assertEqual(hashlib.sha256((folder / entry["path"]).read_bytes()).hexdigest(), entry["sha256"])
        with (folder / "scores.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(not r["correct_manual"] and not r["sources_manual"] for r in rows))
        self.assertFalse(receipt["human_review_complete"])
        self.assertFalse(receipt["slm_enabled"])
        self.assertEqual(receipt["model_calls"], 0)
        summary = receipt["automatic_summary"]
        self.assertEqual(sum(r["correct_auto"] == "1" for r in rows), summary["auto_correct"])
        self.assertFalse(summary["any_fixture"])


if __name__ == "__main__":
    unittest.main()
