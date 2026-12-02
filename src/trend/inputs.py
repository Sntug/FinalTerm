"""Validate byte-bound H8/R1/H7 and replay H3 listings without HTTP or inference."""
import gzip
import json
from collections import Counter
from pathlib import Path

from src.clean.text import canonical_json, sha256
from src.collect.common import paper_id_from_url, within
from src.collect.contract import contract, load_records
from src.collect.cvf import parse_listing, rank_urls
from src.collect.pilot import snapshot_payload
from src.graph.load_neo4j import content_hash, read_snapshot

RELATIONS = {"STUDIES_TASK": "Task", "USES_METHOD": "Method", "EVALUATED_ON": "Dataset"}
COUNT_KEYS = ("node_count", "edge_count", "counts_by_label", "counts_by_type", "total_weight", "weight_by_type")


def checked_json(root, path, sources, expected=None, *, lf=False):
    body = within(root, path).read_bytes()
    digest = sha256(body.replace(b"\r\n", b"\n") if lf else body)
    if expected is not None and digest != expected:
        raise ValueError("Input hash mismatch: " + path)
    sources[path] = digest
    return json.loads(body)


def manifest_bundle(root, path, sources, expected):
    manifest = checked_json(root, path, sources, expected)
    if manifest["snapshot_id"] != "snapshot:v2:" + sha256(canonical_json(snapshot_payload(manifest)).encode()):
        raise ValueError("Snapshot fingerprint mismatch: " + path)
    files = {}
    for entry in manifest["files"]:
        name = Path(entry["path"]).name
        file = within(root, entry["path"])
        if name in files or file.parent != within(root, path).parent:
            raise ValueError("Duplicate or foreign manifest table: " + name)
        if sha256(file.read_bytes()) != entry["sha256"]:
            raise ValueError("Table hash mismatch: " + entry["path"])
        sources[entry["path"]] = entry["sha256"]
        files[name] = file
    return manifest, files


def selection_check(root, edition, path, policy, sources):
    lock = checked_json(root, path, sources, lf=True)
    if (edition != f'{lock["conference"]}{lock["conference_year"]}' or lock["seed"] != policy["seed"]
            or lock["target_count"] != policy["target_count"]):
        raise ValueError("Selection policy mismatch: " + edition)
    papers = lock["papers"]
    if (len(papers) != lock["target_count"] or len({p["paper_id"] for p in papers}) != len(papers)
            or [p["selection_rank"] for p in papers] != list(range(1, len(papers) + 1))
            or lock["source_snapshot_id"] != "selection:" + sha256(canonical_json(papers).encode())):
        raise ValueError("Invalid selection lock: " + edition)
    # These historical input registries were committed as LF; a pre-existing
    # Windows checkout can still contain CRLF. Do not rewrite the source file.
    registry = within(root, lock["registry_input"]).read_bytes().replace(b"\r\n", b"\n")
    if sha256(registry) != lock["registry_sha256"]:
        raise ValueError("Selection registry hash mismatch: " + edition)
    sources[lock["registry_input"]] = sha256(registry)
    compressed = within(root, lock["listing_raw_path"]).read_bytes()
    sources[lock["listing_raw_path"]] = sha256(compressed)
    body = gzip.decompress(compressed)
    if sha256(body) != lock["listing_content_sha256"]:
        raise ValueError("Listing hash mismatch: " + edition)
    ranked = rank_urls(parse_listing(body, lock["conference"], lock["conference_year"]), policy["seed"])
    if len(ranked) != lock["candidate_count"] or sha256(canonical_json(ranked).encode()) != lock["candidate_ranking_sha256"]:
        raise ValueError("Candidate ranking hash mismatch: " + edition)
    for paper in papers:
        if paper["paper_id"] != paper_id_from_url(paper["cvf_url"]):
            raise ValueError("Selection ID/URL mismatch: " + edition)
    # Sets establish identical samples even if a historical lock preserved pilot order.
    verified = {p["cvf_url"] for p in papers} == set(ranked[:policy["target_count"]])
    return lock, verified


def validate_receipt(report, manifest, digest, project):
    if (report.get("mode") != "lock" or report.get("locked") is not True or report.get("blockers")
            or report.get("missing_editions") or report.get("project_id") != project
            or report.get("snapshot_id") != manifest["snapshot_id"] or report.get("content_sha256") != digest
            or report.get("h7", {}).get("fixture") is not False
            or report["h7"]["snapshot_id"] != manifest["h7"]["snapshot_id"]):
        raise ValueError("R1 is not a matching real H8 lock")
    conditions = report.get("conditions", {})
    if any(conditions.get(k, {}).get("passed") is not True for k in ("contract", "double_load", "recount")):
        raise ValueError("R1 conditions did not all pass")
    double = conditions["double_load"]
    if double.get("csv_hash") != digest or double.get("load_hashes") != [digest, digest]:
        raise ValueError("R1 double-load hash mismatch")
    expected = {key: manifest[key] for key in COUNT_KEYS}
    if any(conditions["recount"].get(key) != expected for key in ("manifest", "neo4j")):
        raise ValueError("R1 recount mismatch")


