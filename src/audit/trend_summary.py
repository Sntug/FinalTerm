"""Aggregate precommitted H8 audit forms with explicit adjudication and fixed stratum weights."""
import argparse
from collections import Counter
from datetime import datetime
import json
import math
import subprocess
from pathlib import Path

from src.collect.common import REPO_ROOT, within
from src.clean.text import sha256
from src.nlp.validation import read_manifest
from src.graph.load_neo4j import read_snapshot, content_hash
from .sampling import EDGE_FIELDS, NODE_FIELDS, REVIEW_FIELDS, human_summary
from .trend_forms import ADJ_FIELDS, ADJ_MUTABLE, parse_csv, fingerprint
from .trend_sampling import PROVENANCE, load_config, select_samples, require_lock

POLICY="config/a_trend_audit_summary_v1.json"
NLP={"STUDIES_TASK","USES_METHOD","EVALUATED_ON"}
FINAL={"correct","incorrect","unverifiable"}


def git(root,*args):
    result=subprocess.run(["git",*args],cwd=root,capture_output=True)
    if result.returncode:raise ValueError("Cannot read the requested sample commit or committed file")
    return result.stdout


def wilson(correct,total):
    if not total:return None
    z=1.959963984540054;p=correct/total;den=1+z*z/total
    center=(p+z*z/(2*total))/den
    half=z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return [max(0.0,center-half),min(1.0,center+half)]


