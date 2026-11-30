"""Score the existing rule configurations on the 25 locked dev abstracts."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path

from src.collect.common import REPO_ROOT
from .h7_inputs import prepare
from .rules import Extractor

LABELS = ("Task", "Method", "Dataset")
RELATIONS = ("STUDIES_TASK", "USES_METHOD", "EVALUATED_ON")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf8"))


def write_csv(path, rows, fields):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_bytes(b"\xef\xbb\xbf" + stream.getvalue().encode("utf8"))


def score(gold, predicted):
    tp = len(gold & predicted)
    fp = len(predicted - gold)
    fn = len(gold - predicted)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return dict(tp=tp, fp=fp, fn=fn, gold=len(gold), predicted=len(predicted),
                precision=precision, recall=recall,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)


def ner_key(row):
    return (row["paper_id"], row["text_version_id"], int(row["start_char"]),
            int(row["end_char"]), row["entity_type"])


def re_key(row):
    return (row["paper_id"], row["relation_type"], row["entity_id"])


def load_dev(root):
    gold_path = root / "data/gold/adjudicated.csv"
    with gold_path.open(encoding="utf-8-sig", newline="") as stream:
        gold = list(csv.DictReader(stream))
    with (root / "data/gold/gold_set.csv").open(encoding="utf-8-sig", newline="") as stream:
        locked = {r["paper_id"] for r in csv.DictReader(stream) if r["split"] == "dev"}
    if len(locked) != 25 or {r["paper_id"] for r in gold} != locked:
        raise ValueError("Adjudicated annotations must cover exactly the 25 locked dev IDs")
    graph = json.loads((root / "config/trend_graph.json").read_text("utf8"))
    papers = [p for edition in graph["editions"]
              for p in prepare(root, edition["name"], edition["h5_dir"] + "/snapshot_manifest.json", "dev")]
    by_id = {p["paper_id"]: p for p in papers}
    if len(papers) != 25 or set(by_id) != locked:
        raise ValueError("Expected one pinned abstract for each dev paper")
    for row in gold:
        paper = by_id[row["paper_id"]]
        if row["split"] != "dev" or row["entity_type"] not in LABELS:
            raise ValueError("Unexpected gold split or entity type")
        for key in ("text_version_id", "normalized_text_sha256", "venue_edition"):
            if row[key] != paper[key]:
                raise ValueError("Annotation text binding differs: " + key)
        start, end = int(row["start_char"]), int(row["end_char"])
        text = paper["normalized_text"]
        if not 0 <= start < end <= len(text) or text[start:end] != row["evidence_text"]:
            raise ValueError("Invalid gold span")
        if row["relation_type"] and row["relation_type"] != dict(zip(LABELS, RELATIONS))[row["entity_type"]]:
            raise ValueError("Gold relation/type mismatch")
    if len({ner_key(r) for r in gold}) != len(gold):
        raise ValueError("Duplicate gold span/type")
    return gold, papers


def predict(extractor, papers):
    mentions, relations = {}, {}
    for paper in papers:
        text = paper["normalized_text"]
        for mention, entity in extractor.mentions(text):
            if extractor.meaning_error(mention, entity, text):
                continue
            row = dict(paper_id=paper["paper_id"], text_version_id=paper["text_version_id"],
                       start_char=mention.start_char, end_char=mention.end_char, evidence_text=mention.text,
                       entity_type=entity["label"], entity_id=entity["id"])
            mentions[ner_key(row)] = row
        # Use the same public relation entry point as the H7 pipeline. Its evidence spans are sentences.
        for candidate in extractor.candidates(text, "abstract", text):
            if candidate.reason:
                continue
            entity = extractor.entities[candidate.entity_id]
            row = dict(paper_id=paper["paper_id"], text_version_id=paper["text_version_id"],
                       entity_type=entity["label"], entity_id=entity["id"],
                       relation_type=dict(zip(LABELS, RELATIONS))[entity["label"]],
                       start_char=candidate.start, end_char=candidate.end,
                       evidence_text=text[candidate.start:candidate.end], rule_id=candidate.rule_id)
            relations.setdefault(re_key(row), row)
    return mentions, relations



def combine(t1, t2, *, anchor_relations=False):
    """Prefer T2 boundaries/types where overlapping; add disjoint T1 mentions and union RE."""
    t1_ner, t1_re = t1
    t2_ner, t2_re = t2
    mentions = dict(t2_ner)
    for key, row in t1_ner.items():
        overlap = any(k[0:2] == key[0:2] and max(k[2], key[2]) < min(k[3], key[3])
                      for k in t2_ner)
        if not overlap:
            mentions[key] = row
    if anchor_relations:
        t2_re = {re_key(r): r for r in t2_ner.values() if r.get("entity_id") and r.get("relation_type") and any(
            m["paper_id"] == r["paper_id"] and m["text_version_id"] == r["text_version_id"]
            and m["entity_id"] == r["entity_id"] and m["entity_type"] == r["entity_type"]
            and max(int(m["start_char"]), int(r["start_char"])) < min(int(m["end_char"]), int(r["end_char"]))
            for m in t1_ner.values())}
    return mentions, {**t1_re, **t2_re}


def evaluate(root, output, *, include_slm=False, replay_only=False, slm_model="qwen3:4b"):
    gold, papers = load_dev(root)
    paths = ["config/a4_dictionary.json", "config/b5_method_dictionary.json",
             "outputs/trend/pre_h7_review/v3/a_trend_dictionary_v3.draft.json"]
    a4, b5, v3 = [json.loads((root / p).read_text("utf8")) for p in paths]
    baseline = {**a4, "methods": b5["methods"]}
    configurations = {"T1_A4_B5": baseline, "T1_v3": v3}
    slm_run = None
    predicted_configs = {}
    for name, dictionary in configurations.items():
        extractor = Extractor(dictionary, "blank")
        predicted_configs[name] = (*predict(extractor, papers), extractor.runtime)
    if include_slm:
        from .dev_slm import run
        extractor = Extractor(v3, "blank")
        t2_ner, t2_re, slm_run = run(root, papers, extractor, output / ("slm_v4_" + slm_model.replace(":", "_")), replay_only=replay_only, model=slm_model)
        predicted_configs["T2_v3"] = (t2_ner, t2_re, slm_run["model"])
        hybrid_ner, hybrid_re = combine(predicted_configs["T1_v3"][:2], (t2_ner, t2_re))
        predicted_configs["T1_v3_T2"] = (hybrid_ner, hybrid_re, slm_run["model"] + "+" + extractor.runtime)
        anchored_ner, anchored_re = combine(predicted_configs["T1_v3"][:2], (t2_ner, t2_re), anchor_relations=True)
        predicted_configs["T1_v3_T2_anchored"] = (anchored_ner, anchored_re, slm_run["model"] + "+" + extractor.runtime)
        from .dev_precision import precision_mentions, veto_relations
        filtered, removed = precision_mentions(predicted_configs["T1_v3"][0], t2_ner, extractor)
        filtered_ner, _ = combine(predicted_configs["T1_v3"][:2], (filtered, t2_re))
        precision_re, vetoed = veto_relations(extractor, papers, predicted_configs["T1_v3"][1], predicted_configs["T1_v3"][0], t2_ner)
        predicted_configs["T1_v3_T2_precision"] = (filtered_ner, precision_re, slm_run["model"] + "+" + extractor.runtime)
        write_json(output / "relation_vetoed.json", vetoed)
        write_json(output / "precision_filter_removed.json", removed)
        from .postprocess_v1 import predict_round1
        for technical in (False, True):
            n, r, log = predict_round1(predicted_configs["T1_v3"][:2], t2_ner, papers, extractor, technical=technical)
            name = "T1_v3_T2_precision_round1" + ("" if technical else "_no_technical")
            predicted_configs[name] = (n, r, slm_run["model"] + "+" + extractor.runtime)
            write_json(output / (name + "_filters.json"), log)

    gold_ner = {ner_key(r): r for r in gold}
    gold_re = {re_key(r): r for r in gold if r["entity_id"] and r["relation_type"]}
    metrics, errors, predictions, results = [], [], [], {}
    for name, (predicted_ner, predicted_re, runtime) in predicted_configs.items():
        results[name] = dict(NER=score(set(gold_ner), set(predicted_ner)),
                             RE=score(set(gold_re), set(predicted_re)), runtime=runtime)
        for task, expected, actual, labels, key_index in [
                ("NER", gold_ner, predicted_ner, LABELS, 4),
                ("RE", gold_re, predicted_re, RELATIONS, 1)]:
            for label in ("micro", *labels):
                g = {k for k in expected if label == "micro" or k[key_index] == label}
                p = {k for k in actual if label == "micro" or k[key_index] == label}
                metrics.append(dict(configuration=name, task=task, label=label, **score(g, p)))
            for kind, keys, rows in [
                    ("FN", set(expected) - set(actual), expected),
                    ("FP", set(actual) - set(expected), actual)]:
                for key in sorted(keys):
                    row = rows[key]
                    errors.append(dict(configuration=name, task=task, error=kind, paper_id=row["paper_id"],
                        text_version_id=row["text_version_id"], start_char=row["start_char"], end_char=row["end_char"],
                        evidence_text=row["evidence_text"], entity_type=row["entity_type"],
                        entity_id=row["entity_id"], relation_type=row.get("relation_type", "")))
        predictions.extend(dict(configuration=name, task="NER", **r) for r in predicted_ner.values())
        predictions.extend(dict(configuration=name, task="RE", **r) for r in predicted_re.values())
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "metrics.csv", metrics, list(metrics[0]))
    write_csv(output / "errors.csv", errors, ["configuration", "task", "error", "paper_id", "text_version_id",
        "start_char", "end_char", "evidence_text", "entity_type", "entity_id", "relation_type"])
    with (output / "predictions.jsonl").open("w", encoding="utf8", newline="\n") as stream:
        for row in predictions:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = dict(status="development_comparison_pending_configuration_selection", papers=len(papers),
        gold_mentions=len(gold), gold_RE_keys_with_ID=len(gold_re),
        gold_relation_mentions=sum(bool(r["relation_type"]) for r in gold),
        gold_relation_mentions_with_ID=sum(bool(r["relation_type"] and r["entity_id"]) for r in gold),
        evaluation_scope="25 dev abstracts only; exact NER span/type; RE all predicted IDs across all dev papers against gold keys with IDs",
        missing_ID_policy="unresolved gold relations excluded from RE keys; report ID coverage separately",
        configurations=results, T2_status="evaluated" if slm_run else "not_evaluated", slm=slm_run, selection_status="pending",
        dictionary_sha256={p: digest(root / p) for p in paths},
        adjudicated_sha256=digest(root / "data/gold/adjudicated.csv"),
        gold_split_sha256=digest(root / "data/gold/gold_set.csv"),
        code_sha256={p: digest(root / p) for p in ("src/nlp/rules.py", "src/nlp/v3_terms.py", "src/nlp/evaluate_dev.py", "src/nlp/dev_slm.py", "src/nlp/dev_precision.py", "src/nlp/dev_error_analysis.py", "src/slm/client.py", "src/nlp/postprocess_v1.py")},
        source_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
    write_json(output / "summary.json", summary)
    from .dev_error_analysis import analyze
    analyze(root, output)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "outputs/trend/dev_evaluation")
    parser.add_argument("--slm-model", default="qwen3:4b", choices=["qwen3:4b", "qwen3:8b"])
    parser.add_argument("--include-slm", action="store_true")
    parser.add_argument("--replay-only", action="store_true", help="Require cached T2 outputs; never call Ollama")
    args = parser.parse_args()
    if args.replay_only and not args.include_slm:
        parser.error("--replay-only requires --include-slm")
    result = evaluate(REPO_ROOT, args.output_dir, include_slm=args.include_slm, replay_only=args.replay_only, slm_model=args.slm_model)
    print(json.dumps(result["configurations"], ensure_ascii=False, indent=2))
