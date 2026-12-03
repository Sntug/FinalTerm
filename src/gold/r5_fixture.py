"""Entirely synthetic R5 fixture. Never imports or opens project labels/predictions."""
from copy import deepcopy

from . import r5_metrics as m

SEALED = "2020-01-01T10:00:00+00:00"
FINAL = "2020-01-01T12:00:00+00:00"


def data():
    papers = []
    for edition in range(5):
        for i in range(5):
            text = ("😀 TaskX uses MethodX on DataX. MethodX." if (edition, i) == (0, 0)
                    else "We evaluate on UnknownSet." if (edition, i) == (0, 1)
                    else "OtherX." if (edition, i) == (0, 2) else "No entities here.")
            papers.append(dict(paper_id=f"fixture:{edition}:{i}", text_version_id=f"fixture:text:{edition}:{i}",
                normalized_text=text, normalized_text_sha256=m.sha(text.encode()), split="test",
                venue_edition=f"fixture-edition-{edition}"))
    entities = {"fixture:" + typ.lower(): dict(id="fixture:" + typ.lower(), name=name, label=typ)
                for typ, name in (("Task", "TaskX"), ("Method", "MethodX"), ("Dataset", "DataX"))}

    def annotation(index, word, typ, start=None, eid=None):
        p = papers[index]
        a = p["normalized_text"].index(word) if start is None else start
        return dict(annotator="A", annotation_origin="manual_independent", split="test",
            **{k: p[k] for k in ("paper_id", *m.BINDING)}, start_char=str(a), end_char=str(a+len(word)),
            evidence_text=word, entity_type=typ, entity_name=word if eid == "" else entities[eid or "fixture:"+typ.lower()]["name"],
            entity_id="fixture:"+typ.lower() if eid is None else eid, relation_type=m.RELATIONS[typ])

    gold = [annotation(0, word, typ) for word, typ in (("TaskX", "Task"), ("MethodX", "Method"), ("DataX", "Dataset"))]
    gold += [annotation(0, "MethodX", "Method", papers[0]["normalized_text"].rindex("MethodX")),
             annotation(1, "UnknownSet", "Dataset", eid="")]
    a = deepcopy(gold)
    extra = annotation(2, "OtherX", "Method")
    b = [dict(r, annotator="B") for r in a if m.ner_key(r) != m.ner_key(a[3])] + [dict(extra, annotator="B")]
    gold = [dict(r, annotator="A|B", annotation_origin="manual_adjudicated") for r in gold]

    def tracking(rows, actor):
        return [dict(annotator=actor, split="test", **{k: p[k] for k in ("paper_id", *m.BINDING)},
            annotation_count=str(sum(r["paper_id"] == p["paper_id"] for r in rows)),
            status="completed_with_labels" if any(r["paper_id"] == p["paper_id"] for r in rows) else "completed_empty",
            reviewed_at=SEALED, notes="Synthetic fixture, not human project judgments") for p in papers]

    log = []
    for row, included in ((gold[3], True), (extra, False)):
        log.append(dict(**{k: row[k] for k in ("paper_id", "text_version_id", "start_char", "end_char", "entity_type")},
            final_status="included" if included else "excluded", final_label_sha256=m.label_sha(row) if included else "",
            notes="Synthetic resolved disagreement", adjudicator="Synthetic A and B", confirmed_by="A|B", reviewed_at=FINAL))
    ner = [dict(r) for r in gold[:4]] + [extra]
    ner[0].update(end_char=str(int(ner[0]["end_char"])+5), evidence_text="TaskX uses")
    relations = [dict(gold[1]), dict(gold[3]), dict(gold[2]), extra]
    baseline = (deepcopy(gold[:3]), deepcopy(gold[:3]))
    return dict(papers=papers, entities=entities, a=a, b=b, gold=gold, log=log,
                tracking={actor: tracking(rows, actor) for actor, rows in (("A", a), ("B", b), ("A|B", gold))},
                chosen=(ner, relations), baseline=baseline)


def audit():
    def grade(sid, status="correct", reviewer="A", **kw):
        return dict(sample_id=sid, review_status=status, error_group="" if status == "correct" else "other",
            review_notes="" if status == "correct" else "Synthetic mismatch", reviewer_name=reviewer,
            reviewed_at=SEALED, assigned_reviewer=reviewer, **kw)
    strata, edges, decisions = {}, [], []
    for typ, population, statuses in (("AUTHORED", 900, ("correct", "correct")),
            ("STUDIES_TASK", 30, ("correct", "incorrect")),
            ("USES_METHOD", 60, ("correct", "unverifiable")),
            ("EVALUATED_ON", 10, ("correct", "correct"))):
        strata[typ] = dict(population=population, sampled=2)
        for i, status in enumerate(statuses):
            sid = "fixture-edge:" + typ + str(i)
            edges.append(grade(sid, status, edge_id=sid, type=typ, review_phase="primary", weight=999))
            decisions.append(dict(sample_id=sid, edge_id=sid, final_status="pending_review",
                resolution_notes="", adjudicator="", reviewed_at="", confirmed_by=""))
    edges.append(grade("fixture-cross", "incorrect", "B", edge_id=edges[0]["edge_id"],
                       type="AUTHORED", review_phase="cross", weight=999))
    decisions[0].update(final_status="correct", resolution_notes="Synthetic agreement", adjudicator="Synthetic A and B",
                        confirmed_by="A|B", reviewed_at=FINAL)
    nodes = [grade("fixture-author", label="Author"), grade("fixture-inst", "incorrect", label="Institution")]
    return edges, nodes, decisions, strata


def report():
    from .r5 import build_report
    d = data()
    for actor, rows in (("A", d["a"]), ("B", d["b"]), ("A|B", d["gold"])):
        m.validate_annotations(rows, d["tracking"][actor], d["papers"], d["entities"], actor,
            "manual_adjudicated" if actor == "A|B" else "manual_independent", FINAL if actor == "A|B" else SEALED)
    reconciled = m.reconcile(d["a"], d["b"], d["gold"], d["log"], SEALED, FINAL)
    return build_report(d["gold"], {"A": d["a"], "B": d["b"]},
        {"synthetic_T1": d["baseline"], "synthetic_H7": d["chosen"]}, d["papers"], d["entities"],
        m.audit_metrics(*audit()), reconciled, "fixture_not_project_quality",
        dict(synthetic=True, project_inputs_read=False, expected=dict(NER_tp=3, NER_fp=2, NER_fn=2,
            RE_tp=2, RE_fp=1, RE_fn=1, primary=8, cross=1, P_graph=0.955, P_NLP=0.55)))
