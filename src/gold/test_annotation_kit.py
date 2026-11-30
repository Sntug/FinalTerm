"""Test isolation, blank forms and exact-span validation for manual test annotation."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from src.collect.common import REPO_ROOT, json_bytes, record_bytes
from src.clean.text import text_record
from src.gold import annotation_kit as kit
from src.gold.verify_test_labels import FIELDS, TRACK_FIELDS, check, digest, read_csv


class AnnotationKitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packages = kit.prepare(REPO_ROOT)

    def unpack(self, folder):
        for name, body in self.packages["B"].items():
            (folder / name).write_bytes(body)
        return folder / "annotations_B.csv", folder / "test_tracking_B.csv"

    def synthetic_annotation(self, folder):
        """Only label synthetic text in a disposable copy, never actual test text."""
        annotations, tracking = self.unpack(folder)
        papers = [json.loads(line) for line in (folder / "abstracts.jsonl").read_text("utf8").splitlines()]
        first = papers[0]
        first.update(text_record(first["paper_id"], first["source_record_id"], first["field_path"],
            "α 😀 COCO. We propose NovelNet.", first["parser_version"], first["captured_at"]))
        body = record_bytes("abstracts.jsonl", [], papers)
        (folder / "abstracts.jsonl").write_bytes(body)
        manifest = json.loads((folder / "package_manifest.json").read_text("utf8"))
        manifest["readonly_files"]["abstracts.jsonl"] = digest(body)
        (folder / "package_manifest.json").write_bytes(json_bytes(manifest))
        progress = read_csv(tracking, TRACK_FIELDS)
        progress[0].update(text_version_id=first["text_version_id"], normalized_text_sha256=first["normalized_text_sha256"],
                           status="in_progress", annotation_count="1")
        row = dict(annotator="B", annotation_origin="manual_independent", split="test", **{k:first[k] for k in (
            "venue_edition", "paper_id", "text_version_id", "normalized_text_sha256")}, start_char=4, end_char=8,
            evidence_text="COCO", entity_type="Dataset", entity_name="COCO", entity_id="dataset:coco", relation_type="EVALUATED_ON")
        annotations.write_bytes(record_bytes("annotations.csv", FIELDS, [row]))
        tracking.write_bytes(record_bytes("tracking.csv", TRACK_FIELDS, progress))
        return annotations, tracking, row, progress

    def test_selection_blank_forms_same_inputs_and_exact_schema(self):
        selected = read_csv(REPO_ROOT / "data/gold/test_subset_25.csv", ["venue_edition", "split", "selection_rank", "paper_id"])
        expected = [r["paper_id"] for r in selected]
        with (REPO_ROOT / "data/gold/adjudicated.csv").open(encoding="utf-8-sig", newline="") as source:
            self.assertEqual(next(csv.reader(source)), FIELDS)
        for actor, files in self.packages.items():
            papers = [json.loads(line) for line in files["abstracts.jsonl"].decode().splitlines()]
            self.assertEqual([p["paper_id"] for p in papers], expected)
            self.assertEqual(len(papers), 25)
            self.assertEqual({e:sum(p["venue_edition"] == e for p in papers) for e in {p["venue_edition"] for p in papers}},
                             {e:5 for e in {p["venue_edition"] for p in papers}})
            self.assertEqual(len(files[f"annotations_{actor}.csv"].splitlines()), 1)
            self.assertFalse(any("prediction" in name or "response" in name for name in files))
            other = "B" if actor == "A" else "A"
            self.assertNotIn(f"annotations_{other}.csv", files)
        for name in ("abstracts.jsonl", "dictionary_v3.json", "GUIDE.md", "test_subset_25.csv"):
            self.assertEqual(self.packages["A"][name], self.packages["B"][name])

    def test_raw_reads_are_exactly_the_25_locked_inputs_and_no_predictions(self):
        package = self.packages["A"]
        sources = json.loads(package["source_bindings.json"])
        allowed = {(REPO_ROOT / r["raw_path"]).resolve() for r in sources}
        opened = set()
        original = Path.read_bytes

        def guarded(path):
            absolute = path.resolve()
            if absolute.is_relative_to(REPO_ROOT / "data/raw"):
                self.assertIn(absolute, allowed)
                opened.add(absolute)
            if absolute.is_relative_to(REPO_ROOT / "outputs"):
                self.assertEqual(absolute, REPO_ROOT / kit.DICTIONARY)
            if path.name in ("papers.jsonl", "text_versions.jsonl", "predictions.jsonl"):
                self.fail("Must not read bulk held-out text or predictions")
            return original(path)

        protected = [REPO_ROOT / "config/a_h7_freeze_v1.json", REPO_ROOT / "config/a_slm_inference_v1.json",
                     REPO_ROOT / "data/gold/gold_set.csv", REPO_ROOT / "data/gold/test_subset_25.csv"]
        before = {p:original(p) for p in protected}
        with patch.object(Path, "read_bytes", guarded):
            kit.prepare(REPO_ROOT)
        self.assertEqual(opened, allowed)
        self.assertEqual(len(opened), 25)
        self.assertEqual(before, {p:original(p) for p in protected})

    def test_archives_are_deterministic_and_have_only_expected_files(self):
        for actor, files in self.packages.items():
            first = kit.archive(files)
            self.assertEqual(first, kit.archive(files))
            with zipfile.ZipFile(io.BytesIO(first)) as z:
                self.assertEqual(set(z.namelist()), set(files))
                self.assertIsNone(z.testzip())
                self.assertEqual(z.read(f"annotations_{actor}.csv"), files[f"annotations_{actor}.csv"])

    def test_blank_kit_is_valid_draft_but_never_final(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, t = self.unpack(folder)
            result = check(folder, a, t, allow_incomplete=True)
            self.assertEqual((result["completed"], result["annotation_rows"], result["final_ready"]), (0, 0, False))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                check(folder, a, t)

    def test_unicode_codepoints_and_null_id_relation_are_retained(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, t, row, progress = self.synthetic_annotation(folder)
            self.assertEqual(check(folder, a, t, True)["annotation_rows"], 1)
            row.update(entity_id="", entity_name="Unmapped named dataset")
            a.write_bytes(record_bytes("annotations.csv", FIELDS, [row]))
            self.assertEqual(check(folder, a, t, True)["annotation_rows"], 1)
            row["start_char"] = 5  # UTF-16 offset after an emoji is incorrect in the CSV protocol.
            a.write_bytes(record_bytes("annotations.csv", FIELDS, [row]))
            with self.assertRaisesRegex(ValueError, "Unicode span"):
                check(folder, a, t, True)

    def test_id_type_name_relation_actor_origin_and_duplicate_checks(self):
        for update in (dict(entity_id="dataset:invented"), dict(entity_name="coco"), dict(entity_type="Method"),
                       dict(relation_type="USES_METHOD"), dict(annotator="A"), dict(annotation_origin="assisted"),
                       dict(text_version_id="stale"), dict(evidence_text="coco"), dict(duplicate=True)):
            with self.subTest(update=update), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                a, t, row, _ = self.synthetic_annotation(folder)
                duplicate = update.get("duplicate", False)
                row.update({k:v for k,v in update.items() if k != "duplicate"})
                a.write_bytes(record_bytes("annotations.csv", FIELDS, [row, row] if duplicate else [row]))
                with self.assertRaises(ValueError):
                    check(folder, a, t, True)

    def test_empty_papers_are_counted_only_after_explicit_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            a, t = self.unpack(folder)
            progress = read_csv(t, TRACK_FIELDS)
            for r in progress:
                r.update(status="completed_empty", annotation_count="0", reviewed_at="2026-12-01T01:00:00+07:00")
            t.write_bytes(record_bytes("tracking.csv", TRACK_FIELDS, progress))
            result = check(folder, a, t)
            self.assertTrue(result["final_ready"])
            self.assertFalse(result["semantic_correctness_checked"])
            progress[0]["status"] = "completed_with_labels"
            t.write_bytes(record_bytes("tracking.csv", TRACK_FIELDS, progress))
            with self.assertRaisesRegex(ValueError, "state differs"):
                check(folder, a, t)

    def test_tracking_coverage_count_and_package_tamper_checks(self):
        for change in ("coverage", "count", "time", "readonly"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                a, t, _, progress = self.synthetic_annotation(folder)
                if change == "coverage": progress.pop()
                elif change == "count": progress[0]["annotation_count"] = "0"
                elif change == "time": progress[0]["reviewed_at"] = "2026-12-01"
                else: (folder / "dictionary_v3.json").write_bytes(b"{}")
                t.write_bytes(record_bytes("tracking.csv", TRACK_FIELDS, progress))
                with self.assertRaises(ValueError):
                    check(folder, a, t, True)


if __name__ == "__main__":
    unittest.main()
