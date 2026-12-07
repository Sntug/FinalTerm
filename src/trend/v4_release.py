"""Non-invasive runner for v4 H11, H10b, and H12 manifest without modifying locked v3 source files."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import time
from unittest.mock import patch

import numpy as np

from src.clean.text import canonical_json, sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.embed import embed as embed_mod
from src.graph.load_neo4j import content_hash, read_snapshot
from . import leaders, query_check


def _git_head(root: Path) -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()
    except (subprocess.SubprocessError, OSError):
        return None


def _lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def run_h11(root: Path, mode: str, config_path: str = "config/a_trend_queries_v4.json") -> dict:
    with patch.object(query_check, "CONFIG", config_path):
        return query_check.run(root, mode)


def build_h10b_v4(root: Path, config_path: str = "config/a_topic_leaders_v4.json"):
    cfg = json.loads(within(root, config_path).read_text("utf-8"))
    with patch.object(query_check, "CONFIG", cfg["query_config"]):
        cfg, verified, graph, member, groups, cores, sources, h9 = leaders.load(root, config_path)
    query_cfg = json.loads(within(root, cfg["query_config"]).read_text("utf-8"))
    eligible = {ed: info["eligible_ids"] for ed, info in verified["editions"].items()}
    rows, evidence, coverage = leaders.calculate(graph, eligible, member, groups, cores)
    summary = dict(
        version=leaders.VERSION,
        project_id=graph.project_id,
        snapshot_id=graph.snapshot_id,
        content_sha256=verified["content_sha256"],
        authors=len(member),
        groups=len(groups),
        row_count=len(rows),
        rows_by_type=dict(Counter(r["leader_type"] for r in rows)),
        editions={ed: len(ids) for ed, ids in sorted(eligible.items())},
        topic_coverage=coverage,
        network_requests=0,
        model_calls=0,
        limitations=[
            "Fixed sample, accepted H8 topic edges and v4 release NLP; not a claim of correctness or research priority.",
            "Groups are H9 coauthor communities, including singleton S groups, not verified laboratories.",
            "Institution attribution requires paper-specific affiliation. Missing affiliation stays unknown.",
            "Leader shares overlap across authors/groups/institutions and must not be summed to 100%.",
            "Zero topic/leader counts are omitted; no evidence-ranked or statistically significant leader labels.",
        ],
    )
    output = {
        "topic_leaders.csv": record_bytes("topic_leaders.csv", leaders.FIELDS, rows),
        "topic_leader_evidence.jsonl": b"".join((canonical_json(row) + "\n").encode("utf-8") for row in evidence),
        "h10b_summary.json": json_bytes(summary),
    }
    code_paths = (*leaders.CODE, "src/trend/v4_release.py")
    sources.update({p: sha256(within(root, p).read_bytes().replace(b"\r\n", b"\n")) for p in code_paths})
    upstream_lf = json.loads(within(root, query_cfg["metrics_manifest"]).read_text("utf-8"))["lf_normalized_sources"]
    manifest = dict(
        version=leaders.VERSION,
        project_id=graph.project_id,
        snapshot_id=graph.snapshot_id,
        content_sha256=verified["content_sha256"],
        config_path=config_path,
        config_sha256=sources[config_path],
        h9_code_commit=h9["code_commit"],
        h9_manifest_sha256=cfg["h9_manifest_sha256"],
        lf_normalized_sources=sorted(set(code_paths) | set(upstream_lf)),
        sources=dict(sorted(sources.items())),
        files=[
            dict(path=n, sha256=sha256(b), **({"record_count": len(rows)} if n != "h10b_summary.json" else {}))
            for n, b in output.items()
        ],
    )
    output["topic_leaders_manifest.json"] = json_bytes(manifest)
    return cfg, output, summary


def run_h10b(root: Path, mode: str, config_path: str = "config/a_topic_leaders_v4.json") -> dict:
    if mode not in ("export", "verify"):
        raise ValueError("Expected export or verify")
    cfg, output, summary = build_h10b_v4(root, config_path)
    folder = within(root, cfg["output_dir"])
    if mode == "export":
        publish({folder / name: body for name, body in output.items()})
    else:
        for name, body in output.items():
            if not (folder / name).is_file() or (folder / name).read_bytes() != body:
                raise ValueError("H10b v4 replay mismatch: " + name)
    return dict(
        passed=True,
        mode=mode,
        snapshot_id=summary["snapshot_id"],
        rows=summary["row_count"],
        rows_by_type=summary["rows_by_type"],
        manifest_sha256=sha256(output["topic_leaders_manifest.json"]),
    )


def run_h11_neo4j(root: Path, http_url: str, all_cases: bool = False, config_path: str = "config/a_trend_queries_v4.json") -> dict:
    with patch.object(query_check, "CONFIG", config_path):
        return query_check.check_neo4j(root, http_url, all_cases, lambda msg: print(msg, flush=True))
def run_embed_v4(root: Path, config_path: str = "config/b_embed_v4.json") -> dict:
    root = Path(root).resolve()
    cfg_file = within(root, config_path)
    cfg = json.loads(cfg_file.read_text("utf-8"))
    graph_dir = within(root, cfg["input_dir"])
    out_dir = within(root, cfg["output_dir"])
    project_id = json.loads((graph_dir / "snapshot_manifest.json").read_text("utf-8"))["project_id"]
    manifest_h8, nodes, rels = read_snapshot(graph_dir, project_id)
    chash = content_hash(nodes, rels)

    steps = {}
    t_all = time.perf_counter()

    t0 = time.perf_counter()
    ids, labels, adjacency = embed_mod.read_graph(graph_dir, cfg)
    steps["read_graph"] = {"calls": 1, "seconds": round(time.perf_counter() - t0, 3)}

    degree = np.diff(adjacency.indptr)
    all_topics = [i for i, node in enumerate(ids) if labels[node] in cfg["topic_labels"]]
    kept = [i for i in all_topics if degree[i] > 0]
    if len(kept) < 3:
        raise ValueError(f"Need at least 3 connected topics, found {len(kept)}")
    topics = [ids[i] for i in kept]

    t0 = time.perf_counter()
    seeds = range(cfg["seed"], cfg["seed"] + cfg["seed_count"])
    vectors = np.hstack([
        embed_mod.normalize(
            embed_mod.fastrp(adjacency, cfg["dimension"], cfg["iteration_weights"], cfg["normalization_beta"], seed)[kept]
        )
        for seed in seeds
    ])
    steps["fastrp"] = {"calls": len(list(seeds)), "seconds": round(time.perf_counter() - t0, 3)}

    t0 = time.perf_counter()
    similar = embed_mod.nearest(topics, vectors, cfg["top_k"], cfg["min_cosine"])
    steps["nearest"] = {"calls": 1, "seconds": round(time.perf_counter() - t0, 3)}

    t0 = time.perf_counter()
    coordinates = embed_mod.project_2d(vectors, cfg)
    steps["project_2d"] = {"calls": 1, "seconds": round(time.perf_counter() - t0, 3)}

    t0 = time.perf_counter()
    embed_mod.write_csv(out_dir / "similar_topics.csv", ["topic_id", "similar_topic_id", "rank", "cosine"], similar)
    embed_mod.write_csv(
        out_dir / "topic_umap.csv",
        ["topic_id", "x", "y", "n_papers"],
        [(t, f"{x:.6f}", f"{y:.6f}", degree[i]) for t, i, (x, y) in zip(topics, kept, coordinates)],
    )
    steps["write_csv"] = {"calls": 2, "seconds": round(time.perf_counter() - t0, 3)}
    total_s = round(time.perf_counter() - t_all, 3)

    code_paths = ("src/embed/__init__.py", "src/embed/embed.py", "src/trend/v4_release.py")
    code_entries = [{"path": p, "sha256": _lf_sha256(within(root, p))} for p in code_paths]
    cfg_sha = _lf_sha256(cfg_file)
    files = []
    for name in ("similar_topics.csv", "topic_umap.csv"):
        fpath = out_dir / name
        with fpath.open("r", encoding="utf-8-sig", newline="") as stream:
            count = sum(1 for _ in csv.DictReader(stream))
        files.append({
            "bytes": fpath.stat().st_size,
            "path": name,
            "record_count": count,
            "sha256": hashlib.sha256(fpath.read_bytes()).hexdigest(),
        })

    ref = json.loads(within(root, "outputs/trend/embed/manifest.json").read_text("utf-8"))
    runtime_path = (out_dir / "runtime_h12.json")
    runtime_rel = runtime_path.relative_to(root).as_posix()
    measured_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    runtime_doc = {
        "environment": {
            "content_hash": chash,
            "machine": platform.machine(),
            "measured_at": measured_at,
            "project_id": project_id,
            "python": platform.python_version(),
            "snapshot_id": manifest_h8["snapshot_id"],
        },
        "embed": {
            "code": {e["path"]: e["sha256"] for e in code_entries},
            "config": {"path": config_path, "sha256": cfg_sha},
            "files": {e["path"]: e["sha256"] for e in files},
            "other_s": round(max(0.0, total_s - sum(s["seconds"] for s in steps.values())), 3),
            "steps": steps,
            "total_s": total_s,
        },
        "input_sizes": {
            "edges": adjacency.nnz // 2,
            "nodes": len(ids),
            "topics": len(topics),
        },
    }
    runtime_path.write_text(json.dumps(runtime_doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    manifest = {
        "version": ref["version"],
        "project_id": project_id,
        "snapshot_id": manifest_h8["snapshot_id"],
        "content_sha256": chash,
        "code": code_entries,
        "code_commit": _git_head(root) or ref["code_commit"],
        "config": {"path": config_path, "sha256": cfg_sha},
        "files": files,
        "hashing": ref["hashing"],
        "libraries": {
            "numpy": np.__version__,
            "python": platform.python_version(),
        },
        "runtime": {
            "measured_at": measured_at,
            "path": runtime_rel,
            "sha256": hashlib.sha256(runtime_path.read_bytes()).hexdigest(),
            "steps": steps,
            "total_s": total_s,
        },
        "seed": {
            "fastrp": list(seeds),
            "umap": cfg["seed"],
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return dict(
        passed=True,
        snapshot_id=manifest_h8["snapshot_id"],
        content_sha256=chash,
        topics=len(topics),
        topics_without_edges=sorted(ids[i] for i in all_topics if degree[i] == 0),
        topics_without_neighbours=sorted(set(topics) - {r[0] for r in similar}),
        runtime_path=runtime_rel,
        files=files,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p11 = sub.add_parser("h11")
    p11.add_argument("mode", choices=("export", "verify"))
    p11.add_argument("--config", default="config/a_trend_queries_v4.json")

    p11n = sub.add_parser("h11-neo4j")
    p11n.add_argument("--config", default="config/a_trend_queries_v4.json")
    p11n.add_argument("--http-url", required=True)
    p11n.add_argument("--all", action="store_true")

    p10 = sub.add_parser("h10b")
    p10.add_argument("mode", choices=("export", "verify"))
    p10.add_argument("--config", default="config/a_topic_leaders_v4.json")

    pem = sub.add_parser("embed")
    pem.add_argument("--config", default="config/b_embed_v4.json")

    args = parser.parse_args()
    if args.cmd == "h11":
        res = run_h11(REPO_ROOT, args.mode, args.config)
    elif args.cmd == "h11-neo4j":
        res = run_h11_neo4j(REPO_ROOT, args.http_url, args.all, args.config)
    elif args.cmd == "h10b":
        res = run_h10b(REPO_ROOT, args.mode, args.config)
    else:
        res = run_embed_v4(REPO_ROOT, args.config)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
