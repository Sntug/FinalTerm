"""Synthetic tests only: no project labels, abstracts or model outputs are opened."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import r5, r5_fixture as fixture, r5_metrics as m
from .verify_test_labels import FIELDS, TRACK_FIELDS


def declarations():
    bindings = dict(snapshot_id="fixture:snapshot", test_subset_sha256="a"*64)
    cfg = dict(bindings=bindings, audit_dir="fixture/audit", sample_manifest=dict(sha256="b"*64))
    ref = lambda name: dict(path="fixture/" + name, sha256="c"*64)
    confirms = {a: dict(name="Synthetic " + a, confirmed=True, at=fixture.FINAL) for a in ("A", "B")}
    receipt = dict(version="r5-receipt-v1", scope="official", synthetic=False, bindings=bindings,
        independent={a: dict(name="Synthetic " + a, confirmed=True, completed=True,
            origin="manual_independent", sealed_at=fixture.SEALED,
            annotations=ref(a + ".csv"), tracking=ref(a + "_tracking.csv")) for a in ("A", "B")},
        adjudication=dict(status="complete", completed_at=fixture.FINAL, confirmations=deepcopy(confirms),
            annotations=ref("final.csv"), tracking=ref("final_tracking.csv"), log=ref("log.json")),
        audit=dict(status="complete", completed_at=fixture.FINAL, confirmations=deepcopy(confirms),
            sample_manifest_sha256="b"*64,
            forms={n: dict(path="fixture/audit/"+n, sha256="d"*64)
                   for n in ("edge_sample.csv", "node_sample.csv", "edge_adjudication.csv")}))
    return receipt, cfg


class R5Test(unittest.TestCase):
    def setUp(self):
        self.d = fixture.data()

    def validate(self, actor="A", rows=None, tracking=None):
        rows = self.d[actor.lower()] if rows is None else rows
        tracking = self.d["tracking"][actor] if tracking is None else tracking
        return m.validate_annotations(rows, tracking, self.d["papers"], self.d["entities"], actor,
                                      "manual_independent", fixture.SEALED)

    def test_unicode_and_all_25_papers_including_empty(self):
        self.validate()
        self.assertEqual(self.d["a"][0]["start_char"], "2")
        self.assertEqual(sum(r["status"] == "completed_empty" for r in self.d["tracking"]["A"]), 23)

    def test_tracking_cannot_shrink_or_leave_pending(self):
        with self.assertRaisesRegex(ValueError, "25 papers"):
            self.validate(tracking=self.d["tracking"]["A"][:-1])
        self.d["tracking"]["A"][-1]["status"] = "in_progress"
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.validate()

    def test_tracking_count_and_seal(self):
        self.d["tracking"]["A"][0]["annotation_count"] = "3"
        with self.assertRaisesRegex(ValueError, "count"):
            self.validate()
        self.d["tracking"]["A"][0].update(annotation_count="4", reviewed_at=fixture.FINAL)
        with self.assertRaisesRegex(ValueError, "seal predates"):
            self.validate()

    def test_utf8_byte_offsets_and_stale_text_fail(self):
        self.d["a"][0]["start_char"] = "5"
        with self.assertRaisesRegex(ValueError, "Unicode span"):
            self.validate()
        self.d = fixture.data()
        self.d["a"][0]["text_version_id"] = "other"
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.validate()

    def test_dev_or_other_50_paper_fails(self):
        for field, value in (("split", "dev"), ("paper_id", "fixture:unselected")):
            d = deepcopy(self.d["a"])
            d[0][field] = value
            with self.assertRaisesRegex(ValueError, "Wrong"):
                self.validate(rows=d)

    def test_assisted_origin_cannot_be_claimed_independent(self):
        self.d["a"][0]["annotation_origin"] = "assisted"
        with self.assertRaisesRegex(ValueError, "origin"):
            self.validate()

    def test_dictionary_null_canonical_and_relation_validation(self):
        self.validate()  # UnknownSet intentionally has empty ID.
        for changes in (dict(entity_id="new-id"), dict(entity_name="Alias"), dict(relation_type="USES_METHOD")):
            rows = deepcopy(self.d["a"])
            rows[0].update(changes)
            with self.assertRaises(ValueError):
                self.validate(rows=rows)

    def test_duplicate_annotation_fails(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.validate(rows=self.d["a"] + [self.d["a"][0]])

    def test_reconciliation_complete_and_bound(self):
        d = self.d
        result = m.reconcile(d["a"], d["b"], d["gold"], d["log"], fixture.SEALED, fixture.FINAL)
        self.assertEqual(result["resolved"], 2)
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            m.reconcile(d["a"], d["b"], d["gold"], d["log"][:1], fixture.SEALED, fixture.FINAL)

    def test_changed_final_id_requires_new_resolution(self):
        d = self.d
        d["gold"][0]["relation_type"] = ""
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            m.reconcile(d["a"], d["b"], d["gold"], d["log"], fixture.SEALED, fixture.FINAL)
        d["gold"][3]["relation_type"] = ""
        with self.assertRaisesRegex(ValueError, "bind"):
            m.reconcile(d["a"], d["b"], d["gold"], d["log"], fixture.SEALED, fixture.FINAL)

    def test_reconciliation_signature_timestamp_and_duplicate(self):
        d = self.d
        for changes in (dict(confirmed_by="A"), dict(notes=""), dict(reviewed_at="2019-01-01T00:00:00Z")):
            log = deepcopy(d["log"])
            log[0].update(changes)
            with self.assertRaises(ValueError):
                m.reconcile(d["a"], d["b"], d["gold"], log, fixture.SEALED, fixture.FINAL)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            m.reconcile(d["a"], d["b"], d["gold"], d["log"]*2, fixture.SEALED, fixture.FINAL)

    def test_exact_ner_counts_and_known_id_re_dedup(self):
        r = m.evaluate(self.d["gold"], *self.d["chosen"])
        n, e = r["NER"]["micro"], r["RE_known_ID"]["micro"]
        self.assertEqual((n["tp"], n["fp"], n["fn"], n["f1"]), (3, 2, 2, .6))
        self.assertEqual((e["tp"], e["fp"], e["fn"]), (2, 1, 1))
        self.assertAlmostEqual(e["f1"], 2/3)
        self.assertEqual(r["RE_coverage"]["unmapped_mentions"], 1)
        self.assertEqual(r["RE_coverage"]["mapped_fraction"], .8)
        self.assertFalse(r["RE_coverage"]["full_gold_RE_available"])

    def test_type_is_part_of_exact_ner_match(self):
        row = dict(self.d["gold"][0], entity_type="Method")
        r = m.evaluate(self.d["gold"], [row], [])
        self.assertEqual(r["NER"]["micro"]["tp"], 0)
        self.assertEqual(r["NER"]["by_type"]["Method"]["fp"], 1)

    def test_zero_denominator_and_baseline(self):
        self.assertEqual(m.score(set(), set())["f1"], 0)
        self.assertFalse(m.score(set(), set())["precision_defined"])
        r = m.evaluate(self.d["gold"], *self.d["baseline"])
        self.assertEqual(r["NER"]["micro"]["f1"], .75)
        self.assertEqual(r["RE_known_ID"]["micro"]["f1"], 1)

    def test_agreement_universe_not_union_of_annotations(self):
        r = m.agreement(self.d["a"], self.d["b"], self.d["papers"], self.d["entities"])
        k = r["concept_presence_kappa"]
        self.assertEqual(r["span_F1"]["f1"], .8)
        self.assertEqual((k["candidates"], k["positive_A"], k["positive_B"]), (75, 3, 4))
        self.assertAlmostEqual(k["value"], 142/167)
        empty = m.agreement([], [], self.d["papers"], self.d["entities"])
        self.assertIsNone(empty["concept_presence_kappa"]["value"])

    def test_audit_weighted_counts_cross_and_unverifiable(self):
        r = m.audit_metrics(*fixture.audit())
        self.assertEqual((r["primary_unique_edges"], r["cross_review_rows"]), (8, 1))
        self.assertAlmostEqual(r["P_graph"], .955)
        self.assertAlmostEqual(r["P_NLP"], .55)
        self.assertEqual(r["by_type"]["USES_METHOD"]["unverifiable"], 1)
        self.assertIsNone(r["aggregate_ci95"])
        self.assertAlmostEqual(r["by_type"]["STUDIES_TASK"]["wilson95"][0], .09453120573423074)
        self.assertEqual(r["node_identity_by_type"]["Institution"]["precision"], 0)

    def test_pending_audit_and_unresolved_cross_fail(self):
        args = fixture.audit()
        args[0][-1]["review_status"] = "pending_review"
        with self.assertRaisesRegex(ValueError, "must be graded"):
            m.audit_metrics(*args)
        args = fixture.audit()
        args[2][0].update(final_status="pending_review", resolution_notes="", adjudicator="", reviewed_at="", confirmed_by="")
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            m.audit_metrics(*args)

    def test_gate_complete_declarations_only(self):
        receipt, cfg = declarations()
        self.assertIs(r5.gate(receipt, cfg), receipt)

    def test_gate_denies_before_any_input_read_or_baseline(self):
        mutations = [lambda r: r.update(synthetic=True), lambda r: r["independent"]["A"].update(completed=False),
            lambda r: r["independent"]["B"].update(origin="assisted"),
            lambda r: r["adjudication"].update(status="pending"), lambda r: r["audit"].update(status="pending"),
            lambda r: r["adjudication"]["confirmations"]["B"].update(confirmed=False)]
        for change in mutations:
            receipt, cfg = declarations()
            change(receipt)
            with patch.object(r5, "load_sources") as read, patch.object(r5, "baseline") as predict:
                with self.assertRaises(ValueError):
                    r5.official(Path("."), receipt, cfg)
                read.assert_not_called()
                predict.assert_not_called()

    def test_gate_snapshot_hash_audit_path_and_time(self):
        mutations = [lambda r: r.update(bindings={}),
            lambda r: r["independent"]["A"]["annotations"].update(sha256=""),
            lambda r: r["audit"]["forms"]["edge_sample.csv"].update(path="fixture/shrunk.csv"),
            lambda r: r["adjudication"]["confirmations"]["B"].update(at=fixture.SEALED),
            lambda r: r["independent"]["A"].update(sealed_at="2020-01-02T00:00:00Z")]
        for change in mutations:
            receipt, cfg = declarations()
            change(receipt)
            with self.assertRaises(ValueError):
                r5.gate(receipt, cfg)

    def test_bound_read_csv_schema_and_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "input").write_bytes(b"content")
            self.assertEqual(r5.read_bound(root, dict(path="input", sha256=m.sha(b"content"))), b"content")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                r5.read_bound(root, dict(path="input", sha256="f"*64))
            for path in ("../outside", str(root.resolve())):
                with self.assertRaises(ValueError):
                    r5.within(root, path)
        with self.assertRaisesRegex(ValueError, "CSV schema"):
            r5.csv_rows(b"paper_id\nfoo\n", FIELDS)

    def test_prediction_schema_exact_evidence_and_scope(self):
        ner, rel = self.d["chosen"]
        r5.validate_predictions(ner, rel, self.d["papers"], self.d["entities"])
        for changes in (dict(paper_id="other"), dict(text_version_id="other"), dict(entity_id="new"),
                        dict(evidence_text="wrong")):
            rows = deepcopy(ner)
            rows[0].update(changes)
            with self.assertRaises(ValueError):
                r5.validate_predictions(rows, rel, self.d["papers"], self.d["entities"])

    def test_unmapped_ner_allowed_but_unmapped_re_rejected(self):
        unknown = dict(self.d["gold"][-1], entity_id=None)
        r5.validate_predictions([unknown], [], self.d["papers"], self.d["entities"])
        with self.assertRaisesRegex(ValueError, "ID/type"):
            r5.validate_predictions([], [unknown], self.d["papers"], self.d["entities"])

    def test_frozen_baseline_adapter_uses_synthetic_dictionary_text_only(self):
        dictionary = dict(version="v3", tasks=[], methods=[], datasets=[])
        for group, typ in (("tasks", "Task"), ("methods", "Method"), ("datasets", "Dataset")):
            name = self.d["entities"]["fixture:" + typ.lower()]["name"]
            dictionary[group].append(dict(id=typ.lower()+":fixture", name=name, aliases=[name]))
        ner, relations = r5.baseline(dictionary, self.d["papers"], "3.8.18")
        self.assertEqual(len(ner), 4)
        self.assertTrue(all(r["paper_id"] == self.d["papers"][0]["paper_id"] for r in ner + relations))
        with self.assertRaisesRegex(ValueError, "spaCy version"):
            r5.baseline(dictionary, self.d["papers"], "0.0.0")

    def test_official_loader_pipeline_with_disposable_synthetic_files(self):
        """Exercise real readers/gate/metrics; only graph Git verifier and T1 adapter are stubbed."""
        d = self.d
        receipt, cfg = declarations()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            def write(name, raw):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                return dict(path=name, sha256=m.sha(raw))

            def table(rows, fields):
                stream = io.StringIO(newline="")
                writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
                return stream.getvalue().encode("utf8")

            dictionary = {group: [dict(id=e["id"], name=e["name"], aliases=[e["name"]])
                for e in d["entities"].values() if e["label"] == typ]
                for group, typ in (("tasks", "Task"), ("methods", "Method"), ("datasets", "Dataset"))}
            abstracts = b"".join(m.encoded(p).replace(b"\n", b" ") + b"\n" for p in d["papers"])
            subset = table([dict(paper_id=p["paper_id"]) for p in d["papers"]], ["paper_id"])
            cfg["sources"] = dict(subset=write("fixture/subset.csv", subset))
            for actor, rows in (("A", d["a"]), ("B", d["b"]), ("A|B", d["gold"])):
                info = receipt["adjudication"] if actor == "A|B" else receipt["independent"][actor]
                info["annotations"] = write(info["annotations"]["path"], table(rows, FIELDS))
                info["tracking"] = write(info["tracking"]["path"], table(d["tracking"][actor], TRACK_FIELDS))
                if actor != "A|B":
                    readonly = {}
                    for name, raw in (("abstracts.jsonl", abstracts), ("dictionary_v3.json", m.encoded(dictionary)),
                                      ("test_subset_25.csv", subset)):
                        readonly[name] = write("fixture/kit_"+actor+"/"+name, raw)["sha256"]
                    cfg["sources"]["kit_"+actor] = write("fixture/kit_"+actor+"/package_manifest.json",
                        m.encoded(dict(annotator=actor, papers=25, readonly_files=readonly)))
            receipt["adjudication"]["log"] = write("fixture/log.json", m.encoded(d["log"]))
            refs = []
            # Unselected prediction is hash-checked but never validated/scored as a test row.
            for name, rows in zip(("ner_predictions.jsonl", "relation_predictions.jsonl"), d["chosen"]):
                rows = rows + [dict(paper_id="fixture:outside-subset")]
                raw = b"".join(json.dumps(r, ensure_ascii=False).encode()+b"\n" for r in rows)
                ref = write("data/processed/mxh_cv_trend/nlp/"+name, raw)
                refs.append(dict(ref, record_count=len(rows)))
            cfg["sources"]["h7_manifest"] = write("fixture/h7.json", m.encoded(dict(fixture=False,
                graph_ready=True, configuration="T1_v3_T2_precision_round1_no_technical", files=refs)))
            cfg.update(baseline_code=[], spacy_version="3.8.18", sample_commit="fixture-commit")
            cfg["sample_manifest"] = write("fixture/sample_manifest.json", m.encoded(dict(synthetic=True)))
            receipt["audit"]["sample_manifest_sha256"] = cfg["sample_manifest"]["sha256"]
            for name, ref in receipt["audit"]["forms"].items():
                receipt["audit"]["forms"][name] = write(ref["path"], b"synthetic form bytes")
            edges, nodes, decisions, strata = fixture.audit()
            proof = dict(integrity_passed=True, review_input_sha256={
                name: ref["sha256"] for name, ref in receipt["audit"]["forms"].items()})
            from src.audit import trend_summary
            with patch.object(trend_summary, "verify", return_value=(dict(edge_strata=strata),
                    dict(edges=edges, nodes=nodes, decisions=decisions), proof, m.stamp(fixture.SEALED))), \
                    patch.object(r5, "baseline", return_value=d["baseline"]) as baseline:
                out = r5.official(root, receipt, cfg)
                baseline.assert_called_once()
                self.assertEqual(out["papers"], 25)
                self.assertEqual(out["configurations"]["H7_frozen"]["NER"]["micro"]["f1"], .6)
                baseline.reset_mock()
                edges[0]["review_status"] = "pending_review"
                with patch.object(r5, "load_h7") as predictions:
                    with self.assertRaisesRegex(ValueError, "must be graded"):
                        r5.official(root, receipt, cfg)
                    predictions.assert_not_called()
                    baseline.assert_not_called()
                edges[0]["review_status"] = "correct"
                expected_hashes = dict(proof["review_input_sha256"])
                proof["review_input_sha256"]["edge_sample.csv"] = "0"*64
                with self.assertRaisesRegex(ValueError, "changed since"):
                    r5.official(root, receipt, cfg)
                baseline.assert_not_called()
                proof["review_input_sha256"] = expected_hashes
                # Hash drift must fail before a second baseline call.
                baseline.reset_mock()
                (root / receipt["adjudication"]["annotations"]["path"]).write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "SHA256"):
                    r5.official(root, receipt, cfg)
                baseline.assert_not_called()

    def test_output_atomic_repeatable_no_overwrite_or_source_write(self):
        report = fixture.report()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = "outputs/trend/r5_fixture_test"
            r5.publish(root, output, report)
            before = (root / output / "result.json").read_bytes()
            r5.publish(root, output, report)
            manifest = json.loads((root / output / "manifest.json").read_bytes())
            self.assertEqual(manifest["files"]["result.json"], m.sha(before))
            report["papers"] = 24
            with self.assertRaisesRegex(ValueError, "overwrite"):
                r5.publish(root, output, report)
            self.assertEqual((root / output / "result.json").read_bytes(), before)
            for bad in ("data/gold", "outputs/trend/quality/h8_audit_v1", "outputs/trend/r5_fixture_x/nested"):
                with self.assertRaises(ValueError):
                    r5.publish(root, bad, report)

    def test_fixture_never_reads_project_or_calls_model(self):
        from src.audit import trend_summary  # Import before denying all filesystem reads.
        with patch.object(r5, "read_bound", side_effect=AssertionError("project input read")), \
                patch.object(Path, "read_bytes", side_effect=AssertionError("file read")), \
                patch.object(Path, "read_text", side_effect=AssertionError("file read")), \
                patch.object(r5, "baseline", side_effect=AssertionError("baseline invoked")):
            first, second = fixture.report(), fixture.report()
        self.assertEqual(m.encoded(first), m.encoded(second))
        self.assertFalse(first["actual_project_scored"])
        self.assertFalse(first["project_quality_claim"])
        self.assertEqual(first["model_calls"], 0)

    def test_cli_pending_receipt_exits_without_output(self):
        receipt, cfg = declarations()
        receipt["adjudication"]["status"] = "pending"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "policy.json").write_bytes(m.encoded(cfg))
            (root / "receipt.json").write_bytes(m.encoded(receipt))
            with patch.object(r5, "ROOT", root), patch.object(r5, "CONFIG", "policy.json"), \
                    patch("sys.argv", ["r5", "score", "--receipt", "receipt.json"]), \
                    patch.object(r5, "load_sources") as sources, patch("sys.stderr", new=io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    r5.main()
                self.assertEqual(error.exception.code, 1)
                sources.assert_not_called()
                self.assertFalse((root / "outputs").exists())


if __name__ == "__main__":
    unittest.main()
