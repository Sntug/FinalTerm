"""Resolve unresolved raw affiliation strings via ROR Affiliation Matching API and curated aliases."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from src.clean.normalize import clean_text, openalex, ror
from src.clean.text import sha256
from src.collect.common import REPO_ROOT, json_bytes, now_utc, within

ALIAS_CONFIG = "config/institution_aliases_v5.json"
CACHE_DIR = "data/raw/v5_supplemental/ror"
RESOLVED_MAP_PATH = "data/raw/v5_supplemental/ror/resolved_map.json"
SUMMARY_PATH = "outputs/trend/v5/quality/ror_rescue_summary.json"

V4_H5_DIRS = (
    "data/processed/cvpr2024/a5_350",
    "data/processed/cvpr2025/h5",
    "data/processed/cvpr2026/h5",
    "data/processed/iccv2023/trend/h5",
    "data/processed/iccv2025/h5",
)


def extract_ror_org_fields(org: dict) -> dict | None:
    """Parse either ROR API v2 or v1 organization schema into canonical fields."""
    rid = ror(org.get("id"))
    if not rid:
        return None

    name = None
    names = org.get("names")
    if isinstance(names, list):
        for entry in names:
            if "ror_display" in (entry.get("types") or []):
                name = clean_text(entry.get("value"))
                break
        if not name:
            for entry in names:
                if "label" in (entry.get("types") or []):
                    name = clean_text(entry.get("value"))
                    break
        if not name and names:
            name = clean_text(names[0].get("value"))
    if not name:
        name = clean_text(org.get("name"))
    if not name:
        return None

    country_code = None
    locations = org.get("locations")
    if isinstance(locations, list) and locations:
        country_code = (locations[0].get("geonames_details") or {}).get("country_code")
    if not country_code:
        country_code = (org.get("country") or {}).get("country_code")

    return {"ror": rid, "name": name, "country_code": country_code}


def parse_ror_affiliation_response(payload: dict, raw_string: str, blocklist: set[str]) -> dict | None:
    """Accept a ROR affiliation match only if raw_string is non-generic and ROR sets chosen=True."""
    norm = (clean_text(raw_string) or "").casefold()
    if not norm or len(norm) < 3 or norm in blocklist:
        return None
    for item in payload.get("items") or []:
        if item.get("chosen") is not True:
            continue
        parsed = extract_ror_org_fields(item.get("organization") or {})
        if parsed:
            return {**parsed, "score": item.get("score"), "matching_type": item.get("matching_type")}
    return None


def existing_ror_to_openalex(root: Path) -> dict[str, str]:
    mapping = {}
    for rel in V4_H5_DIRS:
        nodes_path = root / rel / "nodes.csv"
        if not nodes_path.is_file():
            continue
        with nodes_path.open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if row["label"] != "Institution":
                    continue
                props = json.loads(row["properties_json"])
                rid = ror(props.get("ror"))
                oid = openalex(props.get("openalex_id"), "I")
                if rid and oid:
                    mapping[rid] = oid
    return mapping


def collect_unresolved_affiliations(root: Path, a2_base: Path | None = None) -> Counter:
    """Collect unique unresolved raw affiliation strings across all 5 editions."""
    counts = Counter()
    if a2_base is not None and a2_base.is_dir():
        from src.clean.resolution import resolve
        from src.collect.contract import load_records

        for ed_dir in sorted(p for p in a2_base.iterdir() if p.is_dir()):
            manifest = json.loads((ed_dir / "snapshot_manifest.json").read_text(encoding="utf-8"))
            records = {Path(f["path"]).name: load_records(within(root, f["path"])) for f in manifest["files"]}
            bodies = {
                s["source_record_id"]: gzip.decompress(within(root, s["raw_path"]).read_bytes())
                for s in records["source_records.jsonl"]
            }
            res = resolve(records, bodies, manifest["snapshot_id"], "2026-12-09T00:00:00Z", v2=True)
            for row in res["authorships.csv"]:
                if row["affiliation_status"] == "needs_review" and row["affiliation_raw"]:
                    for item in json.loads(row["affiliation_raw"]):
                        cleaned = clean_text(item)
                        if cleaned:
                            counts[cleaned] += 1
        return counts

    for rel in V4_H5_DIRS:
        with (root / rel / "authorships.csv").open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if row["affiliation_status"] == "needs_review" and row["affiliation_raw"]:
                    for item in json.loads(row["affiliation_raw"]):
                        cleaned = clean_text(item)
                        if cleaned:
                            counts[cleaned] += 1
    return counts


class RORCache:
    def __init__(self, root: Path, cache_rel: str = CACHE_DIR, *, offline: bool = True, delay: float = 0.12):
        self.root = root.resolve()
        self.directory = within(self.root, cache_rel)
        self.offline = offline
        self.delay = delay
        self.last_request = 0.0
        self.network_requests = 0

    def query_affiliation(self, raw_string: str) -> dict:
        url = "https://api.ror.org/organizations?affiliation=" + quote(raw_string, safe="")
        key = sha256(url.encode("utf-8"))
        meta_path = self.directory / f"{key}.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            raw_path = within(self.root, meta["raw_path"])
            body = gzip.decompress(raw_path.read_bytes())
            if sha256(body) != meta["content_sha256"]:
                raise ValueError("Corrupt ROR cache")
            return json.loads(body)
        if self.offline:
            raise FileNotFoundError(f"ROR offline cache miss for: {raw_string}")
        self.directory.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            wait = max(0.0, self.delay - (time.monotonic() - self.last_request))
            if wait:
                time.sleep(wait)
            self.last_request = time.monotonic()
            self.network_requests += 1
            req = Request(url, headers={"User-Agent": "CVTrendRadar/5.0 (academic metadata research)", "Accept": "application/json"})
            try:
                with urlopen(req, timeout=25) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"ROR HTTP {resp.status}")
                    body = resp.read()
                    payload = json.loads(body)
                break
            except (HTTPError, URLError, TimeoutError) as exc:
                if attempt == 3:
                    raise RuntimeError(f"ROR API error for {raw_string!r}: {exc}") from exc
                time.sleep(2 ** attempt)
        digest = sha256(body)
        raw_path = self.directory / f"{digest}.json.gz"
        meta = {
            "url": url,
            "raw_string": raw_string,
            "fetched_at": now_utc(),
            "http_status": 200,
            "content_sha256": digest,
            "raw_path": raw_path.relative_to(self.root).as_posix(),
        }
        if not raw_path.exists():
            raw_path.write_bytes(gzip.compress(body, mtime=0))
        meta_path.write_bytes(json_bytes(meta))
        return payload


def build_ror_map(root: Path = REPO_ROOT, *, fetch: bool = False, a2_base: Path | None = None) -> dict:
    root = Path(root).resolve()
    alias_cfg = json.loads((root / ALIAS_CONFIG).read_text(encoding="utf-8"))
    blocklist = {s.casefold() for s in alias_cfg["blocklist"]}
    curated = {}
    for key, val in alias_cfg["aliases"].items():
        rid = ror(val.get("ror"))
        if not rid:
            raise ValueError(f"Invalid ROR checksum in {ALIAS_CONFIG} for {key!r}")
        oid = openalex(val["openalex_id"], "I") if val.get("openalex_id") else None
        curated[key.casefold()] = {
            "ror": rid,
            "name": val["name"],
            "country_code": val.get("country_code"),
            "openalex_id": oid,
            "source": "curated_alias",
        }

    ror_to_oa = existing_ror_to_openalex(root)
    counts = collect_unresolved_affiliations(root, a2_base=a2_base)
    cache = RORCache(root, offline=not fetch)
    resolved_map = dict(curated)

    api_hits = 0
    curated_hits = 0
    skipped_blocklist = 0
    unmatched = []
    for raw_s, freq in counts.most_common():
        key = raw_s.casefold()
        if key in blocklist or len(key) < 3:
            skipped_blocklist += freq
            continue
        if key in curated:
            curated_hits += freq
            continue
        try:
            payload = cache.query_affiliation(raw_s)
        except FileNotFoundError:
            unmatched.append({"raw": raw_s, "count": freq, "reason": "cache_miss"})
            continue
        match = parse_ror_affiliation_response(payload, raw_s, blocklist)
        if match:
            api_hits += freq
            resolved_map[key] = {
                "ror": match["ror"],
                "name": match["name"],
                "country_code": match.get("country_code"),
                "openalex_id": ror_to_oa.get(match["ror"]),
                "source": "ror_api",
                "score": match.get("score"),
            }
        else:
            unmatched.append({"raw": raw_s, "count": freq, "reason": "not_chosen"})

    out_map = root / RESOLVED_MAP_PATH
    out_map.parent.mkdir(parents=True, exist_ok=True)
    out_map.write_bytes(json_bytes(resolved_map))

    summary = {
        "total_unique_unresolved": len(counts),
        "total_occurrences": sum(counts.values()),
        "resolved_unique_keys": len(resolved_map),
        "matched_occurrences_curated": curated_hits,
        "matched_occurrences_ror_api": api_hits,
        "skipped_blocklist_occurrences": skipped_blocklist,
        "unmatched_unique": len(unmatched),
        "network_requests": cache.network_requests,
        "top_unmatched": unmatched[:25],
    }
    out_summary = root / SUMMARY_PATH
    out_summary.parent.mkdir(parents=True, exist_ok=True)
    out_summary.write_bytes(json_bytes(summary))
    return {"resolved_map": resolved_map, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Call live ROR API for uncached strings")
    parser.add_argument("--a2-base", default="data/processed/mxh_cv_trend_v5/a2", help="Optional v5 A2 directory")
    args = parser.parse_args()
    a2 = (REPO_ROOT / args.a2_base) if (REPO_ROOT / args.a2_base).is_dir() else None
    result = build_ror_map(REPO_ROOT, fetch=args.fetch, a2_base=a2)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
