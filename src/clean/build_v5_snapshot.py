"""Build isolated v5 H5 and H8 graph snapshots (never modifying v4 or Neo4j)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path

from src.clean.normalize import openalex, ror
from src.clean.pipeline import summarize as summarize_a3
from src.clean.resolution import resolve
from src.clean.ror_lookup import RESOLVED_MAP_PATH, build_ror_map
from src.clean.text import canonical_json, sha256
from src.clean.verify import validate_integrity
from src.collect.common import REPO_ROOT, json_bytes, now_utc, record_bytes, within
from src.collect.contract import contract, load_records, validate_records
from src.collect.pilot import snapshot_payload
from src.graph.export_graph import build as build_base_graph
from src.graph.load_neo4j import content_hash, credentials, read_snapshot
from src.graph.snapshot import database_checks
from src.nlp.validation import combine as combine_tables

CODE_VERSION = "v5-snapshot-1.0.0"
COUNT_KEYS = ("node_count", "edge_count", "counts_by_label", "counts_by_type", "total_weight", "weight_by_type")

EDITIONS = (
    ("CVPR2024", "config/a_cvpr2024_a3.json", "data/processed/cvpr2024/a5_350"),
    ("CVPR2025", "config/a_cvpr2025_h5.json", "data/processed/cvpr2025/h5"),
    ("CVPR2026", "config/a_cvpr2026_h5.json", "data/processed/cvpr2026/h5"),
    ("ICCV2023", "config/b_iccv2023_trend_h5.json", "data/processed/iccv2023/trend/h5"),
    ("ICCV2025", "config/b_iccv2025_h5.json", "data/processed/iccv2025/h5"),
)


def load_a2_dir(root: Path, a2_dir: Path):
    manifest = json.loads((a2_dir / "snapshot_manifest.json").read_text(encoding="utf-8"))
    records = {Path(f["path"]).name: load_records(within(root, f["path"])) for f in manifest["files"]}
    bodies = {}
    for s in records["source_records.jsonl"]:
        raw = gzip.decompress(within(root, s["raw_path"]).read_bytes())
        if sha256(raw) != s["content_sha256"]:
            raise ValueError(f"Raw hash mismatch for {s['source_record_id']}")
        bodies[s["source_record_id"]] = raw
    return manifest, records, bodies


def _discover_ror_to_openalex(all_bodies: list[dict[str, bytes]]) -> dict[str, str]:
    mapping = {}
    for bodies in all_bodies:
        for raw in bodies.values():
            try:
                obj = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(obj, dict) or "authorships" not in obj:
                continue
            for auth in obj.get("authorships") or []:
                for inst in auth.get("institutions") or []:
                    rid = ror(inst.get("ror"))
                    iid = openalex(inst.get("id"), "I")
                    if rid and iid:
                        mapping[rid] = iid
    return mapping


def _h5_edition_metrics(root: Path, h5_dir: Path) -> dict:
    manifest = json.loads((h5_dir / "snapshot_manifest.json").read_text(encoding="utf-8"))
    by_name = {Path(f["path"]).name: within(root, f["path"]) for f in manifest["files"]}
    papers = [json.loads(l) for l in by_name["papers.jsonl"].read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    with by_name["authorships.csv"].open(encoding="utf-8-sig") as f:
        auths = list(csv.DictReader(f))
    groups = defaultdict(list)
    for row in auths:
        groups[row["authorship_id"]].append(row)
    with by_name["needs_review.csv"].open(encoding="utf-8-sig") as f:
        reviews = list(csv.DictReader(f))
    return {
        "papers_matched_openalex": sum(1 for p in papers if p["openalex_status"] == "matched"),
        "papers_with_resolved_author": len({r["paper_id"] for r in auths if r["identity_status"] == "resolved"}),
        "papers_with_verified_aff": len({r["paper_id"] for r in auths if r["affiliation_status"] == "verified"}),
        "distinct_authorships": len(groups),
        "resolved_authorships": sum(1 for g in groups.values() if g[0]["identity_status"] == "resolved"),
        "verified_aff_authorships": sum(1 for g in groups.values() if any(r["affiliation_status"] == "verified" for r in g)),
        "profile_name_differs_reviews": sum(
            1 for r in reviews if r["field_name"] == "identity_conflict" and "profile name differs" in r["reason"]
        ),
        "affiliation_unresolved_reviews": sum(1 for r in reviews if r["field_name"] == "affiliation_unresolved"),
    }


def _graph_summary(graph_dir: Path) -> dict:
    with (graph_dir / "nodes.csv").open(encoding="utf-8-sig") as f:
        nodes = list(csv.DictReader(f))
    with (graph_dir / "edges.csv").open(encoding="utf-8-sig") as f:
        edges = list(csv.DictReader(f))
    orcid_groups = defaultdict(list)
    for n in nodes:
        if n["label"] == "Author":
            oid = json.loads(n["properties_json"]).get("orcid")
            if oid:
                orcid_groups[oid].append(n["id"])
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "counts_by_label": dict(sorted(Counter(n["label"] for n in nodes).items())),
        "counts_by_type": dict(sorted(Counter(e["type"] for e in edges).items())),
        "orcid_split_authors": sum(1 for v in orcid_groups.values() if len(v) > 1),
    }


def run(root: Path = REPO_ROOT, *, lock_neo4j: bool = False):
    root = Path(root).resolve()
    spec = contract()
    a2_base = within(root, "data/processed/mxh_cv_trend_v5/a2")

    loaded = {}
    for ed_name, a3_cfg_rel, _ in EDITIONS:
        a3_cfg = json.loads((root / a3_cfg_rel).read_text(encoding="utf-8"))
        ed_a2 = a2_base / ed_name
        if not (ed_a2 / "snapshot_manifest.json").is_file():
            raise FileNotFoundError(f"Missing v5 A2 snapshot for {ed_name}; run src.collect.v5_rescue first")
        manifest, records, bodies = load_a2_dir(root, ed_a2)
        loaded[ed_name] = (a3_cfg["target_count"], manifest, records, bodies)

    # Load or refresh ROR map offline from cached responses + live OpenAlex institution ROR index
    ror_map_file = root / RESOLVED_MAP_PATH
    if ror_map_file.is_file():
        ror_map = json.loads(ror_map_file.read_text(encoding="utf-8"))
    else:
        ror_map = build_ror_map(root, fetch=False, a2_base=a2_base)["resolved_map"]

    oa_by_ror = _discover_ror_to_openalex([b for _, _, _, b in loaded.values()])
    for entry in ror_map.values():
        if not entry.get("openalex_id") and entry.get("ror") in oa_by_ror:
            entry["openalex_id"] = oa_by_ror[entry["ror"]]

    nlp_manifest_rel = "data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json"
    nlp_dir = within(root, "data/processed/mxh_cv_trend_v5/nlp")
    nlp_manifest = json.loads((nlp_dir / "snapshot_manifest.json").read_text(encoding="utf-8"))
    created = max([*(m["created_at"] for _, m, _, _ in loaded.values()), nlp_manifest["created_at"]])
    h5_inputs = []
    h5_tables_list = []
    for ed_name, _, _ in EDITIONS:
        target, manifest, records, bodies = loaded[ed_name]
        res = resolve(records, bodies, manifest["snapshot_id"], created, v2=True, ror_map=ror_map)
        validate_integrity(res, allow_unlinked_affiliations=True)
        h5_tables_list.append({name: rows for name, rows in res.items() if name not in ("nodes.csv", "edges.csv")})

        h5_rel = f"data/processed/mxh_cv_trend_v5/h5/{ed_name}"
        h5_dir = within(root, h5_rel)
        snap_dir = h5_dir / "paper_snapshots" / "current"
        h5_dir.mkdir(parents=True, exist_ok=True)
        snap_dir.mkdir(parents=True, exist_ok=True)

        entries = []
        for name in sorted(res):
            rows = res[name]
            validate_records(name, rows)
            body = record_bytes(name, spec["files"][name]["fields"], rows)
            (h5_dir / name).write_bytes(body)
            if name in ("papers.jsonl", "paper_registry.csv"):
                (snap_dir / name).write_bytes(body)
            entries.append(dict(path=f"{h5_rel}/{name}", sha256=sha256(body), record_count=len(rows), role=spec["files"][name]["stage"]))

        h5_manifest = dict(
            project_id=spec["project_id"],
            schema_version=spec["schema_version"],
            code_version=CODE_VERSION,
            normalization_version=manifest["normalization_version"],
            parser_versions=sorted(set(manifest["parser_versions"] + ["a3-metadata-2.0.0"])),
            rule_versions={**manifest["rule_versions"], "a3-exact-source-link": "2.0.0"},
            dictionary_versions={},
            applied_decision_ids=[r["decision_id"] for r in res["merge_log.jsonl"]],
            graph_ready=False,
            node_count=None,
            edge_count=None,
            files=entries,
            created_at=created,
            source_snapshot_id=manifest["snapshot_id"],
        )
        h5_manifest["snapshot_id"] = "snapshot:v2:" + sha256(canonical_json(snapshot_payload(h5_manifest)).encode())
        (h5_dir / "snapshot_manifest.json").write_bytes(json_bytes(h5_manifest))
        (snap_dir / "snapshot_manifest.json").write_bytes(json_bytes(h5_manifest))
        summary = {**summarize_a3(records, res, target), "snapshot_id": h5_manifest["snapshot_id"], "source_snapshot_id": manifest["snapshot_id"]}
        (h5_dir / "cleaning_summary.json").write_bytes(json_bytes(summary))
        h5_inputs.append({"name": ed_name, "snapshots_dir": f"{h5_rel}/paper_snapshots", "a3_dir": h5_rel})

    # Assemble base graph with cross-edition reconciliation
    graph_cfg = {"project_id": "mxh_cv_trend", "reconcile_cross_edition": True, "inputs": h5_inputs}
    nodes, edges, manifests, inputs, report = build_base_graph(graph_cfg, root)

    # Merge v5 H7 NLP topic nodes & edges (no Neo4j calls unless lock_neo4j=True)
    nlp_nodes = load_records(nlp_dir / "nodes.csv")
    nlp_edges = load_records(nlp_dir / "edges.csv")
    nlp_evidence = load_records(nlp_dir / "evidence.jsonl")
    nlp_reviews = load_records(nlp_dir / "needs_review.csv")

    by_id = {n["id"]: n for n in nodes}
    clash = sorted(set(by_id) & {n["id"] for n in nlp_nodes})
    if clash:
        raise ValueError(f"H7 node ID clashes with v5 base graph: {clash[0]}")
    for edge in nlp_edges:
        if by_id.get(edge["src"], {}).get("label") != "Paper":
            raise ValueError(f"H7 edge source is not an accepted Paper: {edge['src']}")

    all_nodes = sorted(nodes + nlp_nodes, key=lambda n: (n["label"], n["id"]))
    all_edges = sorted(edges + nlp_edges, key=lambda e: (e["type"], e["src"], e["dst"]))

    id_map = report.get("merged_orcid_authors", {})
    quarantined = set(report.get("quarantined_authors", []))
    for tbls in h5_tables_list:
        for row in tbls.get("authorships.csv", []):
            if row.get("author_id") in quarantined:
                row["author_id"] = None
                row["identity_status"] = "needs_review"
            elif row.get("author_id") in id_map:
                row["author_id"] = id_map[row["author_id"]]
        cleaned_aliases = []
        for row in tbls.get("alias_map.csv", []):
            cid = row["canonical_id"]
            if cid in quarantined:
                continue
            row["canonical_id"] = id_map.get(cid, cid)
            cleaned_aliases.append(row)
        tbls["alias_map.csv"] = cleaned_aliases

    alias_by_id = {}
    for tbls in h5_tables_list:
        for row in tbls["alias_map.csv"]:
            alias_by_id.setdefault(row["alias_id"], set()).add(row["canonical_id"])
    conflicting_aliases = {aid for aid, cids in alias_by_id.items() if len(cids) > 1}
    if conflicting_aliases:
        for tbls in h5_tables_list:
            tbls["alias_map.csv"] = [r for r in tbls["alias_map.csv"] if r["alias_id"] not in conflicting_aliases]

    tables = combine_tables([*h5_tables_list, {"evidence.jsonl": nlp_evidence, "needs_review.csv": nlp_reviews}])
    tables["nodes.csv"] = all_nodes
    tables["edges.csv"] = all_edges

    graph_rel = "data/processed/mxh_cv_trend_v5/graph"
    graph_dir = within(root, graph_rel)
    graph_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for name in sorted(tables):
        rows = tables[name]
        validate_records(name, rows)
        body = record_bytes(name, spec["files"][name]["fields"], rows)
        (graph_dir / name).write_bytes(body)
        files.append(dict(path=f"{graph_rel}/{name}", sha256=sha256(body), record_count=len(rows), role=spec["files"][name]["stage"]))

    weights = Counter()
    for e in all_edges:
        weights[e["type"]] += e["weight"]

    g_manifest = dict(
        project_id="mxh_cv_trend",
        schema_version=spec["schema_version"],
        code_version=CODE_VERSION,
        normalization_version="nfc-ws-1",
        parser_versions=sorted({p for m in [*manifests, nlp_manifest] for p in m["parser_versions"]}),
        rule_versions={
            **{k: v for m in [*manifests, nlp_manifest] for k, v in m["rule_versions"].items()},
            "b3-graph-export": "2.0.0",
            "b4-collab-edges": "2.0.0",
        },
        dictionary_versions=nlp_manifest["dictionary_versions"],
        applied_decision_ids=sorted({d for m in manifests for d in m["applied_decision_ids"]}),
        graph_ready=True,
        node_count=len(all_nodes),
        edge_count=len(all_edges),
        files=files,
    )
    g_manifest["snapshot_id"] = "snapshot:v2:" + sha256(canonical_json(snapshot_payload(g_manifest)).encode())
    g_manifest["created_at"] = created
    g_manifest["source_snapshot_id"] = "snapshot:v2:" + sha256(canonical_json([inputs, nlp_manifest["snapshot_id"]]).encode())
    g_manifest["h7"] = {k: nlp_manifest[k] for k in ("snapshot_id", "model", "code_version", "dictionary_versions")} | {"fixture": bool(nlp_manifest.get("fixture"))}
    g_manifest["counts_by_label"] = dict(sorted(Counter(n["label"] for n in all_nodes).items()))
    g_manifest["counts_by_type"] = dict(sorted(Counter(e["type"] for e in all_edges).items()))
    g_manifest["total_weight"] = sum(weights.values())
    g_manifest["weight_by_type"] = dict(sorted(weights.items()))
    g_manifest["reconciliation"] = {
        "merged_orcid_authors": len(report.get("merged_orcid_authors", {})),
        "quarantined_authors": report.get("quarantined_authors", []),
        "quarantined_institution_countries": report.get("quarantined_institution_countries", []),
    }
    (graph_dir / "snapshot_manifest.json").write_bytes(json_bytes(g_manifest))

    _, snap_nodes, snap_rels = read_snapshot(graph_dir, "mxh_cv_trend")
    chash = content_hash(snap_nodes, snap_rels)
    expected_counts = {k: g_manifest[k] for k in COUNT_KEYS}
    if lock_neo4j:
        db_hash, db_conds = database_checks(graph_dir, g_manifest, credentials())
        locked = bool(db_conds["double_load"]["passed"] and db_conds["recount"]["passed"])
        receipt = {
            "mode": "lock",
            "locked": locked,
            "status": "ĐÃ KHÓA" if locked else "CHƯA KHÓA",
            "blockers": [] if locked else ["Neo4j verification failed"],
            "missing_editions": [],
            "project_id": "mxh_cv_trend",
            "snapshot_dir": graph_rel,
            "snapshot_id": g_manifest["snapshot_id"],
            "content_sha256": db_hash,
            "h7": {**g_manifest["h7"], "path": nlp_manifest_rel},
            "conditions": {
                "contract": {"passed": True, "tables_checked": len(files)},
                **db_conds,
            },
            "checked_at": now_utc(),
        }
    else:
        receipt = {
            "mode": "offline_preview",
            "locked": False,
            "neo4j_skipped_offline_preview": True,
            "status": "OFFLINE_PREVIEW_V5",
            "blockers": ["Neo4j double-load and recount have not been executed (offline preview)"],
            "missing_editions": [],
            "project_id": "mxh_cv_trend",
            "snapshot_dir": graph_rel,
            "snapshot_id": g_manifest["snapshot_id"],
            "content_sha256": chash,
            "h7": {**g_manifest["h7"], "path": nlp_manifest_rel},
            "conditions": {
                "contract": {"passed": True, "tables_checked": len(files)},
                "double_load": {"passed": None, "status": "not_run", "csv_hash": chash, "load_hashes": []},
                "recount": {"passed": None, "status": "not_run", "manifest": expected_counts, "neo4j": None},
            },
            "checked_at": created,
        }
    check_path = root / "outputs/trend/v5/snapshot_check.json"
    check_path.parent.mkdir(parents=True, exist_ok=True)
    check_path.write_bytes(json_bytes(receipt))
    return {
        "graph": _graph_summary(graph_dir),
        "reconciliation": g_manifest["reconciliation"],
        "content_sha256": chash,
        "snapshot_id": g_manifest["snapshot_id"],
        "locked": receipt["locked"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock-neo4j", action="store_true", help="Run real Neo4j double-load and recount before locking")
    args = parser.parse_args()
    res = run(REPO_ROOT, lock_neo4j=args.lock_neo4j)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
