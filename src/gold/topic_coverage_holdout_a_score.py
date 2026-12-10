"""Replay only A's 30 authorized CVPR papers after independently authored labels froze."""
import csv,hashlib,html,json
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from src.gold.topic_coverage_holdout_a import lock_candidate
from src.gold.topic_coverage_eval import validate_span
from src.nlp.v5_dev import load_dev_cache,save_lines,save_json,save_csv
from src.nlp.v4_experimental import V4Extractor,replay_v4
from src.nlp.v5_coverage import V5Extractor,predict_paper,canonical_entity_id
from src.nlp.evaluate_dev import score
from src.slm import client

from .topic_coverage import ROOT


def run(root=ROOT):
    root=Path(root);out=root/'outputs/trend/v5/c3_holdout_A'
    lock=lock_candidate(root)
    frozen=json.loads((out/'annotations_frozen_before_predictions.json').read_text('utf8'))
    for name,h in frozen['files_sha256_lf'].items():
        assert hashlib.sha256((out/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==h,name
    inventory=list(csv.DictReader((out/'holdout_inventory_A.csv').open(encoding='utf-8-sig')))
    texts={(r['field_name'],r['paper_id']):r for r in map(json.loads,(out/'texts_A_holdout.jsonl').read_text('utf8').splitlines())}
    annotations=[json.loads(s) for s in (out/'annotations_A_holdout.jsonl').read_text('utf8').splitlines()]
    tracking=[json.loads(s) for s in (out/'review_status_A_holdout.jsonl').read_text('utf8').splitlines()]
    assert len(inventory)==len(tracking)==30 and {r['paper_id'] for r in tracking}=={r['paper_id'] for r in inventory}
    for row in annotations:validate_span(row,{r['paper_id']:r for r in inventory},texts)
    assert all(r['source']=='model_proposal' and r['confirmed_by']==[] and r['complete'] for r in tracking)
    papers=[dict(texts['abstract',r['paper_id']],venue_edition=r['venue_edition']) for r in inventory]
    titles={r['paper_id']:texts['title',r['paper_id']] for r in inventory}
    contexts={p['paper_id']:titles[p['paper_id']]['normalized_text']+'\n'+p['normalized_text'] for p in papers}
    spec,responses,receipts=load_dev_cache(root,'outputs/trend/h7_for_B_2026-12-01.zip',root/'.venv-a4/c3_holdout_A/cache_cvpr30',papers)
    old=V4Extractor(json.loads((root/'config/a_trend_dictionary_v4.json').read_text('utf8')),'blank')
    new=V5Extractor(json.loads((root/'config/a_trend_dictionary_v5.json').read_text('utf8')),'blank')
    _,rr,_=replay_v4(papers,old,lambda p:responses[p['paper_id']],spec['schema'],titles)
    predictions={'v4':list(rr.values()),'v5':[]};audit=[]
    for paper in papers:
        rows,logs=predict_paper(new,titles[paper['paper_id']],paper,client.parse_json(responses[paper['paper_id']],spec['schema']))
        predictions['v5'].extend(rows);audit.extend(dict(paper_id=paper['paper_id'],**r) for r in logs)
    def key(row):
        return row['paper_id'],row['relation_type'],canonical_entity_id(row['entity_id'],contexts[row['paper_id']])
    accepted={key(r) for r in annotations if r['decision']=='accept' and r['entity_id']}
    uncertain={key(r) for r in annotations if r['decision']=='uncertain' and r['entity_id']}
    rejected={key(r) for r in annotations if r['decision']=='reject' and r['entity_id']}
    assert not accepted&uncertain and not accepted&rejected
    metrics={};diagnostics=[];coverage=[]
    for version,rows in predictions.items():
        for row in rows:
            field=row.get('field_name') or ('title' if row['text_version_id']==titles[row['paper_id']]['text_version_id'] else 'abstract')
            row['field_name']=field
            # Legacy v4 intermediate rule rows omit the hash; bind it to the
            # already verified text version before checking exact evidence spans.
            row.setdefault('normalized_text_sha256',texts[field,row['paper_id']]['normalized_text_sha256'])
            validate_span(row,{r['paper_id']:r for r in inventory},texts)
        save_lines(out/f'predictions_{version}_holdout_A.jsonl',rows)
        pred={key(r) for r in rows};pending=pred&uncertain
        def metric(g,p):
            m=score(g,p);m['reference_relations']=m.pop('gold');return m
        metrics[version]=metric(accepted,pred-uncertain)
        metrics[version].update(uncertain_predictions=len(pending),precision_including_uncertain_as_errors=
            len(pred&accepted)/len(pred) if pred else None,
            by_relation={rel:metric({k for k in accepted if k[1]==rel},{k for k in pred-uncertain if k[1]==rel}) for rel in
                ('STUDIES_TASK','USES_METHOD','EVALUATED_ON')})
        by_key={key(r):r for r in rows};reference={key(r):r for r in annotations if r['entity_id']}
        for outcome,keys in [('TP',pred&accepted),('FP',pred-accepted-uncertain),('FN',accepted-pred),('uncertain_prediction',pending)]:
            for k in sorted(keys):
                diagnostics.append(dict(version=version,outcome=outcome,paper_id=k[0],relation_type=k[1],entity_id=k[2],
                    explicit_reference_reject=k in rejected,prediction=by_key.get(k),annotation=reference.get(k)))
        for edition in ('CVPR2024','CVPR2025','CVPR2026'):
            ids={p['paper_id'] for p in papers if p['venue_edition']==edition}
            selected={k for k in pred if k[0] in ids}
            coverage.append(dict(version=version,venue_edition=edition,papers=10,
                with_any_relation=len({k[0] for k in selected}),with_task=len({k[0] for k in selected if k[1]=='STUDIES_TASK'}),
                relations=len(selected),metrics=metric({k for k in accepted if k[0] in ids},{k for k in selected-uncertain})))
    save_lines(out/'comparison_diagnostics_A.jsonl',diagnostics)
    save_lines(out/'cache_receipts_A_holdout.jsonl',receipts)
    save_lines(out/'rule_audit_A_holdout.jsonl',audit)
    save_json(out/'coverage_A_holdout.json',coverage)
    null=[r for r in annotations if r['decision']=='accept' and not r['entity_id']]
    summary=dict(status='A_assisted_holdout_complete',evaluation_profile='practical_v2_single_assisted_review',
        candidate_commit=lock['code_commit'],scored_at=datetime.now(timezone.utc).isoformat(),papers=30,text_records=60,
        reference_kind='single_assisted_holdout_A',official_gold=False,source='model_proposal',
        decisions=dict(Counter(r['decision'] for r in annotations)),reference_scored_relations=len(accepted),
        null_accept_relations=len(null),null_accept_papers=len({r['paper_id'] for r in null}),uncertain_reference_relations=len(uncertain),
        metrics=metrics,coverage=coverage,annotations_unchanged_since_blind_freeze=True,candidate_unchanged=True,
        prediction_evidence_valid={v:len(r) for v,r in predictions.items()},frozen_cache_receipts_valid=len(receipts),
        A_CVPR_holdout_content_opened=True,B_labels_read=False,ICCV_holdout_content_read=False,
        limitations=['Single assisted annotation pass, not human/adjudicated gold or independent double annotation.',
                    'Precision/recall measure agreement against this text-first assisted reference only.',
                    'Uncertain IDs excluded from point scores; conservative precision includes them as errors.',
                    'Null accepts outside the locked dictionary excluded from scored recall, reported separately.',
                    'Thirty balanced-stratum CVPR papers do not represent all 1750 papers or B ICCV results.',
                    'No NLP changes after opening; no full-corpus release or H8/H9/app changes.'])
    save_json(out/'comparison_summary_A.json',summary)
    # Compact readable artifact: all A decisions/evidence, independent of the comparison.
    cards=[]
    for item in inventory:
        pid=item['paper_id'];cards.append('<article><h2>'+item['paper_index']+'. '+html.escape(titles[pid]['normalized_text'])+'</h2>')
        for row in [r for r in annotations if r['paper_id']==pid]:
            label=f"{row['decision']} | {row['entity_type']} | {row['canonical_name']} | {row['entity_id'] or 'null'}"
            cards.append('<h3>'+html.escape(label)+'</h3><blockquote>'+html.escape(row['evidence_text'])+'</blockquote><p>'+html.escape(row['reason'])+'</p>')
        cards.append('</article>')
    (out/'reading_A_decisions.html').write_text('<!doctype html><meta charset="utf-8"><title>A: 30 CVPR hold-out decisions</title><style>body{max-width:1100px;margin:2rem auto;font:16px system-ui}article{border-top:1px solid #aaa}h3{font-size:1rem}blockquote{background:#f4f4f4;padding:1rem}</style><h1>A — 30 CVPR hold-out</h1><p>Single assisted reference; source=model_proposal; no B labels. Reference frozen before predictions. Not human gold.</p>'+''.join(cards),encoding='utf8',newline='\n')
    for name,h in frozen['files_sha256_lf'].items():assert hashlib.sha256((out/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==h
    lock_candidate(root)
    print(json.dumps(dict(papers=30,known_reference=len(accepted),null_accepts=len(null),uncertain=len(uncertain),metrics=metrics),ensure_ascii=False,indent=2))

    return summary


if __name__ == "__main__":
    run()