def load_inputs(root, cfg):
    sources = {}
    manifest, files = manifest_bundle(root, cfg["snapshot_manifest"], sources, cfg["snapshot_manifest_sha256"])
    if (set(files) != set(contract()["files"]) or manifest["project_id"] != cfg["project_id"]
            or manifest["snapshot_id"] != cfg["snapshot_id"] or manifest.get("h7", {}).get("fixture") is not False):
        raise ValueError("Expected complete real H8")
    _, nodes, rels = read_snapshot(within(root, cfg["snapshot_manifest"]).parent, cfg["project_id"])
    digest = content_hash(nodes, rels)
    if digest != cfg["content_sha256"]:
        raise ValueError("H8 graph content mismatch")
    report = checked_json(root, cfg["lock_report"], sources, cfg["lock_report_sha256"])
    validate_receipt(report, manifest, digest, cfg["project_id"])
    h7, h7files = manifest_bundle(root, cfg["h7_manifest"], sources, cfg["h7_manifest_sha256"])
    if (h7.get("fixture") is not False or h7["snapshot_id"] != manifest["h7"]["snapshot_id"]
            or h7["project_id"] != cfg["project_id"] or h7["dictionary_versions"] != manifest["dictionary_versions"]):
        raise ValueError("H7 does not match H8")
    summary = json.loads(h7files["summary.json"].read_text("utf-8"))
    for path, key in (("config/a_slm_inference_v1.json", "inference_sha256"),
                      ("config/a_h7_freeze_v1.json", "freeze_sha256"),
                      ("config/a_h7_runtime_patch_v1.json", "runtime_patch_sha256")):
        checked_json(root, path, sources, summary[key])
    policy = checked_json(root, cfg["selection_policy"], sources, lf=True)
    if set(policy["venue_ids"]) != {"venue:" + e[:-4] + ":" + e[-4:] + ":main" for e in cfg["selection_locks"]}:
        raise ValueError("Selection editions differ")
    papers = {p["paper_id"]: p for p in load_records(files["papers.jsonl"])}
    registry = {r["paper_id"]: r for r in load_records(files["paper_registry.csv"])}
    texts = {t["text_version_id"]: t for t in load_records(files["text_versions.jsonl"])}
    paper_nodes = {p["id"] for label, p in nodes if label == "Paper"}
    topics = {p["id"]: {"topic_id": p["id"], "topic_type": label, "topic_name": p["name"]}
              for label, p in nodes if label in RELATIONS.values()}
    if paper_nodes != set(papers) or set(registry) != set(papers):
        raise ValueError("Paper/registry/node sets differ")
    provenance = {}
    for line in h7files["inference_provenance.jsonl"].read_text("utf-8").splitlines():
        row = json.loads(line)
        pid = row["paper_id"]
        if pid in provenance or pid not in papers:
            raise ValueError("Duplicate or foreign NLP provenance")
        if row["protocol_sha256"] != summary["inference_sha256"] or not row["attempts"]:
            raise ValueError("NLP protocol/attempt mismatch")
        if row["attempts"][-1]["valid"] is not True or not row.get("receipt_sha256") or not row.get("source_commit"):
            raise ValueError("NLP provenance is not a verified success")
        paper, text = papers[pid], texts.get(row["text_version_id"])
        if (not text or paper["abstract_text_version_id"] != row["text_version_id"] or text["paper_id"] != pid
                or paper["abstract"] != text["normalized_text"] or row["normalized_text_sha256"] != text["normalized_text_sha256"]
                or sha256(text["normalized_text"].encode()) != row["normalized_text_sha256"]
                or row["venue_edition"] != f'{paper["conference"]}{paper["conference_year"]}'):
            raise ValueError("Stale or cross-paper NLP abstract binding: " + pid)
        provenance[pid] = row
    machines = dict(Counter(r["machine"]["machine_id"] for r in provenance.values()))
    if machines != summary["machines"]:
        raise ValueError("NLP machine receipt counts differ")
    editions, all_selected = {}, set()
    for edition, path in cfg["selection_locks"].items():
        lock, verified = selection_check(root, edition, path, policy, sources)
        selected = {p["paper_id"] for p in lock["papers"]}
        if selected & all_selected or not selected <= set(papers):
            raise ValueError("Overlapping or missing selected papers")
        all_selected.update(selected)
        eligible, text_count, nlp_count = set(), 0, 0
        for pid in selected:
            p, reg = papers[pid], registry[pid]
            if p["venue_id"] != reg["venue_id"] or f'{p["conference"]}{p["conference_year"]}' != edition:
                raise ValueError("Paper/registry edition mismatch")
            accepted = p["scope"] == reg["scope"] == "core" and p["track"] == reg["track"] == "main" and reg["status"] == "cvf_verified"
            has_text = bool(accepted and p.get("title", "").strip() and (p.get("abstract") or "").strip())
            success = pid in provenance
            text_count += has_text
            nlp_count += success
            if has_text and success:
                eligible.add(pid)
        if len(selected) != summary["papers_by_edition"][edition]:
            raise ValueError("H7 selected-paper count mismatch")
        editions[edition] = dict(selected_count=len(selected), text_count=text_count, nlp_count=nlp_count,
                                 eligible_ids=eligible, selection_verified=verified,
                                 selection_snapshot_id=lock["source_snapshot_id"])
    if all_selected != set(papers) or len(provenance) != sum(summary["papers_by_edition"].values()):
        raise ValueError("Incomplete five-edition H7/H8 inventory")
    h7edges = {e["edge_id"]: e for e in load_records(h7files["edges.csv"])}
    links, seen = [], set()
    for src, kind, dst, props in rels:
        if kind not in RELATIONS:
            continue
        old = h7edges.get(props["edge_id"])
        if (src not in papers or dst not in topics or topics[dst]["topic_type"] != RELATIONS[kind]
                or not old or (src, kind, dst, props["evidence_ids"]) != (old["src"], old["type"], old["dst"], old["evidence_ids"])):
            raise ValueError("Invalid H8 topic edge or H7 mismatch")
        seen.add(props["edge_id"])
        links.append((src, dst))
    if seen != set(h7edges):
        raise ValueError("H8 omitted H7 topic edges")
    return dict(editions=editions, topics=topics, links=links, sources=dict(sorted(sources.items())),
                snapshot_id=manifest["snapshot_id"], content_sha256=digest, machines=machines)
