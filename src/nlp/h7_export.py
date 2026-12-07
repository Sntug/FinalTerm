"""Export H7 offline from a complete, verified bundle using frozen dev postprocessing."""
import argparse
from collections import Counter
import json
from pathlib import Path

from contract_v2.text import canonical_json, evidence_id, identifier, sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.collect.contract import contract
from src.collect.pilot import snapshot_payload
from . import slm_shards as shards
from .dev_slm import parse_predictions
from .evaluate_dev import ner_key, predict, re_key
from .postprocess_v1 import predict_round1
from .rules import Extractor, RULE_VERSION
from .validation import TABLES, TREND_PROJECT, field_binding, load_inputs, validate_nlp

VERSION = "h7-cache-export-1.0.0"
CONFIGURATION = "T1_v4_T2_precision_round2_title_clause"


def complete_bundle(root, folder):
    """Validate the complete inventory before decoding any response for extraction."""
    spec, protocol_hash = shards.verify_freeze(root)
    freeze = shards.read(root / shards.FREEZE)
    if (freeze["configuration"] != CONFIGURATION or freeze["technical_terms_enabled"] is not False
            or freeze["abstract_only"] is not False):
        raise ValueError("Unsupported frozen H7 configuration")
    papers = shards.inventory(root, "all")
    header = shards.read(folder / "bundle.json")
    if (header.get("version") != "slm-bundle-v1" or header.get("scope") != "all"
            or header.get("protocol_sha256") != protocol_hash
            or header.get("inputs") != shards.bindings(papers)):
        raise ValueError("H7 requires a complete merged all-paper bundle")
    parts = header.get("merged_shards", [])
    if (not parts or any(not isinstance(p, list) or len(p) != 2
                         or any(type(v) is not int for v in p) for p in parts)):
        raise ValueError("Missing merged shard inventory")
    count = parts[0][1]
    if count < 1 or sorted(parts) != [[i, count] for i in range(count)]:
        raise ValueError("Incomplete or duplicate merged shards")
    expected = {shards.entry_name(p["paper_id"]) for p in papers}
    if {p.name for p in (folder / "papers").glob("*.json")} != expected:
        raise ValueError("Missing or extra paper receipts")
    rows, keys = {}, set()
    for paper in papers:
        row = shards.read(folder / "papers" / shards.entry_name(paper["paper_id"]))
        shards.validate_entry(folder, row, spec, protocol_hash, paper)
        if row["status"] != "ok":
            raise ValueError("Unresolved failed paper: " + paper["paper_id"])
        rows[paper["paper_id"]] = row
        keys.update(a["cache_key"] + ".json" for a in row["attempts"])
    if {p.name for p in (folder / "cache").glob("*.json")} != keys:
        raise ValueError("Missing or extra response cache files")
    return spec, protocol_hash, papers, rows


def replay(papers, extractor, responses, schema, title_by_id=None):
    """Apply the exact selected algorithm per paper; no annotation reads or model calls."""
    mentions, relations, audit = {}, {}, []
    relation_map = {"Task": "STUDIES_TASK", "Method": "USES_METHOD", "Dataset": "EVALUATED_ON"}
    for paper in papers:
        record = responses(paper)
        proposals = shards.client.parse_json(record, schema)
        t2, _, rejected = parse_predictions(paper, proposals, extractor)
        nn, rr, log = predict_round1(predict(extractor, [paper]), t2, [paper], extractor,
                                   technical=False)
        mentions.update(nn)
        relations.update(rr)
        if title_by_id is not None and paper["paper_id"] in title_by_id:
            title = title_by_id[paper["paper_id"]]
            context = title["normalized_text"] + "\n" + paper["normalized_text"]
            for candidate in extractor.candidates(title["normalized_text"], "title", context):
                if candidate.reason:
                    continue
                entity = extractor.entities[candidate.entity_id]
                row = dict(paper_id=paper["paper_id"], text_version_id=title["text_version_id"],
                           normalized_text_sha256=title["normalized_text_sha256"],
                           entity_type=entity["label"], entity_id=entity["id"],
                           relation_type=relation_map[entity["label"]],
                           start_char=candidate.start, end_char=candidate.end,
                           evidence_text=title["normalized_text"][candidate.start:candidate.end],
                           rule_id=candidate.rule_id)
                relations.setdefault(re_key(row), row)
        for stage, items in (("slm_validation", rejected), ("ner_precision", log["removed"]),
                             ("re_veto", log["vetoed"])):
            audit.extend(dict(paper_id=paper["paper_id"], stage=stage, detail=item) for item in items)
    return mentions, relations, audit


