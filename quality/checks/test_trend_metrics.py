"""SPEC §6.3 fixtures: denominators, gates, exact tests and immutable replay."""
import copy
import json
import math
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from src.collect.common import REPO_ROOT, publish
from src.clean.text import sha256
from src.trend.inputs import checked_json, manifest_bundle, selection_check, validate_receipt
from src.trend.pipeline import TABLES, calculate, run, validate_config
from src.trend.stats import benjamini_hochberg, comparison_gate, fisher_two_sided, ratio, wilson


def config():
    return json.loads((REPO_ROOT / "config/trend_metrics.json").read_text("utf-8"))


def fixture():
    editions = {}
    for name in config()["selection_locks"]:
        editions[name] = dict(selected_count=350, text_count=350, nlp_count=350,
                              eligible_ids={f"{name}:{i}" for i in range(350)}, selection_verified=True)
    topics = {"task:a": dict(topic_id="task:a", topic_type="Task", topic_name="A"),
              "method:b": dict(topic_id="method:b", topic_type="Method", topic_name="B"),
              "dataset:c": dict(topic_id="dataset:c", topic_type="Dataset", topic_name="C")}
    links = [(f"CVPR2024:{i}", "task:a") for i in range(14)] + [(f"CVPR2025:{i}", "task:a") for i in range(28)]
    return dict(editions=editions, topics=topics, links=links, snapshot_id="fixture")


class StatisticsTests(unittest.TestCase):
    def test_wilson_known_example_and_extremes(self):
        lo, hi = wilson(14, 350)
        self.assertAlmostEqual(lo, 0.0239743, places=6)
        self.assertAlmostEqual(hi, 0.0660136, places=6)
        self.assertAlmostEqual(wilson(0, 350)[0], 0)
        self.assertAlmostEqual(wilson(350, 350)[1], 1)
        self.assertEqual(wilson(0, 0), (None, None))
        self.assertIsNone(ratio(0, 0))

    def test_fisher_reference_and_symmetry(self):
        p = fisher_two_sided(1, 10, 11, 14)
        self.assertAlmostEqual(p, 0.0027594561852200836)
        self.assertEqual(p, fisher_two_sided(11, 14, 1, 10))
        self.assertEqual(p, fisher_two_sided(9, 10, 3, 14))
        self.assertEqual(fisher_two_sided(0, 350, 0, 350), 1)
        self.assertIsNone(fisher_two_sided(0, 0, 0, 10))

    def test_fisher_exhaustive_small_tables_against_factorial_definition(self):
        # Independent factorial form; all tables with both sample sizes 1..6.
        fact = math.factorial
        for n1 in range(1, 7):
            for n2 in range(1, 7):
                for a in range(n1 + 1):
                    for c in range(n2 + 1):
                        k, total = a + c, n1 + n2
                        def prob(x):
                            return Fraction(fact(n1) * fact(n2) * fact(k) * fact(total - k),
                                            fact(total) * fact(x) * fact(n1 - x) * fact(k - x) * fact(n2 - k + x))
                        observed = prob(a)
                        expected = sum((p for x in range(max(0, k - n2), min(k, n1) + 1)
                                        if (p := prob(x)) <= observed), Fraction())
                        self.assertAlmostEqual(fisher_two_sided(a, n1, c, n2), float(expected))

    def test_bh_full_family_ties_and_empty(self):
        actual = benjamini_hochberg([0.01, 0.04, 0.03, 0.002])
        for a, b in zip(actual, [0.02, 0.04, 0.04, 0.008]):
            self.assertAlmostEqual(a, b)
        self.assertEqual(benjamini_hochberg([1, 1, 0, 0]), [1, 1, 0, 0])
        self.assertEqual(benjamini_hochberg([]), [])

    def test_invalid_statistical_inputs(self):
        for args in ((1, 0), (-1, 10), (11, 10), (True, 10), (1.0, 10)):
            with self.assertRaises(ValueError):
                wilson(*args)
        for values in ([float("nan")], [float("inf")], [-0.1], [1.1]):
            with self.assertRaises(ValueError):
                benjamini_hochberg(values)