def stamp(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:raise ValueError("Review timestamps must have timezone")
    return dt


def baseline(root,folder,revision):
    resolved=git(root,"rev-parse","--verify","--end-of-options",revision+"^{commit}").decode().strip()
    relative=folder.relative_to(root.resolve()).as_posix()
    def committed(path):return git(root,"show",resolved+":"+path)
    policy_raw=within(root,POLICY).read_bytes()
    if committed(POLICY)!=policy_raw:raise ValueError("Aggregation policy differs from the committed policy")
    policy=json.loads(policy_raw)
    for name,expected in policy["aggregation_code_sha256_lf"].items():
        if (sha256(committed(name).replace(b"\r\n",b"\n"))!=expected
                or sha256(within(root,name).read_bytes().replace(b"\r\n",b"\n"))!=expected):
            raise ValueError("Aggregation code changed from the predeclared policy")
    cfgpath=policy["sampling_config"]
    cfgraw=within(root,cfgpath).read_bytes()
    if committed(cfgpath)!=cfgraw or sha256(cfgraw)!=policy["sampling_config_sha256"]:
        raise ValueError("Sampling config changed from the predeclared policy")
    manifest_raw=committed(relative+"/sample_manifest.json")
    if manifest_raw!=(folder/"sample_manifest.json").read_bytes():
        raise ValueError("Sample manifest differs from its committed baseline")
    manifest=json.loads(manifest_raw)
    if manifest["sample_mode"]!="official_after_R1":raise ValueError("Dry-run sample cannot become an official quality result")
    expected_files={"edge_sample.csv","node_sample.csv","edge_adjudication.csv"}
    if set(manifest["files"])!=expected_files:raise ValueError("Unexpected sample file membership")
    base={}
    for name,fields,mutable,status_field in [
        ("edge_sample.csv",EDGE_FIELDS+PROVENANCE,REVIEW_FIELDS,"review_status"),
        ("node_sample.csv",NODE_FIELDS+PROVENANCE,REVIEW_FIELDS,"review_status"),
        ("edge_adjudication.csv",ADJ_FIELDS,ADJ_MUTABLE,"final_status")]:
        raw=committed(relative+"/"+name)
        if sha256(raw)!=manifest["files"][name]:raise ValueError("Committed pristine form hash mismatch")
        rows=parse_csv(raw,fields)
        if any(r[status_field]!="pending_review" or any(r[k] for k in mutable if k!=status_field) for r in rows):
            raise ValueError("Sample commit must contain only pristine ungraded forms")
        current=parse_csv((folder/name).read_bytes(),fields)
        if fingerprint(current,mutable)!=fingerprint(rows,mutable):
            raise ValueError("Audit membership or immutable fields changed: "+name)
        base[name]=rows
    for name,key,mutable in [
        ("edge_sample.csv","edge_form_fingerprint",REVIEW_FIELDS),
        ("node_sample.csv","node_form_fingerprint",REVIEW_FIELDS),
        ("edge_adjudication.csv","adjudication_form_fingerprint",ADJ_MUTABLE)]:
        if fingerprint(base[name],mutable)!=manifest[key]:raise ValueError("Manifest fingerprint mismatch")
    for name,h in manifest["code_sha256_lf"].items():
        if sha256(committed(name).replace(b"\r\n",b"\n"))!=h:
            raise ValueError("Sampling code not bound to sample commit")
        if sha256(within(root,name).read_bytes().replace(b"\r\n",b"\n"))!=h:
            raise ValueError("Sampling code changed after sample selection")
    return resolved,stamp(git(root,"show","-s","--format=%cI",resolved).decode().strip()),manifest,base,policy


def verify(root,folder,revision):
    folder=within(root,str(folder))
    resolved,commit_time,manifest,base,policy=baseline(root,folder,revision)
    cfg,h=load_config(root,policy["sampling_config"])
    if folder!=within(root,cfg["output_dir"]):raise ValueError("Unexpected official audit output directory")
    if (manifest["config"]!=policy["sampling_config"] or manifest["config_declared"]!=cfg
            or manifest["audit_config_sha256"]!=h or manifest["seed"]!=cfg["seed"]
            or manifest["source_manifest"]!=cfg["snapshot_manifest"]):
        raise ValueError("Sample manifest/config/source mismatch")
    graph,data=read_manifest(root,cfg["snapshot_manifest"])
    rawmanifest=within(root,cfg["snapshot_manifest"]).read_bytes()
    _,nodes,edges=read_snapshot(within(root,cfg["snapshot_manifest"]).parent,graph["project_id"])
    graph_hash=content_hash(nodes,edges)
    require_lock(root,cfg,graph,graph_hash)
    if (manifest["snapshot_id"]!=graph["snapshot_id"] or manifest["snapshot_manifest_sha256"]!=sha256(rawmanifest)
            or manifest["graph_content_sha256"]!=graph_hash or manifest["lock_report"]!=cfg["lock_report"]
            or manifest["lock_report_sha256"]!=sha256(within(root,cfg["lock_report"]).read_bytes())):
        raise ValueError("H8 snapshot or lock receipt changed")
    provenance={k:manifest[k] for k in PROVENANCE}
    expected_edges,expected_nodes,counts=select_samples(data,cfg,provenance)
    if (fingerprint(expected_edges)!=manifest["edge_form_fingerprint"]
            or fingerprint(expected_nodes)!=manifest["node_form_fingerprint"]
            or any(manifest[k]!=v for k,v in counts.items())):
        raise ValueError("Committed sample does not match deterministic full-size selection")
    primary=[r for r in expected_edges if r["review_phase"]=="primary"]
    expected_adj=[dict(sample_id=r["sample_id"],edge_id=r["edge_id"]) for r in primary]
    if fingerprint(expected_adj,())!=fingerprint(base["edge_adjudication.csv"],ADJ_MUTABLE):
        raise ValueError("Adjudication membership differs from primary sample")
    current={
        "edges":parse_csv((folder/"edge_sample.csv").read_bytes(),EDGE_FIELDS+PROVENANCE),
        "nodes":parse_csv((folder/"node_sample.csv").read_bytes(),NODE_FIELDS+PROVENANCE),
        "decisions":parse_csv((folder/"edge_adjudication.csv").read_bytes(),ADJ_FIELDS)}
    human_summary(current["edges"],current["nodes"])
    for r in current["edges"]+current["nodes"]:
        if r["review_status"]!="pending_review" and stamp(r["reviewed_at"])<commit_time:
            raise ValueError("Judgment predates pristine sample commit")
    proof=dict(sample_commit=resolved,sample_commit_time=commit_time.isoformat(),
        sample_manifest_sha256=sha256((folder/"sample_manifest.json").read_bytes()),
        config_sha256=h,aggregation_policy_sha256=sha256(within(root,POLICY).read_bytes()),
        snapshot_id=graph["snapshot_id"],graph_content_sha256=graph_hash,
        review_input_sha256={name:sha256((folder/name).read_bytes()) for name in manifest["files"]},
        integrity_passed=True)
    return manifest,current,proof,commit_time


def aggregate(edge_rows,node_rows,decisions,strata,commit_time=None):
    human=human_summary(edge_rows,node_rows)
    if not human["human_audit_complete"]:raise ValueError("All primary/cross/node rows must be graded before final aggregation")
    primary={r["edge_id"]:r for r in edge_rows if r["review_phase"]=="primary"}
    if len(primary)!=sum(r["review_phase"]=="primary" for r in edge_rows):raise ValueError("Duplicate primary edge")
    cross={r["edge_id"]:r for r in edge_rows if r["review_phase"]=="cross"}
    if len(cross)!=sum(r["review_phase"]=="cross" for r in edge_rows):raise ValueError("Duplicate cross edge")
    decision_index={r["edge_id"]:r for r in decisions}
    if len(decision_index)!=len(decisions) or set(decision_index)!=set(primary):
        raise ValueError("One adjudication slot is required for every primary edge")
    ledger=[]
    for edge_id,row in primary.items():
        second=cross.get(edge_id);decision=decision_index[edge_id]
        if decision["sample_id"]!=row["sample_id"]:raise ValueError("Wrong adjudication sample ID")
        label=row["review_status"];source="primary"
        if decision["final_status"]=="pending_review":
            if any(decision[k] for k in ADJ_MUTABLE if k!="final_status"):
                raise ValueError("Pending adjudication must not contain a decision")
            if second and second["review_status"]!=label:
                raise ValueError("Unresolved cross-review disagreement: "+edge_id)
        else:
            if decision["final_status"] not in FINAL or decision["confirmed_by"]!="A|B":
                raise ValueError("Final adjudication requires a valid label and A|B confirmation")
            if not decision["resolution_notes"].strip() or not decision["adjudicator"].strip():
                raise ValueError("Adjudication needs reason and named adjudicator")
            time=stamp(decision["reviewed_at"])
            lower=max([stamp(row["reviewed_at"])]+([stamp(second["reviewed_at"])] if second else [])
                      +([commit_time] if commit_time else []))
            if time<lower:raise ValueError("Adjudication predates its judgments/sample commit")
            label=decision["final_status"];source="adjudicated"
        ledger.append(dict(edge_id=edge_id,type=row["type"],final_status=label,label_source=source))
    types={}
    for typ,info in sorted(strata.items()):
        group=[r for r in ledger if r["type"]==typ];n=len(group);correct=sum(r["final_status"]=="correct" for r in group)
        if n!=info["sampled"] or (info["population"] and not n):raise ValueError("Incomplete stratum")
        types[typ]=dict(N_t=info["population"],n_t=n,correct=correct,
            incorrect=sum(r["final_status"]=="incorrect" for r in group),
            unverifiable=sum(r["final_status"]=="unverifiable" for r in group),
            precision=correct/n if n else None,wilson95=wilson(correct,n),census=n==info["population"])
    def weighted(labels):
        population=sum(types[t]["N_t"] for t in labels)
        return sum(types[t]["N_t"]*types[t]["precision"] for t in labels if types[t]["N_t"])/population if population else None
    if {r["type"] for r in primary.values()}-set(types):
        raise ValueError("Unknown audited relation")
    graph=weighted(types);nlp=weighted(set(types)&NLP)
    return dict(status="complete_after_adjudication",P_graph=graph,P_NLP=nlp,by_type=types,
        aggregate_ci95=None,interval_policy="Wilson 95% per type only; no aggregate 95% claim",
        graph_point_estimate_exceeds_90=graph>.9 if graph is not None else None,
        primary_unique_edges=len(primary),cross_review_rows=len(cross),
        cross_disagreements_resolved=len(human["cross_disagreements"]),final_edge_labels=ledger,
        node_identity_audit=human["nodes"],
        denominator_policy="Primary edges counted once; unverifiable counts as not correct; cross only for reconciliation")


def run(root,folder,revision,check_only=False):
    manifest,rows,proof,commit_time=verify(root,folder,revision)
    folder=within(root,str(folder))
    if check_only:
        result=dict(status="integrity_verified_not_a_quality_score",**proof)
        target=folder/"integrity_check.json"
    else:
        result=dict(**aggregate(rows["edges"],rows["nodes"],rows["decisions"],manifest["edge_strata"],commit_time),**proof)
        target=folder/"summary_v1.json"
    target.write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode("utf8"))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-dir",default="outputs/trend/quality/h8_audit_v1")
    parser.add_argument("--sample-commit",required=True)
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    try:
        result=run(REPO_ROOT,args.sample_dir,args.sample_commit,args.check_only)
    except (OSError,ValueError,KeyError) as exc:parser.exit(1,"ERROR: "+str(exc)+"\n")
    print(json.dumps({k:result[k] for k in ("status","sample_commit")},ensure_ascii=False))
