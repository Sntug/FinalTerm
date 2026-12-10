"""Generate v5 downstream tables (H9 SNA, H10a, H11, H10b, H12) and register v5 without touching v4 or Neo4j."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from unittest.mock import patch

from src.analysis import sna as sna_mod
from src.clean.text import sha256
from src.collect.common import REPO_ROOT, json_bytes, now_utc, within
from src.trend import pipeline as h10a_mod
from src.trend import v4_release
from src.trend.v5_receipt import validate_preview_or_lock_receipt

H9_FILES = (
    "communities.csv",
    "group_ranking.csv",
    "kcore.csv",
    "pagerank_author.csv",
    "pagerank_institution.csv",
    "summary.json",
)


def _write_json(path: Path, payload: object) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json_bytes(payload)
    path.write_bytes(body)
    return body


def _clear_dir(path: Path) -> None:
    """Remove prior generated files so publish() can write updated manifest/receipt hashes cleanly."""
    if path.is_dir():
        for entry in path.iterdir():
            if entry.is_file():
                entry.unlink()


def run(root: Path = REPO_ROOT) -> dict:
    root = Path(root).resolve()
    graph_manifest_rel = "data/processed/mxh_cv_trend_v5/graph/snapshot_manifest.json"
    check_rel = "outputs/trend/v5/snapshot_check.json"
    h7_manifest_rel = "data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json"

    g_manifest_bytes = within(root, graph_manifest_rel).read_bytes()
    g_manifest = json.loads(g_manifest_bytes)
    check_bytes = within(root, check_rel).read_bytes()
    check_doc = json.loads(check_bytes)
    h7_manifest_bytes = within(root, h7_manifest_rel).read_bytes()
    is_preview = check_doc.get("mode") == "offline_preview"

    snapshot_id = g_manifest["snapshot_id"]
    content_hash = check_doc["content_sha256"]
    project_id = g_manifest["project_id"]

    # 1. H9 SNA
    sna_cfg_rel = "config/trend_sna_v5.json"
    sna_out_rel = "outputs/trend/v5/sna"
    sna_cfg = {
        "snapshot": "data/processed/mxh_cv_trend_v5/graph",
        "out": sna_out_rel,
        "periods": ["CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025"],
        "seed": 42,
        "weight": "weight",
        "louvain_resolution": 1.0,
        "pagerank_alpha": 0.85,
        "reference_networks": 20,
        "swaps_per_edge": 10,
        "small_world": {"max_path_ratio": 1.5, "min_reachable_share": 0.5},
    }
    _write_json(root / sna_cfg_rel, sna_cfg)
    sna_out_dir = within(root, sna_out_rel)
    sna_out_dir.mkdir(parents=True, exist_ok=True)
    sna_summary = sna_mod.run(sna_cfg, sna_out_dir)

    file_entries = []
    file_hashes = {}
    for name in H9_FILES:
        fpath = sna_out_dir / name
        raw = fpath.read_bytes()
        digest = sha256(raw)
        file_hashes[name] = digest
        entry = {"path": name, "sha256": digest, "bytes": len(raw)}
        if name.endswith(".csv"):
            with fpath.open("r", encoding="utf-8-sig", newline="") as stream:
                entry["record_count"] = sum(1 for _ in csv.DictReader(stream))
        file_entries.append(entry)

    runtime_rel = f"{sna_out_rel}/runtime_h8.json"
    runtime_bytes = _write_json(
        root / runtime_rel,
        {
            "environment": {
                "project_id": project_id,
                "snapshot_id": snapshot_id,
                "content_hash": content_hash,
                "measured_at": now_utc(),
                "neo4j": "skipped_offline_preview" if is_preview else "verified_double_load",
            },
            "sna": {"files": file_hashes},
        },
    )
    h9_manifest_rel = f"{sna_out_rel}/manifest.json"
    h9_manifest_bytes = _write_json(
        root / h9_manifest_rel,
        {
            "version": "h9-b-1.0.0",
            "project_id": project_id,
            "snapshot_id": snapshot_id,
            "content_sha256": content_hash,
            "code_commit": v4_release._git_head(root) or "unknown",
            "config": {"path": sna_cfg_rel, "sha256": sha256((root / sna_cfg_rel).read_bytes())},
            "files": file_entries,
            "runtime": {"path": runtime_rel, "sha256": sha256(runtime_bytes)},
        },
    )

    # 2. H10a Trend Metrics
    v4_metrics_cfg = json.loads((root / "config/trend_metrics_v4.json").read_text(encoding="utf-8"))
    metrics_cfg_rel = "config/trend_metrics_v5.json"
    metrics_out_rel = "outputs/trend/v5/metrics"
    metrics_cfg = {
        **v4_metrics_cfg,
        "materialization_note": "Materialized on v5 H8 (v5 NLP + rescued OpenAlex works + ROR affiliations + cross-edition reconciliation).",
        "snapshot_manifest": graph_manifest_rel,
        "snapshot_manifest_sha256": sha256(g_manifest_bytes),
        "snapshot_id": snapshot_id,
        "content_sha256": content_hash,
        "lock_report": check_rel,
        "lock_report_sha256": sha256(check_bytes),
        "h7_manifest": h7_manifest_rel,
        "h7_manifest_sha256": sha256(h7_manifest_bytes),
        "allow_offline_preview": is_preview,
        "output_dir": metrics_out_rel,
    }
    metrics_cfg_bytes = _write_json(root / metrics_cfg_rel, metrics_cfg)
    _clear_dir(root / metrics_out_rel)
    if is_preview:
        with patch("src.trend.inputs.validate_receipt", validate_preview_or_lock_receipt):
            h10a_res = h10a_mod.run(root, "export", metrics_cfg_rel)
    else:
        h10a_res = h10a_mod.run(root, "export", metrics_cfg_rel)

    # 3. H11 Queries (offline reference export; no Neo4j)
    v4_queries_cfg = json.loads((root / "config/a_trend_queries_v4.json").read_text(encoding="utf-8"))
    queries_cfg_rel = "config/a_trend_queries_v5.json"
    queries_out_rel = "outputs/trend/v5/h11_a"
    metrics_manifest_rel = f"{metrics_out_rel}/metrics_manifest.json"
    metrics_manifest_bytes = (root / metrics_manifest_rel).read_bytes()
    queries_cfg = {
        **v4_queries_cfg,
        "metrics_config": metrics_cfg_rel,
        "metrics_config_sha256": sha256(metrics_cfg_bytes),
        "metrics_manifest": metrics_manifest_rel,
        "metrics_manifest_sha256": sha256(metrics_manifest_bytes),
        "limit_note": "Synchronized with v5 offline preview snapshot." if is_preview else "Synchronized with v5 Neo4j-locked snapshot.",
        "output_dir": queries_out_rel,
    }
    queries_cfg_bytes = _write_json(root / queries_cfg_rel, queries_cfg)
    _clear_dir(root / queries_out_rel)
    if is_preview:
        with patch("src.trend.inputs.validate_receipt", validate_preview_or_lock_receipt):
            h11_res = v4_release.run_h11(root, "export", queries_cfg_rel)
    else:
        h11_res = v4_release.run_h11(root, "export", queries_cfg_rel)

    # 4. H10b Topic Leaders
    v4_leaders_cfg = json.loads((root / "config/a_topic_leaders_v4.json").read_text(encoding="utf-8"))
    leaders_cfg_rel = "config/a_topic_leaders_v5.json"
    leaders_cfg = {
        **v4_leaders_cfg,
        "query_config": queries_cfg_rel,
        "query_config_sha256": sha256(queries_cfg_bytes),
        "h9_manifest": h9_manifest_rel,
        "h9_manifest_sha256": sha256(h9_manifest_bytes),
        "output_dir": metrics_out_rel,
    }
    _write_json(root / leaders_cfg_rel, leaders_cfg)
    if is_preview:
        with patch("src.trend.inputs.validate_receipt", validate_preview_or_lock_receipt):
            h10b_res = v4_release.run_h10b(root, "export", leaders_cfg_rel)
    else:
        h10b_res = v4_release.run_h10b(root, "export", leaders_cfg_rel)

    # 5. H12 Embeddings
    v4_embed_cfg = json.loads((root / "config/b_embed_v4.json").read_text(encoding="utf-8"))
    embed_cfg_rel = "config/b_embed_v5.json"
    embed_out_rel = "outputs/trend/v5/embed"
    embed_cfg = {
        **v4_embed_cfg,
        "input_dir": "data/processed/mxh_cv_trend_v5/graph",
        "output_dir": embed_out_rel,
        "stability_source": "Same deterministic FastRP + UMAP parameters on v5 H8 snapshot.",
    }
    _write_json(root / embed_cfg_rel, embed_cfg)
    _clear_dir(root / embed_out_rel)
    h12_res = v4_release.run_embed_v4(root, embed_cfg_rel)

    # 6. App configs + active_release.json (keep default = "v4")
    v4_pages = json.loads((root / "config/a_pages_v4.json").read_text(encoding="utf-8"))
    query_manifest_rel = f"{queries_out_rel}/manifest.json"
    pages_cfg_rel = "config/a_pages_v5.json"
    _write_json(
        root / pages_cfg_rel,
        {
            **v4_pages,
            "snapshot_id": snapshot_id,
            "content_sha256": content_hash,
            "metrics_manifest": metrics_manifest_rel,
            "metrics_manifest_sha256": sha256(metrics_manifest_bytes),
            "query_manifest": query_manifest_rel,
            "query_manifest_sha256": sha256((root / query_manifest_rel).read_bytes()),
            "graph_manifest": graph_manifest_rel,
            "query_config": queries_cfg_rel,
            "h9_summary": f"{sna_out_rel}/summary.json",
            "h9_members": f"{sna_out_rel}/communities.csv",
            "h12_manifest": f"{embed_out_rel}/manifest.json",
            "h12_similar": f"{embed_out_rel}/similar_topics.csv",
            "allow_offline_preview": is_preview,
            "display_note": "Display limits only; synchronized v5 preview release." if is_preview else "Display limits only; synchronized v5 release.",
        },
    )

    v4_rag = json.loads((root / "config/b_rag_v4.json").read_text(encoding="utf-8"))
    rag_cfg_rel = "config/b_rag_v5.json"
    _write_json(
        root / rag_cfg_rel,
        {
            **v4_rag,
            "lexicon": [
                "data/processed/mxh_cv_trend_v5/graph/nodes.csv",
                "data/processed/mxh_cv_trend_v5/nlp/nodes.csv",
            ],
        },
    )

    active_path = root / "config/active_release.json"
    active = json.loads(active_path.read_text(encoding="utf-8"))
    active["default"] = "v4"
    active["releases"]["v5"] = {
        "name": "v5",
        "a_pages": pages_cfg_rel,
        "b_rag": rag_cfg_rel,
        "graph_dir": "data/processed/mxh_cv_trend_v5/graph",
        "nlp_dir": "data/processed/mxh_cv_trend_v5/nlp",
        "snapshot_check": check_rel,
        "sna_summary": f"{sna_out_rel}/summary.json",
        "tables": {
            "communities": f"{sna_out_rel}/communities.csv",
            "pagerank_author": f"{sna_out_rel}/pagerank_author.csv",
            "pagerank_institution": f"{sna_out_rel}/pagerank_institution.csv",
            "kcore": f"{sna_out_rel}/kcore.csv",
            "group_ranking": f"{sna_out_rel}/group_ranking.csv",
            "topic_share": f"{metrics_out_rel}/topic_share.csv",
            "topic_change": f"{metrics_out_rel}/topic_change.csv",
            "emerging": f"{metrics_out_rel}/emerging.csv",
            "venue_gap_2025": f"{metrics_out_rel}/venue_gap_2025.csv",
            "comparability": f"{metrics_out_rel}/comparability.csv",
            "topic_leaders": f"{metrics_out_rel}/topic_leaders.csv",
            "similar_topics": f"{embed_out_rel}/similar_topics.csv",
            "topic_umap": f"{embed_out_rel}/topic_umap.csv",
        },
    }
    _write_json(active_path, active)
    return {
        "snapshot_id": snapshot_id,
        "content_sha256": content_hash,
        "sna_coauthor": sna_summary["coauthor"],
        "sna_louvain": sna_summary["louvain"],
        "h10a": h10a_res["row_counts"],
        "h11": h11_res,
        "h10b": h10b_res["rows_by_type"],
        "h12_topics": h12_res.get("topics"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    res = run(REPO_ROOT)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
