"""Pure R5 metrics and validation; no model, filesystem or dataset access."""
from collections import Counter
from datetime import datetime
import hashlib
import json

from .verify_test_labels import FIELDS, RELATIONS

LABELS = tuple(RELATIONS)
BINDING = ("venue_edition", "text_version_id", "normalized_text_sha256")
SEMANTIC = tuple(k for k in FIELDS if k not in ("annotator", "annotation_origin"))


def sha(body):
    return hashlib.sha256(body).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf8")


def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp requires timezone")
    return dt


def ner_key(row):
    return (row["paper_id"], row["text_version_id"], int(row["start_char"]),
            int(row["end_char"]), row["entity_type"])


def re_key(row):
    return (row["paper_id"], row["relation_type"], row["entity_id"])


def semantic(row):
    return {k: str(row[k]) for k in SEMANTIC}


def label_sha(row):
    return sha(encoded(semantic(row)))


def validate_annotations(rows, tracking, papers, entities, actor, origin, completed_at):
    """Validate all 25 papers, including papers explicitly reviewed with zero labels."""
    by_id = {p["paper_id"]: p for p in papers}
    if len(papers) != 25 or len(by_id) != 25:
        raise ValueError("Expected exactly 25 distinct test papers")
    if len(tracking) != 25 or {r["paper_id"] for r in tracking} != set(by_id):
        raise ValueError("Tracking must cover all 25 papers exactly once")
    seen, counts = set(), Counter()

    def binding(row):
        paper = by_id.get(row["paper_id"])
        if not paper or row["annotator"] != actor or row["split"] != "test":
            raise ValueError("Wrong annotator, paper or split")
        if any(row[k] != paper[k] for k in BINDING):
            raise ValueError("Stale text binding")
        return paper

    for row in rows:
        paper = binding(row)
        if row["annotation_origin"] != origin:
            raise ValueError("Annotation origin differs from declared protocol")
        a, b = int(row["start_char"]), int(row["end_char"])
        text = paper["normalized_text"]
        if not 0 <= a < b <= len(text) or text[a:b] != row["evidence_text"]:
            raise ValueError("Invalid exact Unicode span")
        typ = row["entity_type"]
        if typ not in RELATIONS or not row["entity_name"].strip():
            raise ValueError("Invalid entity type/name")
        if row["relation_type"] not in ("", RELATIONS[typ]):
            raise ValueError("Relation/type mismatch")
        if row["entity_id"]:
            ent = entities.get(row["entity_id"])
            if not ent or ent["label"] != typ or ent["name"] != row["entity_name"]:
                raise ValueError("Noncanonical entity ID/type/name")
        key = ner_key(row)
        if key in seen:
            raise ValueError("Duplicate annotation span/type")
        seen.add(key)
        counts[row["paper_id"]] += 1
    for row in tracking:
        binding(row)
        count = counts[row["paper_id"]]
        if (row["status"] != ("completed_with_labels" if count else "completed_empty")
                or row["annotation_count"] != str(count)):
            raise ValueError("Incomplete tracking or annotation count mismatch")
        if stamp(row["reviewed_at"]) > stamp(completed_at):
            raise ValueError("Completion seal predates a paper review")


def reconcile(a, b, final, log, lower, upper):
    """Every disagreement or override needs a signed, hash-bound resolution."""
    maps = [{ner_key(r): r for r in rows} for rows in (a, b, final)]
    aa, bb, ff = maps
    needed = {key for key in set(aa) | set(bb) | set(ff)
              if not (key in aa and key in bb and key in ff
                      and semantic(aa[key]) == semantic(bb[key]) == semantic(ff[key]))}
    resolved = set()
    for row in log:
        key = (row["paper_id"], row["text_version_id"], int(row["start_char"]),
               int(row["end_char"]), row["entity_type"])
        if key not in needed or key in resolved:
            raise ValueError("Foreign, redundant or duplicate reconciliation entry")
        target = ff.get(key)
        if (row["final_status"] != ("included" if target else "excluded")
                or row["final_label_sha256"] != (label_sha(target) if target else "")):
            raise ValueError("Reconciliation does not bind the final gold label")
        if row["confirmed_by"] != "A|B" or not row["notes"].strip() or not row["adjudicator"].strip():
            raise ValueError("Reconciliation requires reason, adjudicator and A|B")
        if not stamp(lower) <= stamp(row["reviewed_at"]) <= stamp(upper):
            raise ValueError("Reconciliation time outside independent seals/final seal")
        resolved.add(key)
    if resolved != needed:
        raise ValueError("Unresolved annotation disagreements or unexplained gold edits")
    return dict(disagreements_or_overrides=len(needed), resolved=len(resolved))


