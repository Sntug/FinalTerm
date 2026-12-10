"""B-side v5 readiness, snapshot isolation, shard completeness, and release guard checks."""
import csv
import json
from pathlib import Path
import unittest

from src.analysis.sna import conclusion as sna_conclusion
from src.collect.common import REPO_ROOT


def validate_shard_union(cvpr_ids, iccv_ids, *, expected_cvpr=1050, expected_iccv=700):
    """Verify CVPR + ICCV shard counts, non-overlap, and 1,750 unique Paper IDs."""
    cvpr_set, iccv_set = set(cvpr_ids), set(iccv_ids)
    if len(cvpr_ids) != len(cvpr_set) or len(iccv_ids) != len(iccv_set):
        raise ValueError("Duplicate paper IDs inside shard")
    overlap = cvpr_set & iccv_set
    if overlap:
        raise ValueError(f"Cross-shard duplicate paper IDs: {len(overlap)}")
    if len(cvpr_set) != expected_cvpr or len(iccv_set) != expected_iccv:
        raise ValueError(f"Shard count mismatch: cvpr={len(cvpr_set)} iccv={len(iccv_set)}")
    total = cvpr_set | iccv_set
    if len(total) != expected_cvpr + expected_iccv:
        raise ValueError(f"Total unique IDs != {expected_cvpr + expected_iccv}: {len(total)}")
    return total


def verify_manifest_alignment(manifests):
    """Reject mixed snapshots when H8/H9/H10/H12 manifests disagree on snapshot identity."""
    pairs = {(m["snapshot_id"], m["content_sha256"]) for m in manifests.values()}
    if len(pairs) != 1:
        raise ValueError(f"Mixed snapshot manifests detected: {manifests}")


class V5ReadinessTests(unittest.TestCase):
    def test_v5_configs_are_isolated_and_enforce_full_sna_recompute(self):
        cfg_paths = [
            REPO_ROOT / "config/b_graph_v5.json",
            REPO_ROOT / "config/b_sna_v5.json",
            REPO_ROOT / "config/b_embed_v5.json",
            REPO_ROOT / "config/b_rag_v5.json",
        ]
        for p in cfg_paths:
            self.assertTrue(p.is_file(), f"Missing {p}")
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("mxh_cv_trend_v4", text)

        graph_cfg = json.loads((REPO_ROOT / "config/b_graph_v5.json").read_text(encoding="utf-8"))
        self.assertEqual(graph_cfg["output_dir"], "data/processed/mxh_cv_trend_v5/graph")
        self.assertEqual(graph_cfg["nlp_manifest"], "data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json")
        by_ed = {e["name"]: e for e in graph_cfg["editions"]}
        self.assertEqual(by_ed["CVPR2026"]["h5_dir"], "data/processed/cvpr2026/h5_metadata_v2_r2")
        self.assertEqual(by_ed["CVPR2026"]["snapshots_dir"], "data/processed/cvpr2026/h5_metadata_v2_r2/paper_snapshots")

        sna_cfg = json.loads((REPO_ROOT / "config/b_sna_v5.json").read_text(encoding="utf-8"))
        self.assertEqual(sna_cfg["snapshot"], "data/processed/mxh_cv_trend_v5/graph")
        self.assertEqual(sna_cfg["out"], "outputs/trend/v5/sna")
        self.assertIs(sna_cfg["reuse_allowed"], False)
        self.assertNotIn("source_sna", sna_cfg)
        self.assertNotIn("source_snapshot", sna_cfg)
        self.assertEqual(sna_cfg["seed"], 42)
        self.assertEqual(sna_cfg["reference_networks"], 5)

        embed_cfg = json.loads((REPO_ROOT / "config/b_embed_v5.json").read_text(encoding="utf-8"))
        self.assertEqual(embed_cfg["input_dir"], "data/processed/mxh_cv_trend_v5/graph")
        self.assertEqual(embed_cfg["output_dir"], "outputs/trend/v5/embed")

        rag_cfg = json.loads((REPO_ROOT / "config/b_rag_v5.json").read_text(encoding="utf-8"))
        self.assertTrue(all("mxh_cv_trend_v5" in p for p in rag_cfg["lexicon"]))

    def test_shard_completeness_and_deduplication_contract(self):
        cvpr = [f"cvf:CVPR:{i}" for i in range(1050)]
        iccv = [f"cvf:ICCV:{i}" for i in range(700)]
        self.assertEqual(len(validate_shard_union(cvpr, iccv)), 1750)

        with self.assertRaises(ValueError):
            validate_shard_union(cvpr[:-1], iccv)
        with self.assertRaises(ValueError):
            validate_shard_union(cvpr + [cvpr[0]], iccv)
        with self.assertRaises(ValueError):
            validate_shard_union(cvpr[:-1] + [iccv[0]], iccv)

    def test_mixed_snapshot_manifests_rejected(self):
        ok = {
            "h8": {"snapshot_id": "v5-aaa", "content_sha256": "111"},
            "h9": {"snapshot_id": "v5-aaa", "content_sha256": "111"},
            "h10a": {"snapshot_id": "v5-aaa", "content_sha256": "111"},
            "h12": {"snapshot_id": "v5-aaa", "content_sha256": "111"},
        }
        verify_manifest_alignment(ok)

        mixed = {**ok, "h9": {"snapshot_id": "v4-882dea0c", "content_sha256": "000"}}
        with self.assertRaises(ValueError):
            verify_manifest_alignment(mixed)

    def test_small_world_negative_conclusion_preserved(self):
        res = sna_conclusion(
            sigma=6.5,
            path_ratio=1.12,
            reachable_share=0.14,
            lcc_share=0.35,
            max_path_ratio=1.5,
            min_reachable_share=0.5,
        )
        self.assertEqual(res["lcc"], "small_world_signs")
        self.assertEqual(res["whole_network"], "insufficient_evidence")

    def test_active_release_keeps_v4_default_and_v3_rollback(self):
        rel = json.loads((REPO_ROOT / "config/active_release.json").read_text(encoding="utf-8"))
        self.assertEqual(rel["default"], "v4")
        self.assertIn("v4", rel["releases"])
        self.assertIn("v3", rel["releases"])

    def test_assisted_adjudicated_dev_excludes_holdout_and_keeps_provenance(self):
        audit_dir = REPO_ROOT / "outputs/trend/v5/audit"
        with (audit_dir / "c0_r2/holdout_ids.csv").open(encoding="utf-8") as f:
            holdout_ids = {r["paper_id"] for r in csv.DictReader(f)}
        with (audit_dir / "adjudicated_dev.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 0)
        adj_ids = {r["paper_id"] for r in rows}
        self.assertFalse(adj_ids & holdout_ids)
        self.assertTrue(all(r["official_gold"] == "False" for r in rows))
        self.assertTrue(all(r["reference_kind"] == "assisted_adjudicated_dev" for r in rows))