def tables(original, papers, mentions, relations, extractor):
    """Only accepted RE keys create edges. Unmapped NER goes to a null-ID review queue."""
    by_id = {p["paper_id"]: p for p in original["papers.jsonl"]}
    texts = {t["text_version_id"]: t for t in original["text_versions.jsonl"]}
    sources = {s["source_record_id"]: s for s in original["source_records.jsonl"]}
    provenance = {(r["paper_id"], r["field_name"]): r for r in original["field_provenance.csv"]}
    selected = {}
    for paper in papers:
        pid = paper["paper_id"]
        text = field_binding(by_id[pid], "abstract", texts, sources, provenance)
        if any(text[k] != paper[k] for k in ("text_version_id", "normalized_text_sha256", "normalized_text")):
            raise ValueError("Cache abstract differs from selected H5 text")
        selected[text["text_version_id"]] = text
        if by_id[pid].get("title_text_version_id"):
            title_text = field_binding(by_id[pid], "title", texts, sources, provenance)
            selected[title_text["text_version_id"]] = title_text
    nodes, edges, evidence, reviews = {}, {}, {}, {}

    def make_evidence(row, rule_id):
        paper = by_id[row["paper_id"]]
        text = selected.get(row["text_version_id"])
        if text is None:
            raise ValueError("Prediction text_version_id not bound for paper")
        a, b = int(row["start_char"]), int(row["end_char"])
        if (row["text_version_id"] != text["text_version_id"] or not 0 <= a < b <= len(text["normalized_text"])
                or text["normalized_text"][a:b] != row["evidence_text"]):
            raise ValueError("Prediction span/text binding mismatch")
        source = sources[text["source_record_id"]]
        ev = dict(evidence_kind="nlp", paper_id=paper["paper_id"], source_record_id=source["source_record_id"],
                  source_url=source["url"], field_path=text["field_path"], evidence_text=row["evidence_text"],
                  start_char=a, end_char=b, rule_id=rule_id, rule_version=RULE_VERSION,
                  captured_at=text["captured_at"], supporting_evidence_ids=[], owner=paper["owner"],
                  text_version_id=text["text_version_id"], normalized_text_sha256=text["normalized_text_sha256"],
                  normalization_version=text["normalization_version"])
        ev["evidence_id"] = evidence_id(ev)
        evidence[ev["evidence_id"]] = ev
        return paper, source, ev

    for key, row in sorted(relations.items()):
        entity = extractor.entities.get(row["entity_id"])
        relation = {"Task": "STUDIES_TASK", "Method": "USES_METHOD", "Dataset": "EVALUATED_ON"}
        if (key != re_key(row) or not entity or entity["label"] != row["entity_type"]
                or relation[entity["label"]] != row["relation_type"]):
            raise ValueError("Accepted relation has an unapproved ID/type/key")
        # Preserve native dictionary rule IDs; name SLM-supported evidence by its relation type.
        rule = row.get("rule_id") or ""
        if rule.startswith("slm-"):
            rule = "slm-" + entity["label"].lower() + "-frozen-hybrid"
        paper, source, ev = make_evidence(row, rule)
        eid = identifier("edge", *key)
        edges[eid] = dict(edge_id=eid, src=key[0], dst=key[2], type=key[1], weight=1,
                          derivation="nlp", validation_status="accepted", evidence_ids=[ev["evidence_id"]],
                          paper_ids=[key[0]], owner=paper["owner"], source_origin=[source["source"]],
                          project_id=TREND_PROJECT)
        node = nodes.setdefault(entity["id"], dict(id=entity["id"], label=entity["label"], name=entity["name"],
            owner=paper["owner"], source_origin=[], source_record_ids=[], validation_status="accepted",
            project_id=TREND_PROJECT, properties_json={k: entity[k] for k in contract()["node_properties"][entity["label"]] if k in entity}))
        node["source_origin"] = sorted(set(node["source_origin"] + [source["source"]]))
        node["source_record_ids"] = sorted(set(node["source_record_ids"] + [source["source_record_id"]]))
        node["owner"] = "|".join(sorted(set(node["owner"].split("|") + [paper["owner"]])))
    for key, row in sorted(mentions.items()):
        if key != ner_key(row):
            raise ValueError("NER key mismatch")
        if row.get("entity_id"):
            continue
        paper, _, ev = make_evidence(row, "slm-" + row["entity_type"].lower() + "-unmapped-ner")
        rid = identifier("review", "h7-unmapped", *map(str, key))
        reviews[rid] = dict(review_id=rid, paper_id=paper["paper_id"], entity_type=row["entity_type"],
            entity_id=None, field_name="abstract", reason="unmapped_entity: " + row["evidence_text"],
            candidate_ids=[], evidence_ids=[ev["evidence_id"]], review_status="open",
            assigned_to=paper["owner"], resolution_decision_id=None)
    data = dict(zip(TABLES, [sorted(v.values(), key=canonical_json) for v in (nodes, edges, evidence, reviews)]))
    validate_nlp(data, original, TREND_PROJECT)
    return data


