"""R5 evaluation: synthetic fixture or gated, reconciled test/audit inputs. No SLM calls."""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import shutil
import tempfile

from . import r5_metrics as m
from .verify_test_labels import FIELDS, TRACK_FIELDS

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "config/a_r5_evaluation_v1.json"


def within(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Inputs/outputs require repository-relative paths")
    result = (root / path).resolve()
    if not result.is_relative_to(root.resolve()):
        raise ValueError("Path escapes repository")
    return result


def require_ref(ref):
    if (not isinstance(ref, dict) or not isinstance(ref.get("path"), str)
            or not ref["path"] or len(ref.get("sha256", "")) != 64
            or any(c not in "0123456789abcdef" for c in ref["sha256"])):
        raise ValueError("Missing path/SHA256 binding")


def read_bound(root, ref, normalize=False):
    require_ref(ref)
    raw = within(root, ref["path"]).read_bytes()
    checked = raw.replace(b"\r\n", b"\n") if normalize else raw
    if m.sha(checked) != ref["sha256"]:
        raise ValueError("SHA256 mismatch: " + ref["path"])
    return raw


def confirmations(value, lower):
    if set(value) != {"A", "B"}:
        raise ValueError("Both A and B confirmations required")
    for info in value.values():
        if info.get("confirmed") is not True or not info.get("name", "").strip():
            raise ValueError("Named human confirmations required; do not infer consent")
        if m.stamp(info["at"]) < m.stamp(lower):
            raise ValueError("Confirmation predates completion")


def gate(receipt, config):
    """Declaration-only gate: do not read referenced inputs until all stages are sealed."""
    if (receipt.get("version") != "r5-receipt-v1" or receipt.get("scope") != "official"
            or receipt.get("synthetic") is not False or receipt.get("bindings") != config["bindings"]):
        raise ValueError("Official receipt/snapshot/subset bindings required")
    independent = receipt["independent"]
    if set(independent) != {"A", "B"}:
        raise ValueError("Two independent annotation passes required")
    paths = []
    for actor, info in independent.items():
        if (info.get("completed") is not True or info.get("confirmed") is not True
                or not info.get("name", "").strip() or info.get("origin") != "manual_independent"):
            raise ValueError("Independent manual pass must be completed and explicitly confirmed: " + actor)
        m.stamp(info["sealed_at"])
        for key in ("annotations", "tracking"):
            require_ref(info[key])
            paths.append(info[key]["path"])
    final = receipt["adjudication"]
    audit = receipt["audit"]
    for info in (final, audit):
        if info.get("status") != "complete":
            raise ValueError("R3/R4 reconciliation is pending; no real scores may be computed")
        confirmations(info["confirmations"], info["completed_at"])
    if any(m.stamp(info["sealed_at"]) > m.stamp(final["completed_at"]) for info in independent.values()):
        raise ValueError("Adjudication predates an independent pass")
    for key in ("annotations", "tracking", "log"):
        require_ref(final[key])
        paths.append(final[key]["path"])
    if len(paths) != len(set(paths)):
        raise ValueError("Independent passes and reconciled gold must use separate files")
    if set(audit["forms"]) != {"edge_sample.csv", "node_sample.csv", "edge_adjudication.csv"}:
        raise ValueError("All three complete audit forms are required")
    for name, ref in audit["forms"].items():
        require_ref(ref)
        if ref["path"] != config["audit_dir"] + "/" + name:
            raise ValueError("Audit form path differs from locked sample")
    if audit.get("sample_manifest_sha256") != config["sample_manifest"]["sha256"]:
        raise ValueError("Audit sample manifest binding differs")
    return receipt


def csv_rows(raw, fields):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    rows = list(reader)
    if reader.fieldnames != fields or any(set(r) != set(fields) or any(v is None for v in r.values()) for r in rows):
        raise ValueError("Wrong or malformed annotation CSV schema")
    return rows


def entities_of(dictionary):
    rows = [dict(e, label=typ) for key, typ in (("tasks", "Task"), ("methods", "Method"), ("datasets", "Dataset"))
            for e in dictionary[key]]
    result = {e["id"]: e for e in rows}
    if len(result) != len(rows) or not result:
        raise ValueError("Dictionary must have unique nonempty IDs")
    return result


def load_gold(root, receipt, papers, entities):
    passes = {}
    for actor, info in receipt["independent"].items():
        rows = csv_rows(read_bound(root, info["annotations"]), FIELDS)
        tracking = csv_rows(read_bound(root, info["tracking"]), TRACK_FIELDS)
        m.validate_annotations(rows, tracking, papers, entities, actor, "manual_independent", info["sealed_at"])
        passes[actor] = rows
    info = receipt["adjudication"]
    rows = csv_rows(read_bound(root, info["annotations"]), FIELDS)
    tracking = csv_rows(read_bound(root, info["tracking"]), TRACK_FIELDS)
    m.validate_annotations(rows, tracking, papers, entities, "A|B", "manual_adjudicated", info["completed_at"])
    log = json.loads(read_bound(root, info["log"]))
    lower = max((m.stamp(i["sealed_at"]) for i in receipt["independent"].values())).isoformat()
    reconciliation = m.reconcile(passes["A"], passes["B"], rows, log, lower, info["completed_at"])
    return rows, passes, reconciliation


def load_sources(root, config):
    # Metadata and immutable kit files only; caller has already checked the complete receipt.
    pinned = {name: read_bound(root, ref) for name, ref in config["sources"].items()}
    for ref in config["baseline_code"]:
        read_bound(root, ref, normalize=True)
    kits = {actor: json.loads(pinned["kit_" + actor]) for actor in ("A", "B")}
    contents = {}
    for actor, kit in kits.items():
        folder = str(Path(config["sources"]["kit_" + actor]["path"]).parent).replace("\\", "/")
        contents[actor] = {name: read_bound(root, dict(path=folder + "/" + name, sha256=digest))
                           for name, digest in kit["readonly_files"].items()}
        if kit["annotator"] != actor or kit["papers"] != 25:
            raise ValueError("Unexpected annotation kit")
    for name in ("abstracts.jsonl", "dictionary_v3.json", "test_subset_25.csv"):
        if contents["A"][name] != contents["B"][name]:
            raise ValueError("A/B source kits differ")
    papers = [json.loads(line) for line in contents["A"]["abstracts.jsonl"].splitlines()]
    if len(papers) != 25 or len({p["paper_id"] for p in papers}) != 25:
        raise ValueError("Need exactly 25 locked test abstracts")
    if sorted(Counter(p["venue_edition"] for p in papers).values()) != [5]*5:
        raise ValueError("Locked test sample must contain five papers per edition")
    for p in papers:
        if p["split"] != "test" or m.sha(p["normalized_text"].encode()) != p["normalized_text_sha256"]:
            raise ValueError("Invalid test source split/text hash")
    subset = list(csv.DictReader(io.StringIO(pinned["subset"].decode("utf-8-sig"))))
    if {p["paper_id"] for p in papers} != {r["paper_id"] for r in subset}:
        raise ValueError("Kit differs from locked 25-paper subset")
    return papers, json.loads(contents["A"]["dictionary_v3.json"]), json.loads(pinned["h7_manifest"])


def validate_predictions(ner, relations, papers, entities):
    by_id = {p["paper_id"]: p for p in papers}
    for is_re, rows in ((False, ner), (True, relations)):
        seen = set()
        for row in rows:
            p = by_id.get(row["paper_id"])
            if not p or row["text_version_id"] != p["text_version_id"]:
                raise ValueError("Prediction outside pinned test text")
            typ, eid = row["entity_type"], row.get("entity_id")
            if (typ not in m.LABELS or (is_re and not eid)
                    or (eid and (eid not in entities or entities[eid]["label"] != typ))):
                raise ValueError("Prediction ID/type differs from frozen dictionary")
            a, b = int(row["start_char"]), int(row["end_char"])
            text = p["normalized_text"]
            if not 0 <= a < b <= len(text) or text[a:b] != row["evidence_text"]:
                raise ValueError("Prediction evidence span differs from pinned text")
            if is_re:
                if row["relation_type"] != m.RELATIONS[typ]:
                    raise ValueError("Prediction relation/type mismatch")
            else:
                key = m.ner_key(row)
                if key in seen:
                    raise ValueError("Duplicate NER prediction span/type")
                seen.add(key)


def load_h7(root, manifest, papers):
    if (manifest["fixture"] is not False or manifest["graph_ready"] is not True
            or manifest["configuration"] != "T1_v3_T2_precision_round1_no_technical"):
        raise ValueError("Not the frozen production H7")
    selected = {p["paper_id"] for p in papers}
    result = []
    for name in ("ner_predictions.jsonl", "relation_predictions.jsonl"):
        refs = [r for r in manifest["files"] if r["path"] == "data/processed/mxh_cv_trend/nlp/" + name]
        if len(refs) != 1:
            raise ValueError("Missing/duplicate H7 prediction sidecar")
        raw = read_bound(root, refs[0])
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        if len(rows) != refs[0]["record_count"]:
            raise ValueError("H7 sidecar record count differs")
        result.append([r for r in rows if r["paper_id"] in selected])
    return result


def baseline(dictionary, papers, expected_spacy):
    # Import frozen rule code only after both reconciliations, hashes and spans pass.
    import spacy
    if spacy.__version__ != expected_spacy:
        raise ValueError("Baseline requires the frozen spaCy version: " + expected_spacy)
    from src.nlp.rules import Extractor
    from src.nlp.evaluate_dev import predict
    ner, relations = predict(Extractor(dictionary, "blank"), papers)
    return list(ner.values()), list(relations.values())


def build_report(gold, passes, predictions, papers, entities, audit, reconciliation, scope, proof):
    configurations = {}
    for name, (ner, relations) in predictions.items():
        validate_predictions(ner, relations, papers, entities)
        configurations[name] = m.evaluate(gold, ner, relations)
    return dict(version="r5-result-v1", scope=scope, actual_project_scored=scope == "official_after_reconciliation",
        project_quality_claim=scope == "official_after_reconciliation", model_calls=0,
        papers=len(papers), per_edition=dict(sorted(Counter(p["venue_edition"] for p in papers).items())),
        annotation_rows=len(gold), reconciliation=reconciliation,
        configurations=configurations, agreement=m.agreement(passes["A"], passes["B"], papers, entities),
        graph_audit=audit, provenance=proof,
        metric_policy=dict(NER="exact paper/text version/span/type", RE="distinct paper/relation/frozen entity ID",
                           zero_division=0, interval="Wilson per audit stratum only; no aggregate 95% claim"))


def official(root, receipt, config):
    gate(receipt, config)  # MUST precede all referenced input reads, scoring and baseline imports.
    papers, dictionary, h7 = load_sources(root, config)
    entities = entities_of(dictionary)
    gold, passes, reconciliation = load_gold(root, receipt, papers, entities)
    for ref in receipt["audit"]["forms"].values():
        read_bound(root, ref)
    read_bound(root, config["sample_manifest"])
    from src.audit.trend_summary import verify
    manifest, rows, proof, commit_time = verify(root, config["audit_dir"], config["sample_commit"])
    if proof["review_input_sha256"] != {name: ref["sha256"] for name, ref in receipt["audit"]["forms"].items()}:
        raise ValueError("Audit forms changed since the signed receipt was checked")
    if any(m.stamp(r["reviewed_at"]) > m.stamp(receipt["audit"]["completed_at"])
           for r in rows["edges"] + rows["nodes"] + rows["decisions"] if r["reviewed_at"]):
        raise ValueError("Audit completion seal predates a judgment/decision")
    audit = m.audit_metrics(rows["edges"], rows["nodes"], rows["decisions"], manifest["edge_strata"], commit_time)
    chosen = load_h7(root, h7, papers)
    validate_predictions(*chosen, papers, entities)
    t1 = baseline(dictionary, papers, config["spacy_version"])
    proof.update(receipt_canonical_sha256=m.sha(m.encoded(receipt)), config_canonical_sha256=m.sha(m.encoded(config)),
                 sources=config["sources"], baseline_code=config["baseline_code"],
                 receipt=receipt, baseline="frozen T1_v3 blank rules; no SLM; evaluated on same 25 papers")
    return build_report(gold, passes, {"T1_v3": t1, "H7_frozen": chosen}, papers, entities, audit,
                        reconciliation, "official_after_reconciliation", proof)


def publish(root, output, report):
    out = within(root, output)
    scope = report["scope"]
    allowed = "outputs/trend/r5_fixture_" if scope == "fixture_not_project_quality" else "outputs/trend/quality/r5_"
    relative = out.relative_to(root.resolve()).as_posix()
    if not relative.startswith(allowed) or "/" in relative[len(allowed):] or not relative[len(allowed):]:
        raise ValueError("Output must be a new R5 result directory, separate from source/gold/audit")
    body = m.encoded(report)
    files = {"result.json": body, "manifest.json": m.encoded(dict(
        version="r5-output-v1", scope=scope, files={"result.json": m.sha(body)}))}
    if out.exists():
        if not out.is_dir() or {p.name for p in out.iterdir()} != set(files) or any(
                (out / name).read_bytes() != data for name, data in files.items()):
            raise ValueError("Refusing to overwrite a different existing R5 result")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".r5-", dir=out.parent))
    try:
        for name, data in files.items():
            (temporary / name).write_bytes(data)
        temporary.rename(out)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    fixture = sub.add_parser("fixture", help="Synthetic 25-paper fixture only")
    fixture.add_argument("--out", default="outputs/trend/r5_fixture_v1")
    score = sub.add_parser("score", help="Official only after signed R3/R4 reconciliation")
    score.add_argument("--receipt", required=True)
    score.add_argument("--out", default="outputs/trend/quality/r5_final")
    args = parser.parse_args()
    try:
        if args.command == "fixture":
            from .r5_fixture import report as fixture_report
            result = fixture_report()
        else:
            config = json.loads(within(ROOT, CONFIG).read_bytes())
            receipt_raw = within(ROOT, args.receipt).read_bytes()
            result = official(ROOT, json.loads(receipt_raw), config)
            result["provenance"]["receipt_file_sha256"] = m.sha(receipt_raw)
            result["provenance"]["config_file_sha256"] = m.sha(within(ROOT, CONFIG).read_bytes())
        result["provenance"]["tool_sha256_lf"] = {name: m.sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
            for name in ("src/gold/r5.py", "src/gold/r5_metrics.py", "src/gold/r5_fixture.py",
                         "src/gold/verify_test_labels.py")}
        publish(ROOT, args.out, result)
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        parser.exit(1, "ERROR: " + str(exc) + "\n")
    print(json.dumps(dict(scope=result["scope"], papers=result["papers"], output=args.out,
                          actual_project_scored=result["actual_project_scored"], model_calls=0)))


if __name__ == "__main__":
    main()