class MetricsTests(unittest.TestCase):
    def test_spec_14_to_28_counts_do_not_multiply_by_authors_or_mentions(self):
        data = fixture()
        data["links"] *= 60
        tables = calculate(data, config())
        row = next(r for r in tables["topic_change.csv"] if r["pair_id"] == "CVPR2024_2025" and r["topic_id"] == "task:a")
        self.assertEqual((row["x_before"], row["n_before"], row["share_before"]), (14, 350, .04))
        self.assertEqual((row["x_after"], row["n_after"], row["share_after"]), (28, 350, .08))
        self.assertAlmostEqual(row["delta_pp"], 4)
        # 322 eligible papers have no topic in the second edition, but remain in n.
        self.assertEqual(len(data["editions"]["CVPR2025"]["eligible_ids"]), 350)

    def test_all_five_tables_and_zero_topics(self):
        tables = calculate(fixture(), config())
        self.assertEqual(set(tables), set(TABLES))
        self.assertEqual([len(tables[n]) for n in TABLES], [15, 9, 9, 3, 3])
        self.assertTrue(all(r["share"] == 0 and r["n"] == 350 for r in tables["topic_share.csv"] if r["topic_id"] == "dataset:c"))

    def test_empty_denominator_is_null_and_descriptive(self):
        data = fixture()
        data["editions"]["CVPR2025"].update(eligible_ids=set(), text_count=0, nlp_count=0)
        tables = calculate(data, config())
        row = next(r for r in tables["topic_share.csv"] if r["edition"] == "CVPR2025")
        self.assertIsNone(row["share"])
        self.assertIsNone(row["wilson95_low"])
        for row in tables["topic_change.csv"]:
            if "CVPR2025" in (row["before"], row["after"]):
                self.assertEqual(row["label"], "chỉ mô tả")
                self.assertIsNone(row["delta_pp"])
                self.assertIsNone(row["p_value"])

    def test_failed_selection_text_and_nlp_gates_keep_descriptive_delta(self):
        for change, reason in ((dict(selection_verified=False), "selection_rule_not_verified"),
                               (dict(text_count=332), "text_count_below_threshold"),
                               (dict(nlp_count=332), "nlp_count_below_threshold")):
            data = fixture()
            data["editions"]["CVPR2024"].update(change)
            tables = calculate(data, config())
            row = next(r for r in tables["topic_change.csv"] if r["pair_id"] == "CVPR2024_2025" and r["topic_id"] == "task:a")
            self.assertAlmostEqual(row["delta_pp"], 4)
            self.assertEqual(row["label"], "chỉ mô tả")
            self.assertIsNone(row["q_value"])
            self.assertTrue(any(reason in r for r in row["reasons"]))
            self.assertFalse(any(r["is_candidate"] for r in tables["emerging.csv"] if r["pair_id"] == row["pair_id"]))

    def test_gate_inclusive_boundaries_and_coverage_gap(self):
        a = dict(selected_count=100, text_count=95, nlp_count=95, eligible_ids={"a"}, selection_verified=True)
        b = dict(a, text_count=100)
        self.assertTrue(comparison_gate(a, b, config()["gate"])[0])
        policy = dict(config()["gate"], min_text_coverage=.90)
        a["text_count"] = 94
        self.assertIn("text_coverage_gap_exceeds_threshold", comparison_gate(a, b, policy)[1])

    def test_bh_includes_all_topic_types_before_filters(self):
        tables = calculate(fixture(), config())
        rows = [r for r in tables["topic_change.csv"] if r["pair_id"] == "CVPR2024_2025"]
        self.assertEqual({r["bh_family_size"] for r in rows}, {3})
        actual = [r["q_value"] for r in rows]
        self.assertEqual(actual, benjamini_hochberg([r["p_value"] for r in rows]))
        nonzero = next(r for r in rows if r["topic_id"] == "task:a")
        self.assertAlmostEqual(nonzero["q_value"], min(1, 3 * nonzero["p_value"]))

    def test_evidence_labels_follow_delta_and_strict_alpha(self):
        data = fixture()
        data["links"] += [(f"CVPR2026:{i}", "task:a") for i in range(300)]
        tables = calculate(data, config())
        row = next(r for r in tables["topic_change.csv"] if r["pair_id"] == "CVPR2025_2026" and r["topic_id"] == "task:a")
        self.assertEqual(row["label"], "tăng có bằng chứng")
        cfg = config()
        cfg["alpha"] = row["q_value"]
        row = next(r for r in calculate(data, cfg)["topic_change.csv"] if r["pair_id"] == "CVPR2025_2026" and r["topic_id"] == "task:a")
        self.assertEqual(row["label"], "chưa đủ bằng chứng")
        data["links"] = [(f"CVPR2025:{i}", "task:a") for i in range(300)]
        row = next(r for r in calculate(data, config())["topic_change.csv"] if r["pair_id"] == "CVPR2025_2026" and r["topic_id"] == "task:a")
        self.assertEqual(row["label"], "giảm có bằng chứng")

    def test_emerging_zero_note_and_threshold_boundaries(self):
        for before, after, candidate in ((0, 15, True), (3, 15, True), (4, 15, False), (0, 14, False)):
            data = fixture()
            data["links"] = [(f"CVPR2025:{i}", "task:a") for i in range(before)] + [(f"CVPR2026:{i}", "task:a") for i in range(after)]
            row = next(r for r in calculate(data, config())["emerging.csv"] if r["pair_id"] == "CVPR2025_2026" and r["topic_id"] == "task:a")
            self.assertEqual(row["is_candidate"], candidate)
            self.assertEqual(bool(row["zero_before_note"]), before == 0)

    def test_m5_is_cvpr_minus_iccv_and_descriptive(self):
        row = next(r for r in calculate(fixture(), config())["venue_gap_2025.csv"] if r["topic_id"] == "task:a")
        self.assertEqual((row["left"], row["right"]), ("CVPR2025", "ICCV2025"))
        self.assertAlmostEqual(row["delta_pp"], 8)
        self.assertNotIn("q_value", row)

    def test_order_independent_and_overlapping_eligible_rejected(self):
        data = fixture()
        expected = calculate(data, config())
        data["links"].reverse()
        data["topics"] = dict(reversed(list(data["topics"].items())))
        self.assertEqual(expected, calculate(data, config()))
        data["editions"]["CVPR2025"]["eligible_ids"].add("CVPR2024:0")
        with self.assertRaisesRegex(ValueError, "more than one edition"):
            calculate(data, config())


