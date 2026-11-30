"""Reproducible H8 audit forms; official sampling requires a locked H8 receipt."""
import argparse
from collections import Counter
import json
from pathlib import Path

from src.collect.common import REPO_ROOT, within
from src.collect.contract import contract
from src.clean.text import sha256, identifier
from src.nlp.validation import read_manifest
from src.graph.load_neo4j import read_snapshot, content_hash
from .sampling import EDGE_FIELDS, NODE_FIELDS, csv_bytes, pending, rank, form_fingerprint

from .trend_forms import ADJ_FIELDS, ADJ_MUTABLE, fingerprint

CONFIG="config/a_trend_audit_v1.json"
PROVENANCE=["snapshot_id","snapshot_manifest_sha256","graph_content_sha256","audit_config_sha256","sample_mode"]


def load_config(root, path):
    raw=within(root,str(path)).read_bytes()
    cfg=json.loads(raw)
    required={"version","seed","edge_samples_by_type","node_samples_by_label","cross_reviews_per_person",
              "snapshot_manifest","lock_report","output_dir"}
    if set(cfg)!=required or cfg["version"]!="trend-audit-v1":
        raise ValueError("Unexpected audit config")
    types={r["type"] for r in contract()["relations"]}
    if set(cfg["edge_samples_by_type"])!=types or set(cfg["node_samples_by_label"])!={"Author","Institution"}:
        raise ValueError("Declare all ten edge strata and the two node strata")
    sizes=[*cfg["edge_samples_by_type"].values(),*cfg["node_samples_by_label"].values()]
    if type(cfg["seed"]) is not int or any(type(v) is not int or v<1 for v in sizes):
        raise ValueError("Fixed integer seed and positive sample counts required")
    if type(cfg["cross_reviews_per_person"]) is not int or cfg["cross_reviews_per_person"]<1:
        raise ValueError("Positive cross sample count required")
    return cfg,sha256(raw)


def select_samples(data, cfg, provenance):
    nodes={n["id"]:n for n in data["nodes.csv"]}
    evidence={e["evidence_id"]:e for e in data["evidence.jsonl"]}
    seed=cfg["seed"];counts=Counter();edge_rows=[];strata={}
    for typ,requested in sorted(cfg["edge_samples_by_type"].items()):
        population=[e for e in data["edges.csv"] if e["type"]==typ]
        if any(e["validation_status"]!="accepted" for e in population):
            raise ValueError("Audit population must contain only accepted graph edges")
        selected=sorted(population,key=lambda e:(rank(seed,e["edge_id"]),e["edge_id"]))[:requested]
        strata[typ]=dict(population=len(population),requested=requested,sampled=len(selected))
        for edge in selected:
            reviewer=min(("A","B"),key=lambda owner:(counts[owner],owner));counts[reviewer]+=1
            ids=edge["evidence_ids"]
            if any(i not in evidence for i in ids):raise ValueError("Missing edge evidence")
            row=dict(sample_id=identifier("trend-audit",provenance["snapshot_id"],edge["edge_id"],"primary",str(seed)),
                edge_id=edge["edge_id"],type=typ,src=edge["src"],dst=edge["dst"],
                src_name=nodes[edge["src"]]["name"],dst_name=nodes[edge["dst"]]["name"],
                weight=edge["weight"],paper_ids=edge["paper_ids"],owner=edge["owner"],
                rule_owner=edge["owner"],assigned_reviewer=reviewer,review_phase="primary",
                evidence_ids=ids,evidence_json=[evidence[i] for i in sorted(ids,key=lambda i:rank(seed,i))[:3]],
                evidence_context_note="Up to 3 records shown. All IDs retained; use the bound H8 evidence.jsonl for the complete source.",
                automatic_issue_ids=[],**provenance,**pending())
            edge_rows.append(row)
    for primary_owner in ("A","B"):
        pool=[r for r in edge_rows if r["review_phase"]=="primary" and r["assigned_reviewer"]==primary_owner]
        chosen=[]
        for typ in sorted(strata):
            group=sorted((r for r in pool if r["type"]==typ),key=lambda r:rank(seed,"cross"+r["edge_id"]))
            if group and len(chosen)<cfg["cross_reviews_per_person"]:chosen.append(group[0])
        rest=sorted((r for r in pool if r not in chosen),key=lambda r:rank(seed,"cross"+r["edge_id"]))
        chosen+=rest[:max(0,cfg["cross_reviews_per_person"]-len(chosen))]
        for r in chosen:
            reviewer="B" if primary_owner=="A" else "A"
            edge_rows.append(dict(r,sample_id=identifier("trend-audit",provenance["snapshot_id"],r["edge_id"],"cross",reviewer,str(seed)),
                                  assigned_reviewer=reviewer,review_phase="cross",**pending()))
    paper_ids={};ev_ids={}
    for edge in data["edges.csv"]:
        for n in (edge["src"],edge["dst"]):
            paper_ids.setdefault(n,set()).update(edge["paper_ids"])
            ev_ids.setdefault(n,set()).update(edge["evidence_ids"])
    node_rows=[];node_strata={}
    for label,requested in sorted(cfg["node_samples_by_label"].items()):
        population=[n for n in nodes.values() if n["label"]==label]
        selected=sorted(population,key=lambda n:(rank(seed,"node"+n["id"]),n["id"]))[:requested]
        node_strata[label]=dict(population=len(population),requested=requested,sampled=len(selected))
        for node in selected:
            ids=sorted(ev_ids.get(node["id"],set()),key=lambda i:rank(seed,i))
            node_rows.append(dict(sample_id=identifier("trend-audit-node",provenance["snapshot_id"],node["id"],str(seed)),
                node_id=node["id"],label=label,name=node["name"],owner=node["owner"],
                properties_json=node["properties_json"],source_record_ids=node["source_record_ids"],
                paper_ids=sorted(paper_ids.get(node["id"],set())),
                selection_reasons=["seeded_random_within_label_not_risk_selected"],automatic_issue_ids=[],
                assigned_reviewer="A" if len(node_rows)%2==0 else "B",
                evidence_json=[evidence[i] for i in ids[:5] if i in evidence],**provenance,**pending()))
    return edge_rows,node_rows,dict(edge_strata=strata,node_strata=node_strata,
        primary_edges=sum(counts.values()),cross_rows=sum(r["review_phase"]=="cross" for r in edge_rows),
        primary_by_reviewer=dict(counts),nodes=len(node_rows))