def score(gold, predicted):
    tp, fp, fn = len(gold & predicted), len(predicted - gold), len(gold - predicted)
    return dict(tp=tp, fp=fp, fn=fn, gold=len(gold), predicted=len(predicted),
                precision=tp / len(predicted) if predicted else 0.0,
                recall=tp / len(gold) if gold else 0.0,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
                precision_defined=bool(predicted), recall_defined=bool(gold))


def evaluate(gold, ner, relations):
    gn, pn = {ner_key(r) for r in gold}, {ner_key(r) for r in ner}
    gr = {re_key(r) for r in gold if r["relation_type"] and r["entity_id"]}
    pr = {re_key(r) for r in relations}
    active = [r for r in gold if r["relation_type"]]
    missing = [r for r in active if not r["entity_id"]]
    return dict(NER=dict(micro=score(gn, pn), by_type={
        t: score({k for k in gn if k[-1] == t}, {k for k in pn if k[-1] == t}) for t in LABELS}),
        RE_known_ID=dict(micro=score(gr, pr), by_type={
            t: score({k for k in gr if k[1] == t}, {k for k in pr if k[1] == t})
            for t in RELATIONS.values()}),
        RE_coverage=dict(gold_relation_mentions=len(active), mapped_mentions=len(active)-len(missing),
                         unmapped_mentions=len(missing),
                         mapped_fraction=(len(active)-len(missing))/len(active) if active else None,
                         full_gold_RE_available=not missing,
                         limitation="RE recall/F1 conditional on gold mentions with frozen IDs; no IDs invented",
                         unmapped_gold=[semantic(r) for r in missing]),
        errors=dict(NER_fp=sorted(pn-gn), NER_fn=sorted(gn-pn),
                    RE_fp=sorted(pr-gr), RE_fn=sorted(gr-pr)))


def agreement(a, b, papers, entities):
    """Kappa on a fixed paper x dictionary-ID presence universe, separately from span F1."""
    universe = {(p["paper_id"], eid) for p in papers for eid in entities}
    pos = [{(r["paper_id"], r["entity_id"]) for r in rows if r["entity_id"]} for rows in (a, b)]
    if not universe or any(s - universe for s in pos):
        raise ValueError("Agreement requires a fixed nonempty candidate universe")
    n = len(universe)
    po = 1 - len(pos[0] ^ pos[1])/n
    pa, pb = (len(s)/n for s in pos)
    pe = pa*pb + (1-pa)*(1-pb)
    return dict(span_F1=score({ner_key(r) for r in a}, {ner_key(r) for r in b}),
        concept_presence_kappa=dict(value=(po-pe)/(1-pe) if pe < 1 else None,
            undefined_reason="Expected agreement is one" if pe == 1 else None,
            candidates=n, positive_A=len(pos[0]), positive_B=len(pos[1]),
            observed_agreement=po, expected_agreement=pe,
            universe="locked 25 paper IDs x all frozen dictionary IDs; binary concept presence",
            limitation="Not span/type kappa; negative prevalence can dominate; unmapped concepts excluded",
            unmapped_mentions={actor: sum(not r["entity_id"] for r in rows)
                               for actor, rows in zip(("A", "B"), (a, b))}))


def audit_metrics(edges, nodes, decisions, strata, commit_time=None):
    # Reuse the predeclared, frozen audit aggregation; never its file-writing CLI.
    from src.audit.trend_summary import aggregate, wilson
    result = aggregate(edges, nodes, decisions, strata, commit_time)
    result["node_identity_by_type"] = {}
    for typ in ("Author", "Institution"):
        group = [r for r in nodes if r["label"] == typ]
        counts = Counter(r["review_status"] for r in group)
        result["node_identity_by_type"][typ] = dict(
            sampled=len(group), correct=counts["correct"], incorrect=counts["incorrect"],
            unverifiable=counts["unverifiable"],
            precision=counts["correct"]/len(group) if group else None,
            wilson95=wilson(counts["correct"], len(group)))
    result["node_scope"] = "Identity audit of sampled Author/Institution only, not all graph node labels"
    return result