class IntegrityTests(unittest.TestCase):
    def test_only_explicit_sources_use_lf_hashes_without_rewriting(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            body = b'{\r\n"value":1\r\n}\r\n'
            (root / "test.json").write_bytes(body)
            sources = {}
            checked_json(root, "test.json", sources)
            self.assertEqual(sources["test.json"], sha256(body))
            checked_json(root, "test.json", sources, lf=True)
            self.assertEqual(sources["test.json"], sha256(body.replace(b"\r\n", b"\n")))
            self.assertEqual((root / "test.json").read_bytes(), body)

    def test_bad_config_venue_pair_and_nan_rejected(self):
        cfg = config()
        validate_config(cfg)
        cfg["comparisons"][0]["after"] = "ICCV2025"
        with self.assertRaises(ValueError):
            validate_config(cfg)
        cfg = config()
        cfg["alpha"] = float("nan")
        with self.assertRaises(ValueError):
            validate_config(cfg)

    def test_r1_rejects_fixture_false_pass_and_recount_mismatch(self):
        m = json.loads((REPO_ROOT / "data/processed/mxh_cv_trend/graph/snapshot_manifest.json").read_text("utf-8"))
        r = json.loads((REPO_ROOT / "outputs/trend/snapshot_check.json").read_text("utf-8"))
        validate_receipt(r, m, config()["content_sha256"], "mxh_cv_trend")
        for mutate in (lambda d: d.update(locked=False), lambda d: d["h7"].update(fixture=True),
                       lambda d: d["conditions"]["double_load"].update(load_hashes=["wrong"] * 2),
                       lambda d: d["conditions"]["recount"]["neo4j"].update(edge_count=0)):
            bad = copy.deepcopy(r)
            mutate(bad)
            with self.assertRaises(ValueError):
                validate_receipt(bad, m, config()["content_sha256"], "mxh_cv_trend")

    def test_manifest_hash_pinning_rejects_changed_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "manifest.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Input hash mismatch"):
                manifest_bundle(root, "manifest.json", {}, "0" * 64)

    def test_h3_replays_all_five_original_listings(self):
        cfg = config()
        policy = json.loads((REPO_ROOT / cfg["selection_policy"]).read_text("utf-8"))
        for edition, path in cfg["selection_locks"].items():
            _, verified = selection_check(REPO_ROOT, edition, path, policy, {})
            self.assertTrue(verified, edition)

    def test_publish_preflights_all_files_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a", Path(folder) / "b"
            b.write_bytes(b"old")
            with self.assertRaises(ValueError):
                publish({a: b"new", b: b"different"})
            self.assertFalse(a.exists())
            self.assertEqual(b.read_bytes(), b"old")

    def test_verify_replay_detects_tampering_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake_build = (config(), {"a.csv": b"same", "metrics_manifest.json": b"manifest"},
                          dict(snapshot_id="fixture", row_counts={"a.csv": 1}))
            with patch("src.trend.pipeline.build", return_value=fake_build):
                self.assertTrue(run(root, "export")["passed"])
                self.assertTrue(run(root, "verify")["deterministic_replay"])
                target = root / config()["output_dir"] / "a.csv"
                target.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "replay mismatch"):
                    run(root, "verify")
                self.assertEqual(target.read_bytes(), b"tampered")

    def test_output_cannot_touch_inputs(self):
        fake_build = (config(), {}, dict(snapshot_id="fixture", row_counts={}))
        with patch("src.trend.pipeline.build", return_value=fake_build):
            for path in ("data/processed/mxh_cv_trend/graph", "outputs/trend", "../outside"):
                with self.assertRaises(ValueError):
                    run(REPO_ROOT, "export", output_dir=path)


if __name__ == "__main__":
    unittest.main()