def require_lock(root, cfg, manifest, graph_hash):
    report=json.loads(within(root,cfg["lock_report"]).read_text("utf8"))
    if (report.get("locked") is not True or report.get("mode")!="lock"
            or manifest.get("h7",{}).get("fixture") is not False
            or report.get("h7",{}).get("fixture") is not False):
        raise ValueError("R1 is not locked with real H7; only dry-run sampling is allowed")
    if report["snapshot_id"]!=manifest["snapshot_id"] or report["content_sha256"]!=graph_hash:
        raise ValueError("H8 lock receipt differs from sampled graph")
    conditions=report.get("conditions",{})
    if set(conditions)!={"contract","double_load","recount"} or not all(v.get("passed") is True for v in conditions.values()):
        raise ValueError("H8 contract/double-load/recount conditions must all pass")


def run(root, config=CONFIG, *, dry_run=False, snapshot_manifest=None, output_dir=None):
    cfg,config_hash=load_config(root,config)
    if not dry_run and (snapshot_manifest is not None or output_dir is not None):
        raise ValueError("Official source/output must be the predeclared config paths")
    snapshot=str(snapshot_manifest or cfg["snapshot_manifest"])
    out=within(root,str(output_dir or cfg["output_dir"]))
    if not out.is_relative_to((root/"outputs").resolve()):
        raise ValueError("Audit output must be inside outputs")
    if dry_run and out==within(root,cfg["output_dir"]):
        raise ValueError("Dry run must have a separate output directory")
    if out.exists() and any(out.iterdir()):
        raise ValueError("Never overwrite audit forms; use a new output directory")
    manifest,data=read_manifest(root,snapshot)
    if manifest.get("graph_ready") is not True or manifest.get("project_id")!="mxh_cv_trend":
        raise ValueError("Expected a ready mxh_cv_trend graph")
    _,nodes,edges=read_snapshot(within(root,snapshot).parent,manifest["project_id"])
    graph_hash=content_hash(nodes,edges)
    if not dry_run:require_lock(root,cfg,manifest,graph_hash)
    provenance=dict(snapshot_id=manifest["snapshot_id"],
        snapshot_manifest_sha256=sha256(within(root,snapshot).read_bytes()),
        graph_content_sha256=graph_hash,audit_config_sha256=config_hash,
        sample_mode="dry_run_not_for_quality_claims" if dry_run else "official_after_R1")
    e,n,counts=select_samples(data,cfg,provenance)
    adjudication=[dict(sample_id=r["sample_id"],edge_id=r["edge_id"],final_status="pending_review",
                      resolution_notes="",adjudicator="",reviewed_at="",confirmed_by="")
                  for r in e if r["review_phase"]=="primary"]
    payloads={"edge_sample.csv":csv_bytes(EDGE_FIELDS+PROVENANCE,e),
              "node_sample.csv":csv_bytes(NODE_FIELDS+PROVENANCE,n),
              "edge_adjudication.csv":csv_bytes(ADJ_FIELDS,adjudication)}
    sample_manifest=dict(version="trend-audit-v1",**provenance,seed=cfg["seed"],
        source_manifest=snapshot,
        code_sha256_lf={name:sha256((root/name).read_bytes().replace(b"\r\n",b"\n"))
                        for name in ("src/audit/trend_sampling.py","src/audit/sampling.py","src/audit/trend_forms.py")},
        lock_report=None if dry_run else cfg["lock_report"],
        lock_report_sha256=None if dry_run else sha256(within(root,cfg["lock_report"]).read_bytes()),
        config=config,config_declared=cfg,**counts,
        primary_population="all edges in the bound H8; stratum weights are population edge counts, not edge.weight",
        node_population="Author and Institution only; no claim for all node labels",
        review_complete=False,edge_form_fingerprint=form_fingerprint(e),node_form_fingerprint=form_fingerprint(n),
        adjudication_form_fingerprint=fingerprint(adjudication,ADJ_MUTABLE),
        files={k:sha256(v) for k,v in payloads.items()})
    payloads["sample_manifest.json"]=(json.dumps(sample_manifest,ensure_ascii=False,indent=2)+"\n").encode("utf8")
    out.mkdir(parents=True,exist_ok=True)
    for name,body in payloads.items():(out/name).write_bytes(body)
    return sample_manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default=CONFIG)
    parser.add_argument("--dry-run",action="store_true")
    parser.add_argument("--snapshot-manifest")
    parser.add_argument("--output-dir")
    args=parser.parse_args()
    try:
        result=run(REPO_ROOT,args.config,dry_run=args.dry_run,
                   snapshot_manifest=args.snapshot_manifest,output_dir=args.output_dir)
    except (OSError,ValueError,KeyError) as exc:
        parser.exit(1,"ERROR: "+str(exc)+"\n")
    print(json.dumps({k:result[k] for k in ("sample_mode","snapshot_id","primary_edges","cross_rows","nodes")},ensure_ascii=False))
