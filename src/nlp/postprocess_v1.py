"""One final, dev-reviewed postprocessing round; never reads annotations."""
import re
from .evaluate_dev import ner_key, re_key, combine
from .dev_slm import occurrences, method_alias
from .dev_precision import precision_mentions, veto_relations

TECHNIQUE = re.compile(r"\b(?:(?:linear|logistic|ridge|lasso|polynomial) regression|gradient descent|least squares)\b", re.I)


def normalize(rows, papers, extractor, *, technical=False):
    texts = {p["paper_id"]: p["normalized_text"] for p in papers}
    result = {}
    for original in rows.values():
        text = texts[original["paper_id"]]
        start, end = int(original["start_char"]), int(original["end_char"])
        surface = text[start:end]
        if original["entity_type"] == "Dataset" and re.fullmatch(
                r"(?:(?:OOD|public|real-world|image|video|training|test|evaluation|auxiliary|outlier|various|several|multiple|large-scale)\s+)*(?:datasets?|data|benchmarks?)", surface, re.I):
            continue
        parts = [(start, end)]
        # Split only a parenthesized suffix, never an acronym embedded inside a full phrase.
        m = re.fullmatch(r"(.+?)\s*\(([^()]+)\)(?:\s+(?:method|mechanism|model|block|training|architectures?))?", surface, re.I)
        if m and (re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,14}", m[2]) or
                  re.fullmatch(r"[A-Z][A-Z0-9-]{1,14}", m[1])):
            parts = [(start+m.start(1), start+m.end(1)), (start+m.start(2), start+m.end(2))]
        for a,b in parts:
            value=text[a:b]
            entity=extractor.entities.get(original["entity_id"])
            # Keep semantic nouns in established names such as Diffusion Model.
            if not (entity and method_alias(value,entity)):
                value=re.sub(r"\s+(?:method|mechanism|model|block|training|architectures?)$", "", value, flags=re.I)
            else:
                value=re.sub(r"\s+(?:method|mechanism)$", "", value, flags=re.I)
            b=a+len(value)
            row=dict(original,start_char=a,end_char=b,evidence_text=value,postprocess="round1")
            # Trim descriptive tails only when they follow a complete approved alias.
            matches=[(m,e) for m,e in extractor.mentions(value)
                     if m.start_char==0 and e["label"]==row["entity_type"]]
            for mention,e in matches:
                tail=value[mention.end_char:]
                if re.fullmatch(r"\s+(?:token embeddings?|embeddings?|mechanisms?|methods?)",tail,re.I):
                    b=a+mention.end_char;value=text[a:b]
                    row.update(end_char=b,evidence_text=value)
            if row["entity_type"]=="Method" and re.fullmatch(r"[\w -]+",value):
                tasks=[e for e in extractor.entities.values() if e["label"]=="Task"
                       and value.casefold() in {x.casefold() for x in [e["name"],*e["aliases"]]}]
                if surface.lower().endswith(" model") and tasks:
                    row.update(entity_type="Task",entity_id=tasks[0]["id"],relation_type="")
            if re.fullmatch(r"test[ -]time adaptation", value,re.I) and re.search(
                    r"\bas (?:an? )?$",text[max(0,a-20):a],re.I):
                row.update(entity_type="Method",entity_id="",relation_type="USES_METHOD")
            # Repair IDs only from the approved dictionary, never create an ID from dev.
            mapped=extractor.entities.get(row["entity_id"] or row.get("proposed_entity_id",""))
            if mapped and mapped["label"]==row["entity_type"] and method_alias(value,mapped):
                doc=extractor.nlp(text);span=doc.char_span(a,b)
                if span is not None and not extractor.meaning_error(span,mapped,text):
                    row["entity_id"]=mapped["id"]
            if not row["entity_id"]:
                exact=[e for m,e in extractor.mentions(value)
                       if m.start_char==0 and m.end_char==len(value) and e["label"]==row["entity_type"]]
                if len(exact)==1:
                    doc=extractor.nlp(text);span=doc.char_span(a,b)
                    if span is not None and not extractor.meaning_error(span,exact[0],text):
                        row["entity_id"]=exact[0]["id"]
            if row["entity_id"] and extractor.entities[row["entity_id"]]["label"]!=row["entity_type"]:
                row["entity_id"]=""
            result[ner_key(row)]=row
            # A defined name/acronym may recur elsewhere. Add those exact spans for NER only.
            if len(parts)>1:
                for hit in occurrences(text,value):
                    if re.search(r"https?://\S*$",text[:hit.start()]):continue
                    repeat=dict(row,start_char=hit.start(),end_char=hit.end(),
                                evidence_text=hit[0],relation_type="")
                    result.setdefault(ner_key(repeat),repeat)
    if technical:
        for paper in papers:
            text=paper["normalized_text"]
            for hit in TECHNIQUE.finditer(text):
                if re.search(r"https?://\S*$",text[:hit.start()]):continue
                row=dict(paper_id=paper["paper_id"],text_version_id=paper["text_version_id"],
                    start_char=hit.start(),end_char=hit.end(),evidence_text=hit[0],
                    entity_type="Method",entity_id="",relation_type="",technical_terminology=True,
                    rule_id="round1-technical-ner")
                result.setdefault(ner_key(row),row)
    return result


def predict_round1(t1, t2, papers, extractor, *, technical=True):
    t1_ner,t1_re=t1
    normalized=normalize(t2,papers,extractor,technical=technical)
    base=normalize(t1_ner,papers,extractor)
    filtered,removed=precision_mentions(base,normalized,extractor)
    for k,r in normalized.items():
        if r.get("technical_terminology"):filtered[k]=r
    mentions,_=combine((base,t1_re),(filtered,{}))
    relations,vetoed=veto_relations(extractor,papers,t1_re,t1_ner,normalized)
    # Clause-local comparison veto, applied to both T1 and T2 accepted evidence.
    texts={p["paper_id"]:p["normalized_text"] for p in papers}
    for key,row in list(relations.items()):
        text=texts[row["paper_id"]]
        start=int(row["start_char"])
        if re.search(r"(?:similar to|compared (?:with|to)|unlike|in contrast to)\s*$",
                     text[max(0,start-60):start],re.I):
            vetoed.append(dict(**row,filter_reason="comparison_only_mention"))
            del relations[key]
    return mentions,relations,dict(removed=removed,vetoed=vetoed)
