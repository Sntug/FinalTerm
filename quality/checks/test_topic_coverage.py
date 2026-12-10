"""Coverage protocol tests use synthetic text/IDs; no real hold-out is opened."""
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


def api():
    try:
        return importlib.import_module("src.gold.topic_coverage")
    except ModuleNotFoundError as exc:
        if exc.name == "src.gold.topic_coverage":
            raise AssertionError("topic coverage protocol is not implemented") from exc
        raise


EDITIONS = ("CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025")


def inventory():
    return [dict(paper_id=f"cvf:{edition}:fixture_{i:03}", venue_edition=edition,
                 v4_has_topic=i < 175,
                 title_text_version_id=f"text:v2:title_{edition}_{i}",
                 title_sha256="a" * 64,
                 abstract_text_version_id=f"text:v2:abstract_{edition}_{i}",
                 abstract_sha256="b" * 64)
            for edition in EDITIONS for i in range(350)]


class SamplingTests(unittest.TestCase):
    def test_selection_has_exact_strata_and_replays_after_input_reordering(self):
        m = api()
        rows = inventory()
        excluded = {r["paper_id"] for r in rows if r["paper_id"].endswith("_000")}
        result = m.select_sample(rows, excluded)
        self.assertEqual(len(result), 150)
        self.assertEqual(result, m.select_sample(list(reversed(rows)), excluded))
        self.assertEqual(len({r["paper_id"] for r in result}), 150)
        self.assertFalse(excluded & {r["paper_id"] for r in result})
        for edition in EDITIONS:
            for state in (False, True):
                group = [r for r in result if r["venue_edition"] == edition
                         and r["v4_has_topic"] == state]
                self.assertEqual([r["split"] for r in group], ["dev"] * 10 + ["holdout"] * 5)
                eligible = [r["paper_id"] for r in rows if r["venue_edition"] == edition
                            and r["v4_has_topic"] == state and r["paper_id"] not in excluded]
                ordered = sorted(eligible, key=lambda pid: (hashlib.sha256(
                    ("20261210\n" + pid).encode()).hexdigest(), pid))
                self.assertEqual([r["paper_id"] for r in group], ordered[:15])
        self.assertTrue(all("title" not in r and "abstract" not in r for r in result))

    def test_duplicate_unknown_edition_and_changed_baseline_status_fail(self):
        m = api()
        for change in ("duplicate", "edition", "status", "whitespace"):
            rows = inventory()
            if change == "duplicate":
                rows[-1] = rows[0]
            elif change == "edition":
                rows[0]["venue_edition"] = "CVPR2030"
            elif change == "status":
                rows[0]["v4_has_topic"] = "false"
            else:
                rows[0]["paper_id"] += " "
            with self.subTest(change=change), self.assertRaises(ValueError):
                m.select_sample(rows, set())

    def test_insufficient_stratum_stops_instead_of_replacing_papers(self):
        rows = inventory()
        excluded = {r["paper_id"] for r in rows if r["venue_edition"] == "CVPR2024"
                    and r["v4_has_topic"] and not r["paper_id"].endswith(tuple(f"_{i:03}" for i in range(14)))}
        with self.assertRaisesRegex(ValueError, "15|stratum"):
            api().select_sample(rows, excluded)

    def test_discovery_excludes_holdout_and_all_historical_exposures(self):
        m = api()
        rows = inventory()
        excluded = {rows[0]["paper_id"]}
        selected = m.select_sample(rows, excluded)
        allowed = m.discovery_ids(rows, selected, excluded)
        holdout = {r["paper_id"] for r in selected if r["split"] == "holdout"}
        self.assertEqual(len(allowed), 1699)
        self.assertFalse(set(allowed) & (excluded | holdout))
        self.assertTrue({r["paper_id"] for r in selected if r["split"] == "dev"} <= set(allowed))

    def test_tampered_sample_or_missing_holdout_fails_review_and_discovery(self):
        m = api()
        rows = inventory()
        selected = m.select_sample(rows, set())
        for bad in (selected[:-1], [dict(r, split="dev") for r in selected]):
            with self.assertRaises(ValueError):
                m.review_sample(rows, set(), bad)
            with self.assertRaises(ValueError):
                m.discovery_ids(rows, bad, set())


