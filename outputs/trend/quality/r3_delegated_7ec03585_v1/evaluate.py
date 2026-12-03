"""R5 on pinned real data under the user's explicit final-R3 review delegation.
The locked official A/B gate is unchanged. This route never creates B confirmations.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from src.gold import r5
from src.gold import r5_metrics as m
from src.audit import trend_summary as ts
from src.audit.sampling import human_summary
from src.audit.trend_forms import ADJ_MUTABLE

SCOPE='user_authorized_assisted_audit'
WHO='assistant_under_A_authorization'
KING='edge:bee1e2616410293aad44537442aa82c63d1c72353782d96f7fd38a62322ecaed'
SAMPLE='trend-audit:3bcdd6eca5d64a383cf762504881e5ce7fae41d2a56531aa8f097d1e34ca6eca'

def need(ok,message):
    if not ok: raise ValueError(message)

def gate(root,receipt,config):
    need(receipt.get('version')=='r5-delegated-receipt-v1' and receipt.get('scope')==SCOPE and receipt.get('synthetic') is False,'Wrong delegated receipt scope')
    need(receipt.get('bindings')==config['bindings'],'Locked bindings differ')
    authority=json.loads(r5.read_bound(root,receipt['authorization']))
    need(authority.get('delegates_final_R3_review_to_assistant') is True and authority.get('waives_new_B_final_confirmation') is True,'Explicit user delegation is required')
    need(authority.get('does_not_claim_B_confirmation') is True and authority.get('quote')=='Bạn tự check lại rồi xác nhận là được, không cần qua B, làm tiếp công việc tiếp theo để phục vụ chạy R5','Delegation evidence differs')
    policy=json.loads(r5.read_bound(root,receipt['policy']))
    need(policy['scope']==SCOPE and policy['declared_before_prediction_reads'] is True and policy['strict_official_AB_gate_accepted'] is False,'Wrong exception policy')
    r5.read_bound(root,policy['source_evaluation_config'])
    r5.read_bound(root,policy['source_sampling_policy'])
    prior=json.loads(r5.read_bound(root,receipt['prior_R4_receipt']))
    need(receipt['independent']==prior['independent'] and receipt['adjudication']==prior['adjudication'],'R4 declarations must be preserved exactly')
    need(set(receipt['independent'])=={'A','B'},'Both original R4 passes required')
    paths=[]
    for actor,info in receipt['independent'].items():
        need(info['completed'] is True and info['confirmed'] is True and info['origin']=='manual_independent' and bool(info['name'].strip()),'Original R4 completion/confirmation missing: '+actor)
        m.stamp(info['sealed_at'])
        for k in ('annotations','tracking'):
            r5.require_ref(info[k]);paths.append(info[k]['path'])
    final=receipt['adjudication']
    need(final['status']=='complete','R4 reconciliation incomplete')
    r5.confirmations(final['confirmations'],final['completed_at'])
    need(all(m.stamp(i['sealed_at'])<=m.stamp(final['completed_at']) for i in receipt['independent'].values()),'R4 seal order differs')
    for k in ('annotations','tracking','log'):
        r5.require_ref(final[k]);paths.append(final[k]['path'])
    need(len(paths)==len(set(paths)),'R4 original and final paths overlap')
    audit=receipt['audit']
    need(audit['status']=='complete_under_user_delegation' and audit['B_final_confirmation_received'] is False,'Do not assert a new B final confirmation')
    need(audit['strict_official_AB_complete'] is False,'Delegated review cannot assert official A/B completion')
    need(set(audit['forms'])=={'edge_sample.csv','node_sample.csv','edge_adjudication.csv'},'Three canonical forms required')
    for n,ref in audit['forms'].items():
        r5.require_ref(ref);need(ref['path']==config['audit_dir']+'/'+n,'Audit path differs')
    need(audit['sample_manifest_sha256']==config['sample_manifest']['sha256'],'Sample manifest binding differs')
    reviewer=audit['review_confirmation']
    need(reviewer['kind']=='assistant' and reviewer['confirmed_by']==WHO and bool(reviewer['name'].strip()),'Actual assistant reviewer required')
    need(m.stamp(reviewer['at'])>=m.stamp(audit['completed_at']),'Review confirmation predates completion')
    envelope=json.loads(r5.read_bound(root,audit['decision_overlay']))
    need(envelope['reviewer_kind']=='assistant' and envelope['B_final_confirmation_received'] is False and envelope['canonical_AB_slot_modified'] is False,'Do not masquerade as A/B adjudication')
    d=envelope['decision']
    need(d['edge_id']==KING and d['sample_id']==SAMPLE and d['final_status']=='unverifiable' and d['confirmed_by']==WHO,'Only the declared Kingsoft decision is authorized')
    need(m.stamp(authority['recorded_at'])<=m.stamp(d['reviewed_at'])<=m.stamp(audit['completed_at']),'Delegation/decision/completion order differs')
    for ref in receipt['code_sha256_lf']:
        r5.read_bound(root,ref,normalize=True)
    return [d]

def audit_delegated(edges,nodes,slots,strata,overlays,commit_time=None):
    """Same frozen metric definitions; separate, honestly attributed decision provenance."""
    human=human_summary(edges,nodes)
    need(human['human_audit_complete'],'All primary/cross/node rows must be graded')
    primary={r['edge_id']:r for r in edges if r['review_phase']=='primary'}
    cross={r['edge_id']:r for r in edges if r['review_phase']=='cross'}
    need(len(primary)==sum(r['review_phase']=='primary' for r in edges) and len(cross)==sum(r['review_phase']=='cross' for r in edges),'Duplicate primary/cross edge')
    index={r['edge_id']:r for r in slots}
    need(len(index)==len(slots) and set(index)==set(primary),'One canonical slot per primary required')
    decisions={d['edge_id']:d for d in overlays}
    need(len(decisions)==len(overlays) and not(set(decisions)-set(primary)),'Duplicate or foreign overlay')
    ledger=[]
    for eid,row in primary.items():
        slot=index[eid]; second=cross.get(eid)
        need(slot['sample_id']==row['sample_id'],'Canonical slot/sample mismatch')
        need(slot['final_status']=='pending_review' and not any(slot[k] for k in ADJ_MUTABLE if k!='final_status'),'Never replace an already finalized canonical decision')
        label=row['review_status'];source='primary'
        if eid in decisions:
            d=decisions[eid]
            need(d['sample_id']==row['sample_id'] and d['final_status'] in ts.FINAL,'Overlay sample/status differs')
            need(d['confirmed_by']==WHO and bool(d['adjudicator'].strip()) and bool(d['resolution_notes'].strip()),'Truthful delegated attribution and reason required')
            lower=max([m.stamp(row['reviewed_at'])]+([m.stamp(second['reviewed_at'])] if second else [])+([commit_time] if commit_time else []))
            need(m.stamp(d['reviewed_at'])>=lower,'Decision predates sample or grades')
            label=d['final_status'];source='user_delegated_assistant_overlay'
        elif second:
            need(second['review_status']==label,'Unresolved cross-review disagreement: '+eid)
        ledger.append(dict(edge_id=eid,type=row['type'],final_status=label,label_source=source))
    need(not ({r['type'] for r in primary.values()}-set(strata)),'Unknown relation stratum')
    types={}
    for typ,info in sorted(strata.items()):
        group=[r for r in ledger if r['type']==typ];n=len(group);correct=sum(r['final_status']=='correct' for r in group)
        need(n==info['sampled'] and not(info['population'] and not n),'Incomplete stratum')
        types[typ]=dict(N_t=info['population'],n_t=n,correct=correct,incorrect=sum(r['final_status']=='incorrect' for r in group),unverifiable=sum(r['final_status']=='unverifiable' for r in group),precision=correct/n if n else None,wilson95=ts.wilson(correct,n),census=n==info['population'])
    def weighted(labels):
        population=sum(types[t]['N_t'] for t in labels)
        return sum(types[t]['N_t']*types[t]['precision'] for t in labels if types[t]['N_t'])/population if population else None
    result=dict(status='complete_under_user_delegation',P_graph=weighted(types),P_NLP=weighted(set(types)&ts.NLP),by_type=types,aggregate_ci95=None,interval_policy='Wilson 95% per type only; no aggregate 95% claim',primary_unique_edges=len(primary),cross_review_rows=len(cross),cross_disagreements_resolved=len(human['cross_disagreements']),final_edge_labels=ledger,node_identity_audit=human['nodes'],denominator_policy='Primary edges counted once; unverifiable counts as not correct; cross only for reconciliation',strict_official_AB_complete=False)
    result['graph_point_estimate_exceeds_90']=result['P_graph']>.9 if result['P_graph'] is not None else None
    result['node_identity_by_type']={}
    for typ in ('Author','Institution'):
        group=[r for r in nodes if r['label']==typ];counts=Counter(r['review_status'] for r in group)
        result['node_identity_by_type'][typ]=dict(sampled=len(group),correct=counts['correct'],incorrect=counts['incorrect'],unverifiable=counts['unverifiable'],precision=counts['correct']/len(group) if group else None,wilson95=ts.wilson(counts['correct'],len(group)))
    result['node_scope']='Identity audit of sampled Author/Institution only, not all graph node labels'
    return result

def run(root,receipt_path,output):
    raw=(root/receipt_path).read_bytes();receipt=json.loads(raw)
    config=json.loads((root/r5.CONFIG).read_bytes())
    overlays=gate(root,receipt,config)  # Before test sources or H7 prediction reads.
    for ref in receipt['audit']['forms'].values():r5.read_bound(root,ref)
    r5.read_bound(root,config['sample_manifest'])
    manifest,rows,proof,commit_time=ts.verify(root,config['audit_dir'],config['sample_commit'])
    need(proof['review_input_sha256']=={n:ref['sha256'] for n,ref in receipt['audit']['forms'].items()},'Forms changed after receipt')
    need(all(m.stamp(r['reviewed_at'])<=m.stamp(receipt['audit']['completed_at']) for r in rows['edges']+rows['nodes']),'Completion predates grade')
    # Validate the overlay/entire audit and all R4 sources before loading predictions.
    audit=audit_delegated(rows['edges'],rows['nodes'],rows['decisions'],manifest['edge_strata'],overlays,commit_time)
    papers,dictionary,h7=r5.load_sources(root,config)
    entities=r5.entities_of(dictionary)
    gold,passes,reconciliation=r5.load_gold(root,receipt,papers,entities)
    proof.update(receipt_file_sha256=m.sha(raw),config_file_sha256=m.sha((root/r5.CONFIG).read_bytes()),sources=config['sources'],baseline_code=config['baseline_code'],receipt=receipt,process_exception='User explicitly delegated final R3 review to the assistant and waived a new B final confirmation; no B confirmation was synthesized.',strict_official_AB_gate_accepted=False,R4_provenance_limits='Original A assisted-label overlap, B prior model draft and reported independent reannotation remain in the sealed R4 evidence. Independence is self-attested, not tool-certified.',heldout_access_history='outputs/trend/quality/r3_merge_6031268d_v2/latent_access_history.json')
    # All declared delegated and technical gates passed; no policy/label changes after this line.
    chosen=r5.load_h7(root,h7,papers)
    r5.validate_predictions(*chosen,papers,entities)
    baseline=r5.baseline(dictionary,papers,config['spacy_version'])
    report=r5.build_report(gold,passes,{'T1_v3':baseline,'H7_frozen':chosen},papers,entities,audit,reconciliation,SCOPE,proof)
    report.update(actual_project_scored=True,project_quality_claim=False,strict_official_AB_complete=False,review_mode='user_authorized_assisted_final_R3_review',model_calls=0)
    report['metric_policy']['process_exception']='R3 final joint human confirmation waived by user; metric definitions and data bindings unchanged.'
    report['provenance']['tool_sha256_lf']={ref['path']:ref['sha256'] for ref in receipt['code_sha256_lf']}
    r5.publish(root,output,report)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--receipt',required=True);p.add_argument('--out',required=True);args=p.parse_args()
    report=run(Path.cwd().resolve(),args.receipt,args.out)
    print(json.dumps(dict(scope=report['scope'],actual_project_scored=report['actual_project_scored'],strict_official_AB_complete=False,model_calls=0,papers=report['papers'],output=args.out),ensure_ascii=False))
