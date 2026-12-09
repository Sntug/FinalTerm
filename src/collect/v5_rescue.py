"""Rescue unmatched OpenAlex works into isolated v5 A2 snapshots (Pass A: V2 rules, Pass B: arXiv-DOI, Pass C: fresh title search)."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from src.clean.pipeline import load_input
from src.clean.text import canonical_json, sha256
from src.collect.cache import OpenAlexCache, SourceFailure, openalex_source
from src.collect.common import REPO_ROOT, json_bytes, now_utc, record_bytes, within
from src.collect.contract import contract, validate_records
from src.collect.openalex import RULE_VERSION_V2, arxiv_identifier, assessment, enrich
from src.collect.pilot import snapshot_payload

CODE_VERSION = "v5-work-rescue-1.0.0"

EDITIONS = (
    ("CVPR2024", "config/a_cvpr2024_a3.json"),
    ("CVPR2025", "config/a_cvpr2025_h5.json"),
    ("CVPR2026", "config/a_cvpr2026_h5.json"),
    ("ICCV2023", "config/b_iccv2023_trend_h5.json"),
    ("ICCV2025", "config/b_iccv2025_h5.json"),
)


def _fetch_work_detail(cache: OpenAlexCache, wid: str, paper: dict, checks: list[dict], truncated: bool, sources: list[dict]):
    if not re.fullmatch(r"https://openalex\.org/W\d+", wid or ""):
        raise ValueError(f"Malformed Work ID: {wid}")
    work, detail_meta = cache.get("https://api.openalex.org/works/" + wid.rsplit("/", 1)[-1])
    detail_src = openalex_source(detail_meta, paper["paper_id"], "work_detail")
    all_sources = [*sources, detail_src]
    if work.get("id") == wid and assessment(paper, work, version=RULE_VERSION_V2)["accepted"]:
        audit = {
            "paper_id": paper["paper_id"],
            "status": "matched",
            "rule_version": RULE_VERSION_V2,
            "candidate_checks": checks,
            "search_truncated": truncated,
            "source_record_ids": [s["source_record_id"] for s in all_sources],
            "work_id": work["id"],
        }
        return work, all_sources, audit
    return None, all_sources, None


def _evaluate_candidates(cache: OpenAlexCache, paper: dict, raw_json: dict, search_sources: list[dict]):
    candidates = raw_json.get("results") or []
    checks = [assessment(paper, w, version=RULE_VERSION_V2) for w in candidates]
    accepted = [c for c in checks if c["accepted"]]
    truncated = raw_json.get("meta", {}).get("count", len(candidates)) > len(candidates)
    strong_ok = len(accepted) == 1 and (accepted[0]["doi_equal"] or accepted[0]["version_link"])
    if len(accepted) == 1 and (not truncated or strong_ok):
        work, all_sources, audit = _fetch_work_detail(cache, accepted[0]["work_id"], paper, checks, truncated, search_sources)
        if work is not None:
            return work, all_sources, audit
    return None, search_sources, None


def rescue_paper(cache: OpenAlexCache, paper: dict, old_search_sources: list[dict], bodies: dict[str, bytes], *, fetch: bool = False):
    """Attempt Pass A (cached V2), Pass B (arXiv-DOI), and Pass C (fresh OpenAlex title search)."""
    def _is_not_found(exc: SourceFailure) -> bool:
        return "HTTP 404" in str(exc) or "offline cache miss" in str(exc)

    # Pass A: re-evaluate cached search responses under RULE_VERSION_V2
    if old_search_sources:
        last_src = old_search_sources[-1]
        raw_json = json.loads(bodies[last_src["source_record_id"]])
        try:
            work, all_sources, audit = _evaluate_candidates(cache, paper, raw_json, [])
            if work is not None:
                return "pass_a_cached_v2", work, all_sources, audit
        except SourceFailure as exc:
            if not _is_not_found(exc):
                raise

    # Pass B: exact arXiv-DOI lookup on OpenAlex (uses offline cache when fetch=False)
    arxiv_parts = arxiv_identifier(paper.get("arxiv_url") or "")
    if arxiv_parts:
        base_id = arxiv_parts[0]
        url = "https://api.openalex.org/works?" + urlencode({"filter": f"doi:10.48550/arxiv.{base_id}", "per_page": 10})
        try:
            raw_json, meta = cache.get(url)
            src = openalex_source(meta, paper["paper_id"], "work_search")
            work, all_sources, audit = _evaluate_candidates(cache, paper, raw_json, [src])
            if work is not None:
                return "pass_b_arxiv_doi", work, all_sources, audit
        except SourceFailure as exc:
            if not _is_not_found(exc):
                raise

    # Pass C: fresh OpenAlex title search (rescues newly indexed CVPR 2026 works)
    params = {"per_page": 10, "search.title": '"' + paper["title"].replace('"', " ") + '"'}
    try:
        raw_json, meta = cache.get("https://api.openalex.org/works?" + urlencode(params))
        sources = [openalex_source(meta, paper["paper_id"], "work_search")]
        if not raw_json.get("results"):
            raw_json, meta = cache.get("https://api.openalex.org/works?" + urlencode({"per_page": 10, "search": paper["title"]}))
            sources.append(openalex_source(meta, paper["paper_id"], "work_search"))
        work, all_sources, audit = _evaluate_candidates(cache, paper, raw_json, sources)
        if work is not None:
            return "pass_c_fresh_search", work, all_sources, audit
    except SourceFailure as exc:
        if not _is_not_found(exc):
            raise

    return None, None, [], None


def run(root: Path = REPO_ROOT, *, fetch: bool = False):
    root = Path(root).resolve()
    cache_cfg = {
        "raw_dir": "data/raw/v5_supplemental",
        "openalex_delay_seconds": 0.15,
        "retries": 3,
        "timeout_seconds": 25,
        "max_retry_wait_seconds": 15,
    }
    cache = OpenAlexCache(root, cache_cfg, offline=not fetch)
    spec = contract()
    summary = {"code_version": CODE_VERSION, "fetch_enabled": fetch, "editions": {}, "totals": Counter()}

    for edition_name, a3_cfg_rel in EDITIONS:
        a3_cfg = json.loads((root / a3_cfg_rel).read_text(encoding="utf-8"))
        manifest, records, bodies, _ = load_input(root, a3_cfg["input_manifest"])
        registry_by_id = {r["paper_id"]: r for r in records["paper_registry.csv"]}
        search_by_paper = {}
        for s in records["source_records.jsonl"]:
            if s["source"] == "OpenAlex" and s["source_kind"] == "work_search" and s["paper_id"]:
                search_by_paper.setdefault(s["paper_id"], []).append(s)

        v4_matched = sum(1 for p in records["papers.jsonl"] if p["openalex_status"] == "matched")
        rescued_counts = Counter()
        rescued_pids = set()

        for paper in records["papers.jsonl"]:
            if paper["openalex_status"] == "matched":
                continue
            pid = paper["paper_id"]
            via, work, new_sources, audit = rescue_paper(cache, paper, search_by_paper.get(pid, []), bodies, fetch=fetch)
            if work is None:
                continue
            rescued_counts[via] += 1
            rescued_pids.add(pid)
            existing_sids = {s["source_record_id"] for s in records["source_records.jsonl"]}
            for s in new_sources:
                if s["source_record_id"] not in existing_sids:
                    records["source_records.jsonl"].append(s)
                    existing_sids.add(s["source_record_id"])
            enrich(records, paper, work, new_sources, audit)
            registry_by_id[pid]["doi"] = paper["doi"]

        # Remove stale openalex_id review rows for rescued papers & dedupe field_provenance
        records["needs_review.csv"] = [
            r for r in records["needs_review.csv"]
            if not (r["paper_id"] in rescued_pids and r["field_name"] == "openalex_id")
        ]
        prov_map = {}
        for row in records["field_provenance.csv"]:
            prov_map[(row["paper_id"], row["field_name"])] = row
        records["field_provenance.csv"] = list(prov_map.values())

        out_rel = f"data/processed/mxh_cv_trend_v5/a2/{edition_name}"
        out_dir = within(root, out_rel)
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for name in sorted(records):
            rows = records[name]
            validate_records(name, rows)
            body = record_bytes(name, spec["files"][name]["fields"], rows)
            (out_dir / name).write_bytes(body)
            files.append(dict(path=f"{out_rel}/{name}", sha256=sha256(body), record_count=len(rows), role=spec["files"][name]["stage"]))

        fetched_times = [s["fetched_at"] for s in records["source_records.jsonl"] if s.get("fetched_at")]
        created_at = max([manifest["created_at"], *fetched_times]) if rescued_pids else manifest["created_at"]
        out_manifest = dict(
            project_id=manifest["project_id"],
            schema_version=spec["schema_version"],
            code_version=CODE_VERSION,
            normalization_version=manifest["normalization_version"],
            parser_versions=sorted(set(manifest["parser_versions"])),
            rule_versions={**manifest["rule_versions"], "openalex-work-match-v5": RULE_VERSION_V2},
            dictionary_versions={},
            applied_decision_ids=[],
            graph_ready=False,
            node_count=None,
            edge_count=None,
            files=files,
            created_at=created_at,
            source_snapshot_id=manifest["snapshot_id"],
        )
        out_manifest["snapshot_id"] = "snapshot:v2:" + sha256(canonical_json(snapshot_payload(out_manifest)).encode())
        (out_dir / "snapshot_manifest.json").write_bytes(json_bytes(out_manifest))

        v5_matched = sum(1 for p in records["papers.jsonl"] if p["openalex_status"] == "matched")
        ed_summary = {
            "v4_matched": v4_matched,
            "v5_matched": v5_matched,
            "rescued_total": len(rescued_pids),
            "rescued_by_pass": dict(rescued_counts),
            "remaining_unmatched": 350 - v5_matched,
            "snapshot_id": out_manifest["snapshot_id"],
        }
        summary["editions"][edition_name] = ed_summary
        summary["totals"]["v4_matched"] += v4_matched
        summary["totals"]["v5_matched"] += v5_matched
        summary["totals"]["rescued_total"] += len(rescued_pids)
        for k, v in rescued_counts.items():
            summary["totals"][k] += v
        print(f"{edition_name}: v4={v4_matched}/350 -> v5={v5_matched}/350 (+{len(rescued_pids)}: {dict(rescued_counts)})", flush=True)

    summary["totals"] = dict(summary["totals"])
    summary["network_requests"] = cache.network_requests
    out_summary = root / "outputs/trend/v5/quality/work_rescue_summary.json"
    out_summary.parent.mkdir(parents=True, exist_ok=True)
    out_summary.write_bytes(json_bytes(summary))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing work details, arXiv-DOI, and fresh searches from OpenAlex")
    args = parser.parse_args()
    result = run(REPO_ROOT, fetch=args.fetch)
    print(json.dumps(result["totals"], indent=2))


if __name__ == "__main__":
    main()
