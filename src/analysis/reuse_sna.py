"""Reuse H9 SNA outputs for v4 after verifying identical co-author/institution network inputs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from src.collect.common import REPO_ROOT, within
from src.graph.load_neo4j import content_hash, read_snapshot

SNA_CSVS = (
    "communities.csv",
    "group_ranking.csv",
    "kcore.csv",
    "pagerank_author.csv",
    "pagerank_institution.csv",
)
NON_TOPIC_LABELS = {"Paper", "Author", "Institution", "Country", "VenueEdition"}
NON_TOPIC_EDGES = {"AUTHORED", "AFFILIATED_WITH", "BASED_IN", "PUBLISHED_IN", "COAUTHORED_WITH", "COLLABORATED_WITH", "CITES"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _git_head(root: Path) -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()
    except (subprocess.SubprocessError, OSError):
        return None


def _non_topic_signature(nodes, rels):
    kept_nodes = sorted(
        (
            label,
            props["id"],
            props.get("name", ""),
            json.dumps({k: v for k, v in props.items() if k != "snapshot_id"}, sort_keys=True, ensure_ascii=False),
        )
        for label, props in nodes
        if label in NON_TOPIC_LABELS
    )
    kept_rels = sorted(
        (
            src,
            kind,
            dst,
            props.get("weight", 1),
            json.dumps(props.get("paper_ids", []), sort_keys=True),
        )
        for src, kind, dst, props in rels
        if kind in NON_TOPIC_EDGES
    )
    return kept_nodes, kept_rels


def reuse_sna(root: Path, cfg_rel: str = "config/trend_sna_v4.json") -> dict:
    root = Path(root).resolve()
    cfg_path = within(root, cfg_rel)
    cfg = json.loads(cfg_path.read_text("utf-8"))
    v3_graph = within(root, cfg["source_snapshot"])
    v4_graph = within(root, cfg["snapshot"])
    v3_sna = within(root, cfg["source_sna"])
    v4_sna = within(root, cfg["out"])

    v3_proj = json.loads((v3_graph / "snapshot_manifest.json").read_text("utf-8"))["project_id"]
    v4_proj = json.loads((v4_graph / "snapshot_manifest.json").read_text("utf-8"))["project_id"]
    v3_manifest, v3_nodes, v3_rels = read_snapshot(v3_graph, v3_proj)
    v4_manifest, v4_nodes, v4_rels = read_snapshot(v4_graph, v4_proj)

    v3_sig = _non_topic_signature(v3_nodes, v3_rels)
    v4_sig = _non_topic_signature(v4_nodes, v4_rels)
    if v3_sig != v4_sig:
        raise ValueError("Non-topic coauthor/institution/citation graph differs between v3 and v4; full SNA rerun required.")

    v4_content_hash = content_hash(v4_nodes, v4_rels)
    v4_sna.mkdir(parents=True, exist_ok=True)
    for name in SNA_CSVS:
        shutil.copy2(v3_sna / name, v4_sna / name)

    summary = json.loads((v3_sna / "summary.json").read_text("utf-8"))
    summary["config"] = {k: v for k, v in cfg.items() if k not in ("source_sna", "source_snapshot")}
    summary["snapshot"] = {
        "path": cfg["snapshot"],
        "project_id": v4_proj,
        "snapshot_id": v4_manifest["snapshot_id"],
        "content_hash": v4_content_hash,
    }
    summary["reuse_verification"] = {
        "reused_from_snapshot_id": v3_manifest["snapshot_id"],
        "reused_from_content_hash": content_hash(v3_nodes, v3_rels),
        "verified_identical_non_topic_nodes": len(v4_sig[0]),
        "verified_identical_non_topic_edges": len(v4_sig[1]),
        "note": "Co-author, institution, country, and citation inputs and weights are 100% identical to v3 H8; SNA outputs reused and rebound to v4 H8.",
    }
    (v4_sna / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    v3_man = json.loads((v3_sna / "manifest.json").read_text("utf-8"))
    files = []
    for name in sorted((*SNA_CSVS, "summary.json")):
        fpath = v4_sna / name
        entry = {"path": name, "bytes": fpath.stat().st_size, "sha256": _sha256(fpath)}
        if name.endswith(".csv"):
            with fpath.open("r", encoding="utf-8-sig", newline="") as stream:
                entry["record_count"] = sum(1 for _ in csv.DictReader(stream))
        files.append(entry)

    runtime_src = json.loads((v3_sna / "runtime_h8.json").read_text("utf-8"))
    v3_runtime_sha = _sha256(v3_sna / "runtime_h8.json")
    v3_man_sha = _sha256(v3_sna / "manifest.json")
    code_paths = sorted({*(entry["path"] for entry in v3_man["code"]), "src/analysis/reuse_sna.py"})
    code_entries = [{"path": p, "sha256": _lf_sha256(within(root, p))} for p in code_paths]
    sna_code_map = {e["path"]: e["sha256"] for e in code_entries if e["path"].startswith(("src/analysis/", "src/graph/"))}
    v4_label_counts = v4_manifest.get("counts_by_label", {})
    runtime_v4 = {
        "environment": {
            **runtime_src["environment"],
            "project_id": v4_proj,
            "snapshot_id": v4_manifest["snapshot_id"],
            "content_hash": v4_content_hash,
        },
        "input_sizes": {
            **runtime_src.get("input_sizes", {}),
            "h8_edges": v4_manifest.get("edge_count"),
            "h8_nodes": v4_manifest.get("node_count"),
            "h8_nodes_by_label": v4_label_counts,
        },
        "reused_from": {
            "path": cfg["source_sna"] + "/runtime_h8.json",
            "sha256": v3_runtime_sha,
            "snapshot_id": v3_manifest["snapshot_id"],
            "note": "SNA metrics were computed identically on v3 H8 and verified unchanged on v4 H8.",
        },
        "sna": {
            **runtime_src["sna"],
            "code": sna_code_map,
            "config": {"path": cfg_rel, "sha256": _lf_sha256(cfg_path)},
            "files": {e["path"]: e["sha256"] for e in files},
        },
    }
    (v4_sna / "runtime_h8.json").write_text(json.dumps(runtime_v4, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    head_commit = _git_head(root)
    manifest = {
        **v3_man,
        "code": code_entries,
        "code_commit": head_commit or v3_man["code_commit"],
        "config": {"path": cfg_rel, "sha256": _lf_sha256(cfg_path)},
        "snapshot_id": v4_manifest["snapshot_id"],
        "content_sha256": v4_content_hash,
        "project_id": v4_proj,
        "files": files,
        "runtime": {
            **v3_man["runtime"],
            "path": cfg["out"] + "/runtime_h8.json",
            "sha256": _sha256(v4_sna / "runtime_h8.json"),
        },
        "reused_from": {
            "manifest": cfg["source_sna"] + "/manifest.json",
            "manifest_sha256": v3_man_sha,
            "code_commit": v3_man["code_commit"],
            "snapshot_id": v3_manifest["snapshot_id"],
            "runtime_path": cfg["source_sna"] + "/runtime_h8.json",
            "runtime_sha256": v3_runtime_sha,
            "verified_identical_non_topic_nodes": len(v4_sig[0]),
            "verified_identical_non_topic_edges": len(v4_sig[1]),
        },
    }
    (v4_sna / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "passed": True,
        "snapshot_id": v4_manifest["snapshot_id"],
        "content_sha256": v4_content_hash,
        "verified_identical_non_topic_nodes": len(v4_sig[0]),
        "verified_identical_non_topic_edges": len(v4_sig[1]),
        "manifest_sha256": _sha256(v4_sna / "manifest.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/trend_sna_v4.json")
    args = parser.parse_args()
    print(json.dumps(reuse_sna(REPO_ROOT, args.config), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