def annotation_fixture():
    pid = "cvf:CVPR2024:fixture_001"
    text = "Méthode 🧪 uses diffusion models."
    sha = hashlib.sha256(text.encode()).hexdigest()
    texts = {("title", pid): dict(normalized_text=text, text_version_id="text:v2:title",
                                  normalized_text_sha256=sha)}
    sample = [dict(paper_id=pid, venue_edition="CVPR2024", v4_has_topic=True, split="dev",
                   title_text_version_id="text:v2:title", title_sha256=sha,
                   abstract_text_version_id="text:v2:abstract", abstract_sha256="b" * 64)]
    row = dict(paper_id=pid, relation_type="USES_METHOD", entity_id="method:diffusion-model",
               field_name="title", start_char=15, end_char=31, evidence_text="diffusion models",
               text_version_id="text:v2:title", normalized_text_sha256=sha,
               annotator="A", source="human", decision="accept", reason="uses the method")
    return sample, texts, row


class AnnotationTests(unittest.TestCase):
    def test_unicode_offsets_and_locked_title_text_are_validated(self):
        sample, texts, row = annotation_fixture()
        api().validate_annotations([row], sample, texts, {"method:diffusion-model": "Method"}, "A")

    def test_stale_hash_utf16_offsets_and_wrong_field_fail(self):
        sample, texts, row = annotation_fixture()
        for key, value in (("start_char", 16), ("end_char", 999),
                           ("field_name", "abstract"), ("normalized_text_sha256", "f" * 64),
                           ("text_version_id", "text:v2:stale"), ("annotator", "B"),
                           ("source", "model_proposal"), ("start_char", True)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                api().validate_annotations([dict(row, **{key: value})], sample, texts,
                                          {"method:diffusion-model": "Method"}, "A")

    def test_out_of_dictionary_keeps_null_and_requires_name_type_evidence(self):
        sample, texts, row = annotation_fixture()
        row.update(entity_id=None, canonical_name="New method", entity_type="Method")
        api().validate_annotations([row], sample, texts, {}, "A")
        for changes in ({"canonical_name": ""}, {"entity_type": "Task"},
                        {"entity_id": "method:invented"}):
            with self.assertRaises(ValueError):
                api().validate_annotations([dict(row, **changes)], sample, texts, {}, "A")


def score_fixture():
    sample = [dict(paper_id=f"cvf:CVPR2024:fixture_{i}", venue_edition="CVPR2024",
                   v4_has_topic=state, split="holdout") for i, state in enumerate((True, False))]
    p, q = [r["paper_id"] for r in sample]
    gold = [dict(paper_id=p, relation_type="USES_METHOD", entity_id="method:a", decision="accept"),
            dict(paper_id=q, relation_type="STUDIES_TASK", entity_id="task:a", decision="accept"),
            dict(paper_id=q, relation_type="USES_METHOD", entity_id=None, decision="accept",
                 canonical_name="Unmapped", entity_type="Method")]
    predictions = [dict(paper_id=p, relation_type="USES_METHOD", entity_id="method:a"),
                   dict(paper_id=p, relation_type="USES_METHOD", entity_id="method:b")]
    tracking = [dict(paper_id=r["paper_id"], fields=["title", "abstract"], complete=True,
                     confirmed_by=["A", "B"], source="human") for r in sample]
    populations = {("CVPR2024", True): 80, ("CVPR2024", False): 20}
    return sample, gold, predictions, tracking, populations


class EvaluationTests(unittest.TestCase):
    def score(self, fixture=None):
        sample, gold, pred, tracking, populations = fixture or score_fixture()
        return api().evaluate(sample, gold, pred, populations,
                              target_entities={"method:a": "Method", "method:b": "Method", "task:a": "Task"},
                              review_status=tracking)

    def test_weights_apply_to_counts_before_ratios_and_unknowns_stay_separate(self):
        score = self.score()
        self.assertEqual(score["raw"]["tp"], 1)
        self.assertEqual(score["raw"]["fp"], 1)
        self.assertEqual(score["raw"]["fn"], 1)
        self.assertEqual(score["weighted"]["tp"], 80)
        self.assertEqual(score["weighted"]["fp"], 80)
        self.assertEqual(score["weighted"]["fn"], 20)
        self.assertAlmostEqual(score["weighted"]["precision"], .5)
        self.assertAlmostEqual(score["weighted"]["recall"], .8)
        self.assertAlmostEqual(score["weighted"]["f1"], 160 / 260)
        self.assertEqual(score["out_of_dictionary"]["relations"], 1)
        self.assertEqual(score["out_of_dictionary"]["papers"], 1)
        self.assertEqual(score["by_relation"]["STUDIES_TASK"]["raw"]["fn"], 1)
        self.assertEqual(len(score["strata"]), 2)
        self.assertEqual(score["by_edition"]["CVPR2024"]["papers"], 2)

    def test_multiple_spans_and_title_abstract_mentions_count_as_one_edge(self):
        fixture = score_fixture()
        fixture[1].append(dict(fixture[1][0], field_name="abstract"))
        fixture[2].append(dict(fixture[2][0], field_name="title"))
        self.assertEqual(self.score(fixture)["raw"]["tp"], 1)

    def test_zero_relation_papers_need_explicit_complete_review(self):
        fixture = score_fixture()
        fixture[1].clear()
        result = self.score(fixture)
        self.assertEqual(result["papers"], 2)
        self.assertEqual(result["raw"]["fp"], 2)
        self.assertIsNone(result["raw"]["recall"])

    def test_unresolved_gold_missing_papers_or_model_labels_block_scoring(self):
        for kind in ("missing", "abstract_only", "model", "unsigned", "unresolved"):
            fixture = copy.deepcopy(score_fixture())
            if kind == "missing":
                fixture[3].pop()
            elif kind == "abstract_only":
                fixture[3][0]["fields"] = ["abstract"]
            elif kind == "model":
                fixture[3][0]["source"] = "model_proposal"
            elif kind == "unsigned":
                fixture[3][0]["confirmed_by"] = ["A"]
            else:
                fixture[1][0]["decision"] = "uncertain"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.score(fixture)

    def test_unknown_ids_in_predictions_and_missing_population_fail(self):
        for kind in ("prediction", "population", "outsider"):
            fixture = copy.deepcopy(score_fixture())
            if kind == "prediction":
                fixture[2][0]["entity_id"] = "method:unlocked"
            elif kind == "population":
                fixture[4].pop(("CVPR2024", False))
            else:
                fixture[2][0]["paper_id"] = "cvf:CVPR2024:outsider"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.score(fixture)


class PublicationTests(unittest.TestCase):
    def test_c2_checks_AB_confirmation_and_committed_inference_identity(self):
        # Windows patch.dict in earlier tests can drop empty GIT_CONFIG_VALUE_n.
        # A temporary Git repository must not inherit caller repository overrides.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_CONFIG_")
               and k not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}}
        with patch.dict(os.environ, env, clear=True):
            self.assert_committed_c2_lock()

    def assert_committed_c2_lock(self):
        m = api()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            required = {"src/nlp/v5_coverage.py", "src/nlp/v4_experimental.py", "config/a_h7_v5_release.json",
                        "config/a_trend_dictionary_v5.json", "src/gold/topic_coverage.py", "src/gold/topic_coverage_eval.py"}
            files = {p: b"# synthetic fixture\n" for p in required}
            files["config/a_h7_v5_release.json"] = m.json_bytes(dict(configuration="candidate", dictionary_path=
                "config/a_trend_dictionary_v5.json", inference_config_path="inference.json"))
            files["inference.json"] = m.json_bytes(dict(status="frozen", model="fixture-model", model_digest="a" * 64,
                scope="abstract", system="system", prefix="prefix", prompt_sha256=m.digest(b"system\nprefix")))
            m.publish_new(root, files)
            for command in (["git", "init", "-q"], ["git", "add", "."],
                            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture"]):
                result = subprocess.run(command, cwd=root, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr.decode("utf8", errors="replace"))
            commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            lock = dict(checkpoint="C2", status="locked", confirmed_by=["A", "B"], c0_protocol_sha256="b" * 64,
                        code_commit=commit, files_sha256_lf={p: m.digest(b) for p, b in files.items()},
                        inference_config="inference.json", model=dict(id="fixture-model", revision="a" * 64,
                        weights_sha256="a" * 64), prompt_sha256=m.digest(b"system\nprefix"))
            lock_path = root / "lock.json"
            lock_path.write_bytes(m.json_bytes(lock))
            m.verify_candidate_lock(root, "lock.json")
            for change in ({"confirmed_by": ["A"]}, {"model": dict(id="fixture-model", revision="a" * 64,
                                weights_sha256="0" * 64)}, {"prompt_sha256": "0" * 64}, {"c0_protocol_sha256": ""}):
                with self.subTest(change=change):
                    lock_path.write_bytes(m.json_bytes(dict(lock, **change)))
                    with self.assertRaises(ValueError):
                        m.verify_candidate_lock(root, "lock.json")

    def test_h5_binding_checks_snapshot_and_hash_not_only_path(self):
        m = api()
        expected = [dict(path="h5/snapshot_manifest.json", snapshot_id="snapshot:old", sha256="a" * 64)]
        for changes in ({"snapshot_id": "snapshot:new"}, {"sha256": "b" * 64}):
            with self.assertRaises(ValueError):
                m.verify_input_bindings([dict(expected[0], **changes)], expected)

    def test_pinned_text_config_survives_git_LF_checkout(self):
        m = api()
        cfg = json.loads((m.ROOT / "config/a_topic_coverage_v5.json").read_bytes())
        path = "config/trend_graph.json"
        cfg["baseline"]["file_hashes"][path] = m.digest((m.ROOT / path).read_bytes().replace(b"\r\n", b"\n"))
        rows, _ = m.load_inventory(m.ROOT, cfg)
        self.assertEqual(len(rows), 1750)

    def test_preflight_rejects_changed_pinned_baseline(self):
        m = api()
        cfg = json.loads((m.ROOT / "config/a_topic_coverage_v5.json").read_bytes())
        cfg["baseline"]["file_hashes"]["config/active_release.json"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "Baseline.*hash"):
            m.load_inventory(m.ROOT, cfg)

    def prepare_folder(self, folder, rows=None, bindings=()):
        m = api()
        inv = m.csv_bytes(rows or inventory(), m.INVENTORY_FIELDS)
        exc = m.csv_bytes([], m.EXCLUSION_FIELDS)
        protocol = dict(version="topic-coverage-v5-c0-v1", seed=20261210, snapshot_id="snapshot:fixture",
                        inventory_sha256=m.digest(inv), exclusions_sha256=m.digest(exc),
                        sampler_sha256_lf=m.digest(Path(m.__file__).read_bytes().replace(b"\r\n", b"\n")),
                        input_bindings=list(bindings), strata=[dict(venue_edition=e, v4_has_topic=s, N_h=175)
                                for e in EDITIONS for s in (False, True)])
        body = m.json_bytes(protocol)
        m.publish_new(folder, {"inventory_a.csv": inv, "exposure_exclusions.csv": exc, "protocol.json": body})
        receipt = dict(status="complete", confirmed_by=["A", "B"], inventory_sha256=m.digest(inv),
                       exclusions_sha256=m.digest(exc), protocol_sha256=m.digest(body))
        receipt_path = folder / "exposure_receipt.json"
        receipt_path.write_bytes(m.json_bytes(receipt))
        return receipt_path

    def test_b_sample_cli_contract_replays_and_rejects_changed_csv(self):
        m = api()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            receipt = self.prepare_folder(root)
            output = m.sample_files(root, receipt)
            self.assertEqual(output, m.sample_files(root, receipt))
            m.publish_new(root / "sample", output)
            selected = m.verify_sample_files(root, root / "sample", receipt)
            self.assertEqual(len(selected), 150)
            (root / "sample/dev_ids.csv").write_bytes(output["dev_ids.csv"] + b"tamper\n")
            with self.assertRaises(ValueError):
                m.verify_sample_files(root, root / "sample", receipt)

    def test_sample_replay_survives_CRLF_checkout(self):
        m = api()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            receipt = self.prepare_folder(root)
            m.publish_new(root / "sample", m.sample_files(root, receipt))
            for path in root.rglob("*"):
                if path.is_file():
                    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(len(m.verify_sample_files(root, root / "sample", receipt)), 150)

    def test_fabricated_frame_or_changed_sampler_blocks_sampling(self):
        m = api()
        for kind in ("frame", "sampler"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                receipt = self.prepare_folder(root)
                protocol = json.loads((root / "protocol.json").read_bytes())
                if kind == "frame":
                    protocol["strata"][0]["N_h"] = 999
                else:
                    protocol["sampler_sha256_lf"] = "f" * 64
                (root / "protocol.json").write_bytes(m.json_bytes(protocol))
                confirmation = json.loads(receipt.read_bytes())
                confirmation["protocol_sha256"] = m.digest((root / "protocol.json").read_bytes())
                receipt.write_bytes(m.json_bytes(confirmation))
                with self.assertRaises(ValueError):
                    m.sample_files(root, receipt)

    def test_holdout_gate_requires_C2_before_reading_any_annotation_input(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "C2"):
                api().evaluate_files(Path(d), split="holdout", candidate_lock=None)

    def test_compare_two_h7_exports_against_same_title_abstract_gold(self):
        m = api()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            value = "We use method A."
            sha = m.digest(value.encode())
            rows = inventory()
            for row in rows:
                row.update(title_sha256=sha, abstract_sha256=sha)
            selected = m.select_sample(rows, set())
            dev = [r for r in selected if r["split"] == "dev"]
            text_rows = [dict(paper_id=r["paper_id"], field_name=f, normalized_text=value,
                              normalized_text_sha256=sha, text_version_id=r[f + "_text_version_id"])
                         for r in dev for f in ("title", "abstract")]
            gold = [dict(paper_id=r["paper_id"], field_name="title", text_version_id=r["title_text_version_id"],
                         normalized_text_sha256=sha, start_char=7, end_char=15, evidence_text="method A",
                         relation_type="USES_METHOD", entity_id="method:a", annotator="AB", source="human",
                         decision="accept", reason="explicit current method") for r in dev[:2]]
            review = [dict(paper_id=r["paper_id"], fields=["title", "abstract"], complete=True,
                           confirmed_by=["A", "B"], source="human") for r in dev]
            def jsonl(name, records):
                (root / name).write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in records))
            jsonl("texts.jsonl", text_rows)
            jsonl("gold.jsonl", gold)
            jsonl("review.jsonl", review)
            (root / "dictionary.json").write_text(json.dumps(dict(tasks=[], methods=[dict(id="method:a")], datasets=[])))
            inference_path = "config/a_slm_inference_v1.json"
            inference = m.json_bytes(dict(status="frozen", scope="abstract", model="fixture-model", model_digest="a" * 64))
            cfg_body = m.json_bytes(dict(configuration="candidate", dictionary_path="dictionary.json",
                                        inference_config_path=inference_path))
            m.publish_new(root, {inference_path: inference, "candidate_config.json": cfg_body})
            receipts = [dict(paper_id=r["paper_id"], text_version_id=r["abstract_text_version_id"],
                normalized_text_sha256=sha, protocol_sha256=m.digest(inference), venue_edition=r["venue_edition"],
                attempts=[dict(valid=True)]) for r in dev]
            for folder, relations in (("data/processed/mxh_cv_trend_v4/nlp", gold[:1]), ("candidate", gold)):
                evidence = [dict(r, evidence_id=f"evidence:{i}") for i, r in enumerate(relations)]
                edges = [dict(src=r["paper_id"], type="USES_METHOD", dst="method:a",
                              evidence_ids=json.dumps([f"evidence:{i}"])) for i, r in enumerate(relations)]
                edge_body = m.csv_bytes(edges, ["src", "type", "dst", "evidence_ids"])
                ev_body = b"".join(json.dumps(r).encode() + b"\n" for r in evidence)
                provenance = b"".join(json.dumps(r).encode() + b"\n" for r in receipts)
                dictionary_hash = m.digest((root / "dictionary.json").read_bytes())
                bodies = {"edges.csv": edge_body, "evidence.jsonl": ev_body, "inference_provenance.jsonl": provenance,
                          "summary.json": m.json_bytes(dict(config_sha256=m.digest(cfg_body), dictionary_sha256=dictionary_hash))}
                counts = {"edges.csv": len(relations), "evidence.jsonl": len(relations), "inference_provenance.jsonl": 100,
                          "summary.json": 1}
                manifest = dict(snapshot_id="snapshot:" + folder, graph_ready=True, fixture=False,
                                configuration="candidate", dictionary_versions={"v5": "v5:" + dictionary_hash},
                                model="fixture-model:" + "a" * 64,
                                files=[dict(path=folder + "/" + name, sha256=m.digest(body), record_count=counts[name])
                                       for name, body in bodies.items()])
                m.publish_new(root / folder, dict(bodies, **{"snapshot_manifest.json": m.json_bytes(manifest)}))
            baseline_path = "data/processed/mxh_cv_trend_v4/nlp/snapshot_manifest.json"
            receipt = self.prepare_folder(root, rows, bindings=[dict(path=baseline_path,
                sha256=m.digest((root / baseline_path).read_bytes()))])
            m.publish_new(root / "sample", m.sample_files(root, receipt))
            inputs = dict(preflight_dir=".", sampling_dir="sample", exposure_receipt="exposure_receipt.json",
                          dictionary="dictionary.json", texts="texts.jsonl", gold="gold.jsonl", review_status="review.jsonl",
                          v4_nlp="data/processed/mxh_cv_trend_v4/nlp", candidate_nlp="candidate",
                          candidate_config="candidate_config.json")
            result = m.evaluate_files(root, split="dev", inputs=inputs)
            self.assertEqual(result["reports"]["v4"]["raw"]["recall"], .5)
            self.assertEqual(result["reports"]["candidate"]["raw"]["recall"], 1)
            self.assertEqual(result["reports"]["v4"]["papers"], 100)
            self.assertFalse(result["official_quality_claim"])
            for kind in ("stale_empty_paper", "substituted_candidate", "missing_inference"):
                with self.subTest(kind=kind):
                    if kind == "stale_empty_paper":
                        stale = copy.deepcopy(text_rows)
                        stale[-1]["normalized_text"] = "stale text in a zero-relation paper"
                        jsonl("texts.jsonl", stale)
                    elif kind == "substituted_candidate":
                        inputs["candidate_nlp"] = inputs["v4_nlp"]
                    else:
                        manifest_path = root / "candidate/snapshot_manifest.json"
                        manifest = json.loads(manifest_path.read_bytes())
                        manifest["files"] = [f for f in manifest["files"] if not f["path"].endswith("inference_provenance.jsonl")]
                        manifest_path.write_bytes(m.json_bytes(manifest))
                    with self.assertRaises(ValueError):
                        m.evaluate_files(root, split="dev", inputs=inputs)
                    jsonl("texts.jsonl", text_rows)
                    inputs["candidate_nlp"] = "candidate"

    def test_output_is_replayable_and_does_not_overwrite_different_files(self):
        m = api()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            m.publish_new(root, {"protocol.json": b"original\n"})
            m.publish_new(root, {"protocol.json": b"original\n"})
            with self.assertRaises(ValueError):
                m.publish_new(root, {"new.csv": b"new", "protocol.json": b"changed"})
            self.assertEqual((root / "protocol.json").read_bytes(), b"original\n")
            self.assertFalse((root / "new.csv").exists())

    def test_pending_or_wrong_hash_exposure_receipt_cannot_unlock_sampling(self):
        m = api()
        good = dict(status="complete", confirmed_by=["A", "B"], inventory_sha256="a" * 64,
                    exclusions_sha256="b" * 64, protocol_sha256="c" * 64)
        m.verify_exposure_receipt(good, "a" * 64, "b" * 64, "c" * 64)
        for change in ({"confirmed_by": ["A"]}, {"exclusions_sha256": "f" * 64}, {"status": "pending"}):
            with self.assertRaises(ValueError):
                m.verify_exposure_receipt(dict(good, **change), "a" * 64, "b" * 64, "c" * 64)


if __name__ == "__main__":
    unittest.main()