def build(root, folder):
    """Prepare all bytes without publishing anything, after all cache checks have passed."""
    root, folder = Path(root).resolve(), Path(folder).resolve()
    spec, protocol_hash, papers, receipts = complete_bundle(root, folder)
    graph = shards.read(root / "config/trend_graph.json")
    output = "data/processed/mxh_cv_trend/nlp"
    if graph["project_id"] != TREND_PROJECT or graph["nlp_manifest"] != output + "/snapshot_manifest.json":
        raise ValueError("Unexpected H7 destination/project")
    out = within(root, output)
    if folder.is_relative_to(out) or out.is_relative_to(folder):
        raise ValueError("H7 output overlaps input cache")
    paths = [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]]
    inputs, original = load_inputs(root, paths)
    extractor = Extractor(shards.read(root / shards.DICTIONARY), "blank")

    by_id = {p["paper_id"]: p for p in original["papers.jsonl"]}
    texts = {t["text_version_id"]: t for t in original["text_versions.jsonl"]}
    sources = {s["source_record_id"]: s for s in original["source_records.jsonl"]}
    provenance = {(r["paper_id"], r["field_name"]): r for r in original["field_provenance.csv"]}
    title_by_id = {p["paper_id"]: field_binding(by_id[p["paper_id"]], "title", texts, sources, provenance)
                   for p in papers if by_id[p["paper_id"]].get("title_text_version_id")}

    def response(paper):
        row = receipts[paper["paper_id"]]
        return shards.validate_entry(folder, row, spec, protocol_hash, paper)

    mentions, relations, audit = replay(papers, extractor, response, spec["schema"], title_by_id=title_by_id)
    data = tables(original, papers, mentions, relations, extractor)
    provenance = []
    for paper in papers:
        row = receipts[paper["paper_id"]]
        provenance.append({**shards.bindings([paper])[0], **{k: row[k] for k in (
            "machine", "attempts", "request_sha256", "protocol_sha256", "source_commit", "recorded_at")},
            "receipt_sha256": sha256((folder / "papers" / shards.entry_name(paper["paper_id"])).read_bytes())})
    extra = {"ner_predictions.jsonl": sorted(mentions.values(), key=canonical_json),
             "relation_predictions.jsonl": sorted(relations.values(), key=canonical_json),
             "inference_provenance.jsonl": provenance, "postprocess_audit.jsonl": sorted(audit, key=canonical_json)}
    editions = {p["paper_id"]: p["venue_edition"] for p in papers}
    summary = dict(configuration=CONFIGURATION, abstract_only=False, papers=len(papers), network_requests=0,
        nodes=len(data["nodes.csv"]), edges=len(data["edges.csv"]), ner_mentions=len(mentions),
        unresolved_mentions=len(data["needs_review.csv"]), counts_by_label=dict(Counter(n["label"] for n in data["nodes.csv"])),
        counts_by_type=dict(Counter(e["type"] for e in data["edges.csv"])),
        papers_by_edition=dict(Counter(p["venue_edition"] for p in papers)),
        edges_by_edition=dict(Counter(editions[e["src"]] for e in data["edges.csv"])),
        machines=dict(Counter(r["machine"]["machine_id"] for r in receipts.values())),
        inference_sha256=protocol_hash, freeze_sha256=sha256((root / shards.FREEZE).read_bytes()),
        runtime_patch_sha256=sha256((root / shards.RUNTIME_PATCH).read_bytes()),
        bundle_sha256=sha256((folder / "bundle.json").read_bytes()),
        exporter_sha256=sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        input_manifests=[dict(path=p, snapshot_id=m["snapshot_id"], sha256=sha256((root / p).read_bytes())) for p, m in zip(paths, inputs)])
    files, contents = [], {}
    for name in TABLES:
        body = record_bytes(name, contract()["files"][name]["fields"], data[name])
        contents[out / name] = body
        files.append(dict(path=output + "/" + name, sha256=sha256(body), record_count=len(data[name]), role=contract()["files"][name]["stage"]))
    for name, rows in extra.items():
        body = record_bytes(name, [], rows)
        contents[out / name] = body
        files.append(dict(path=output + "/" + name, sha256=sha256(body), record_count=len(rows), role="provenance"))
    body = json_bytes(summary)
    contents[out / "summary.json"] = body
    files.append(dict(path=output + "/summary.json", sha256=sha256(body), record_count=1, role="provenance"))
    dict_ver = extractor.dictionary.get("version", "v4")
    manifest = dict(project_id=TREND_PROJECT, schema_version=contract()["schema_version"], code_version=VERSION,
        normalization_version="nfc-ws-1", parser_versions=sorted({v for m in inputs for v in m["parser_versions"]} | {extractor.runtime}),
        rule_versions={e["rule_id"]: e["rule_version"] for e in data["evidence.jsonl"]},
        dictionary_versions={dict_ver: dict_ver + ":" + sha256((root / shards.DICTIONARY).read_bytes().replace(b"\r\n", b"\n"))},
        applied_decision_ids=[], graph_ready=True, node_count=summary["nodes"], edge_count=summary["edges"], files=files,
        source_snapshot_id=identifier("snapshot:v2", *[m["snapshot_id"] for m in inputs]),
        created_at=max(r["recorded_at"] for r in receipts.values()),
        input_manifests=paths, model=spec["model"] + ":" + spec["model_digest"] + "+" + extractor.runtime,
        configuration=CONFIGURATION, fixture=False)
    manifest["snapshot_id"] = "snapshot:v2:" + sha256(canonical_json(snapshot_payload(manifest)).encode())
    contents[out / "snapshot_manifest.json"] = json_bytes(manifest)
    return manifest, contents, summary, original


def run(root, folder, verify_only=False):
    manifest, contents, summary, original = build(root, folder)
    if verify_only:
        if any(not p.is_file() or p.read_bytes() != body for p, body in contents.items()):
            raise ValueError("H7 differs from frozen cache replay")
    else:
        publish(contents)  # Validate every existing byte first; publish manifest last.
    from src.graph.snapshot import read_h7
    read_h7(Path(root), "data/processed/mxh_cv_trend/nlp/snapshot_manifest.json", original, TREND_PROJECT)
    return dict(passed=True, deterministic_replay=verify_only, snapshot_id=manifest["snapshot_id"], **summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export", "verify"])
    parser.add_argument("--cache-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(REPO_ROOT, args.cache_dir, args.command == "verify")
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
