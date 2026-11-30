"""Frozen local inference, portable bundles, deterministic sharding and dev device comparison."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import platform
from functools import lru_cache
from pathlib import Path
import subprocess

import spacy
from src.collect.common import REPO_ROOT
from src.slm import client
from .dev_slm import hash_bytes, save, numbered
from .h7_inputs import prepare
from .rules import Extractor

SPEC = "config/a_slm_inference_v1.json"
FREEZE = "config/a_h7_freeze_v1.json"
RUNTIME_PATCH = "config/a_h7_runtime_patch_v1.json"
DICTIONARY = "outputs/trend/pre_h7_review/v3/a_trend_dictionary_v3.draft.json"


def read(path):
    return json.loads(path.read_text("utf8"))


def verify_freeze(root):
    freeze=read(root/FREEZE)
    if freeze["status"]!="frozen": raise ValueError("Postprocessing must be frozen")
    overrides = {}
    if (root/RUNTIME_PATCH).exists():
        patch = read(root/RUNTIME_PATCH)
        if (patch["base_freeze_sha256"] != hash_bytes((root/FREEZE).read_bytes())
                or set(patch["overrides"]) != {"src/nlp/slm_shards.py"}
                or patch["inference_sha256"] != freeze["files"][SPEC]):
            raise ValueError("Runtime patch does not match the frozen protocol")
        overrides = patch["overrides"]
    for name,expected in freeze["files"].items():
        expected = overrides.get(name, expected)
        if hash_bytes((root/name).read_bytes().replace(b"\r\n",b"\n"))!=expected:
            raise ValueError("Frozen file changed: "+name)
    spec=read(root/SPEC)
    if spec["status"]!="frozen" or spec["think"] is not False:
        raise ValueError("Inference protocol is not frozen")
    if hash_bytes((spec["system"]+"\n"+spec["prefix"]).encode())!=spec["prompt_sha256"]:
        raise ValueError("Frozen prompt mismatch")
    if spacy.__version__!=spec["runtime"]["spacy"]:
        raise ValueError("Install the pinned spaCy version before inference")
    return spec,hash_bytes((root/SPEC).read_bytes())


def inventory(root,scope):
    graph=read(root/"config/trend_graph.json")
    papers=[p for e in graph["editions"] for p in prepare(root,e["name"],
        e["h5_dir"]+"/snapshot_manifest.json","dev" if scope=="dev" else "all",
        **({} if scope=="dev" else {"allow_test_inference":True}))]
    expected=25 if scope=="dev" else 1750
    if len(papers)!=expected or len({p["paper_id"] for p in papers})!=expected:
        raise ValueError("Incomplete or duplicate input inventory")
    return sorted(papers,key=lambda p:(p["venue_edition"],p["paper_id"]))


def select(papers,index,count):
    if count<1 or not 0<=index<count:raise ValueError("Invalid shard")
    return [p for edition in sorted({p["venue_edition"] for p in papers})
            for i,p in enumerate(sorted((p for p in papers if p["venue_edition"]==edition),
                                       key=lambda p:p["paper_id"])) if i%count==index]


def bindings(papers):
    return [{k:p[k] for k in ("paper_id","text_version_id","normalized_text_sha256","venue_edition")}
            for p in papers]


def entry_name(pid):
    return hash_bytes(pid.encode())+".json"


def machine(config,machine_id,backend):
    found=client.live_digest(config,config["model"])
    if found!=config["model_digests"][config["model"]]:raise ValueError("Installed model digest differs")
    return dict(machine_id=machine_id,backend_declared=backend,platform=platform.platform(),
        architecture=platform.machine(),python=platform.python_version(),spacy=spacy.__version__,
        ollama_version=client.request(config,"/api/version")["version"],live_model_digest=found,
        hostname=platform.node())


@lru_cache(maxsize=1)
def sentence_extractor():
    return Extractor(dict(version="v3"),"blank")


def validate_entry(folder,row,spec,protocol_hash,paper):
    if row["protocol_sha256"]!=protocol_hash:raise ValueError("Different inference protocol")
    for field in ("paper_id","text_version_id","normalized_text_sha256","venue_edition"):
        if row[field]!=paper[field]:raise ValueError("Cache input mismatch: "+field)
    if hash_bytes((spec["system"]+"\n"+row["prompt"]).encode())!=row["request_sha256"]:
        raise ValueError("Request hash mismatch")
    if row["prompt"]!=spec["prefix"]+numbered(sentence_extractor(),paper["normalized_text"]):
        raise ValueError("Request differs from pinned input text")
    if not row.get("machine") or not row["machine"].get("machine_id"):
        raise ValueError("Missing machine provenance")
    if not row["attempts"]:raise ValueError("Missing inference attempts")
    if row["status"] not in ("ok","failed"):raise ValueError("Unknown inference status")
    if row["machine"].get("live_model_digest")!=spec["model_digest"]:
        raise ValueError("Machine/model provenance mismatch")
    if not 1<=len(row["attempts"])<=2:raise ValueError("Invalid attempt count")
    for i,attempt in enumerate(row["attempts"]):
        path=folder/"cache"/(attempt["cache_key"]+".json")
        raw=path.read_bytes()
        if hash_bytes(raw)!=attempt["sha256"]:raise ValueError("Cache response hash mismatch")
        record=json.loads(raw)
        options=dict(spec["options"])
        cache_key=spec["cache_key_prefix"]+paper["text_version_id"]
        if i:
            options.update({k:spec["retry_policy"][k] for k in ("num_ctx","num_predict")})
            cache_key+=":retry-long"
        key=hash_bytes(json.dumps([cache_key,row["prompt"],spec["model_digest"]],ensure_ascii=False).encode())
        params=dict(schema=spec["schema"],system=spec["system"],options=options,think=False)
        if record["key"]!=key or attempt["cache_key"]!=key or record["params"]!=params:
            raise ValueError("Cache protocol/options mismatch")
        if record["model_digest"]!=spec["model_digest"] or record["model"]!=spec["model"]:
            raise ValueError("Cache model mismatch")
        over=record["done_reason"]=="length" or sum(record["metrics"][k] for k in
                ("prompt_eval_count","eval_count"))>=options["num_ctx"]
        if attempt["valid"]==over:raise ValueError("Incorrect attempt validity")
        if i and row["attempts"][i-1]["valid"]:raise ValueError("Unnecessary retry")
    if len(row["attempts"])>2:raise ValueError("Too many retries")
    if row["status"]=="ok":
        if not row["attempts"][-1]["valid"]:raise ValueError("Truncated final response")
        client.parse_json(record,spec["schema"])
    return record


def run(root,output,scope,index,count,machine_id,backend,limit=None):
    spec,protocol_hash=verify_freeze(root)
    papers=select(inventory(root,scope),index,count)
    output.mkdir(parents=True,exist_ok=True)
    header=dict(version="slm-bundle-v1",scope=scope,shard_index=index,shard_count=count,
                protocol_sha256=protocol_hash,inputs=bindings(papers))
    path=output/"bundle.json"
    if path.exists() and read(path)!=header:raise ValueError("Output belongs to another shard/protocol")
    save(path,header)
    config=dict(client.load_config(root/"config/trend_slm.json"))
    if config["host"] not in ("http://localhost:11434","http://127.0.0.1:11434"):
        raise ValueError("Local Ollama required")
    config.update(model=spec["model"],model_digests={spec["model"]:spec["model_digest"]},
                  **spec["options"],cache_dir=str((output/"cache").resolve()))
    owner_path=output/"machine.json"
    owner=dict(machine_id=machine_id,backend_declared=backend,hostname=platform.node(),platform=platform.platform())
    if owner_path.exists() and read(owner_path)["owner"]!=owner:
        raise ValueError("This output directory belongs to another machine; use a new directory")
    hardware=read(owner_path)["hardware"] if owner_path.exists() else None
    extractor=Extractor(read(root/DICTIONARY),"blank")
    completed=Counter();new=0
    for paper in papers:
        dst=output/"papers"/entry_name(paper["paper_id"])
        if dst.exists():
            row=read(dst);validate_entry(output,row,spec,protocol_hash,paper)
            completed[row["status"]]+=1
            continue
        if limit is not None and new>=limit:break
        if hardware is None:
            hardware=machine(config,machine_id,backend)
            save(owner_path,dict(owner=owner,hardware=hardware))
        else:
            # Check the installed digest even when resuming a machine-owned run.
            if client.live_digest(config,config["model"])!=spec["model_digest"]:
                raise ValueError("Installed model digest differs on resume")
        prompt=spec["prefix"]+numbered(extractor,paper["normalized_text"])
        pending=output/"pending"/entry_name(paper["paper_id"])
        intent=dict(paper_id=paper["paper_id"],request_sha256=hash_bytes(prompt.encode()),
                    machine=hardware,protocol_sha256=protocol_hash)
        if pending.exists() and read(pending)!=intent:raise ValueError("Orphan request provenance mismatch")
        attempts=[];status="failed";error=""
        for retry in (False,True):
            trial=dict(config);key=spec["cache_key_prefix"]+paper["text_version_id"]
            if retry:
                trial.update({k:spec["retry_policy"][k] for k in ("num_ctx","num_predict")})
                key+=":retry-long"
            # A shard must not import another device's raw cache without its provenance sidecar.
            rawkey=hash_bytes(json.dumps([key,prompt,spec["model_digest"]],ensure_ascii=False).encode())
            if (output/"cache"/(rawkey+".json")).exists() and not pending.exists():
                raise ValueError("Raw cache has no machine-owned request receipt")
            save(pending,intent)
            record=client.generate(prompt,key,schema=spec["schema"],system=spec["system"],config=trial)
            rawpath=output/"cache"/(rawkey+".json")
            over=record["done_reason"]=="length" or sum(record["metrics"][k] for k in
                ("prompt_eval_count","eval_count"))>=trial["num_ctx"]
            attempts.append(dict(cache_key=rawkey,sha256=hash_bytes(rawpath.read_bytes()),valid=not over))
            if over:
                error="output_or_context_budget"
                continue
            try: client.parse_json(record,spec["schema"])
            except ValueError:
                error="invalid_schema_or_json";break
            status="ok";error="";break
        row=dict(**bindings([paper])[0],protocol_sha256=protocol_hash,prompt=prompt,
            request_sha256=hash_bytes((spec["system"]+"\n"+prompt).encode()),attempts=attempts,
            status=status,error=error,machine=hardware,
            source_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip(),
            recorded_at=datetime.now(timezone.utc).isoformat())
        save(dst,row);completed[status]+=1;new+=1
        save(output/"progress.json",dict(expected=len(papers),processed=sum(completed.values()),
            counts=dict(completed),scope=scope,shard_index=index,protocol_sha256=protocol_hash))
        print(f"{scope} shard {index}/{count}: {sum(completed.values())}/{len(papers)}, ok={completed['ok']}, failed={completed['failed']}",flush=True)
    result=dict(expected=len(papers),processed=sum(completed.values()),counts=dict(completed),
                scope=scope,shard_index=index,protocol_sha256=protocol_hash)
    save(output/"progress.json",result)
    return result


def merge(root,folders,output):
    spec,protocol_hash=verify_freeze(root)
    all_papers=inventory(root,"all");lookup={p["paper_id"]:p for p in all_papers}
    seen={};rows=[];shards=set()
    for folder in folders:
        header=read(folder/"bundle.json")
        if header["scope"]!="all" or header["protocol_sha256"]!=protocol_hash:
            raise ValueError("Only full-corpus shards with the frozen protocol may be merged")
        shard=(header["shard_index"],header["shard_count"])
        if shard in shards:raise ValueError("Duplicate shard")
        shards.add(shard)
        expected=select(all_papers,*shard)
        if header["inputs"]!=bindings(expected):raise ValueError("Shard inventory mismatch")
        for paper in expected:
            pid=paper["paper_id"]
            if pid in seen:raise ValueError("Overlapping paper shards")
            row=read(folder/"papers"/entry_name(pid))
            validate_entry(folder,row,spec,protocol_hash,paper)
            if row["status"]!="ok":raise ValueError("Unresolved failed paper")
            seen[pid]=folder;rows.append(row)
    if set(seen)!=set(lookup):raise ValueError("Missing papers; merge requires exactly all 1750")
    if output.exists() and any(output.iterdir()):raise ValueError("Merge output must be empty")
    output.mkdir(parents=True,exist_ok=True)
    for row in rows:
        folder=seen[row["paper_id"]]
        save(output/"papers"/entry_name(row["paper_id"]),row)
        for attempt in row["attempts"]:
            path=Path("cache")/(attempt["cache_key"]+".json")
            destination=output/path;destination.parent.mkdir(parents=True,exist_ok=True)
            raw=(folder/path).read_bytes()
            if destination.exists() and destination.read_bytes()!=raw:raise ValueError("Conflicting raw cache")
            destination.write_bytes(raw)
    save(output/"bundle.json",dict(version="slm-bundle-v1",scope="all",protocol_sha256=protocol_hash,
        merged_shards=sorted(shards),inputs=bindings(all_papers)))
    save(output/"merge_summary.json",dict(papers=len(rows),ok=len(rows),failed=0,
         machines=dict(Counter(r["machine"]["machine_id"] for r in rows)),protocol_sha256=protocol_hash))
    return dict(papers=len(rows),machines=dict(Counter(r["machine"]["machine_id"] for r in rows)))


def reference_response(reference, binding, paper, spec):
    """Read A's successful final attempt by A's own manifest, independently of the peer."""
    for field in ("paper_id", "text_version_id", "normalized_text_sha256"):
        if binding[field] != paper[field]:
            raise ValueError("Reference input binding mismatch: " + field)
    prompt = spec["prefix"] + numbered(sentence_extractor(), paper["normalized_text"])
    if binding["prompt_sha256"] != hash_bytes(prompt.encode()):
        raise ValueError("Reference prompt mismatch")
    attempts = binding["attempts"]
    if not 1 <= len(attempts) <= 2 or not attempts[-1]["valid"]:
        raise ValueError("Reference final response is not valid")
    for i, attempt in enumerate(attempts):
        if i and attempts[i-1]["valid"]:
            raise ValueError("Reference has an unnecessary retry")
        options = dict(spec["options"])
        cache_key = spec["cache_key_prefix"] + paper["text_version_id"]
        if i:
            options.update({k: spec["retry_policy"][k] for k in ("num_ctx", "num_predict")})
            cache_key += ":retry-long"
        key = hash_bytes(json.dumps([cache_key, prompt, spec["model_digest"]], ensure_ascii=False).encode())
        raw = (reference / "cache" / (attempt["cache_key"] + ".json")).read_bytes()
        if attempt["cache_key"] != key or hash_bytes(raw) != attempt["cache_sha256"]:
            raise ValueError("Reference response hash/key mismatch")
        record = json.loads(raw)
        if (record["key"] != key or record["model"] != spec["model"]
                or record["model_digest"] != spec["model_digest"]
                or record["params"] != dict(schema=spec["schema"], system=spec["system"],
                                             options=options, think=False)):
            raise ValueError("Reference protocol mismatch")
        invalid = record["done_reason"] == "length" or sum(record["metrics"][k] for k in
                    ("prompt_eval_count", "eval_count")) >= options["num_ctx"]
        if attempt["valid"] == invalid:
            raise ValueError("Reference validity mismatch")
    if binding["cache_key"] != attempts[-1]["cache_key"] or binding["cache_sha256"] != attempts[-1]["cache_sha256"]:
        raise ValueError("Reference final-attempt binding mismatch")
    client.parse_json(record, spec["schema"])
    return record


def compare_dev(root,folder,output):
    """Only dev is decoded for cross-machine comparison; no rule selection here."""
    from .dev_slm import parse_predictions
    from .evaluate_dev import load_dev,predict,ner_key,re_key,score
    from .postprocess_v1 import predict_round1
    spec,h=verify_freeze(root);gold,papers=load_dev(root)
    header=read(folder/"bundle.json")
    if header["scope"]!="dev" or header["shard_count"]!=1 or header["inputs"]!=bindings(sorted(
            papers,key=lambda p:(p["venue_edition"],p["paper_id"]))):
        raise ValueError("Need a complete independent 25-dev run")
    extractor=Extractor(read(root/DICTIONARY),"blank")
    n={};byte_equal=0;changed=0
    reference=root/"outputs/trend/dev_evaluation/slm_v4_qwen3_4b"
    progress=read(reference/"progress.json")
    reference_rows={r["paper_id"]:r for r in progress["papers"]}
    if (progress["completed"]!=25 or len(progress["papers"])!=25
            or set(reference_rows)!={p["paper_id"] for p in papers}):
        raise ValueError("Need the complete 25-paper A reference manifest")
    rows=[]
    for p in papers:
        row=read(folder/"papers"/entry_name(p["paper_id"]));record=validate_entry(folder,row,spec,h,p)
        if row["status"]!="ok":raise ValueError("Failed dev inference")
        a,_,_=parse_predictions(p,client.parse_json(record,spec["schema"]),extractor);n.update(a)
        original=reference_response(reference,reference_rows[p["paper_id"]],p,spec)
        equal=record["response"]==original["response"];byte_equal+=equal;changed+=not equal
        rows.append(dict(paper_id=p["paper_id"],response_equal=equal,machine=row["machine"]))
    nn,rr,_=predict_round1(predict(extractor,papers),n,papers,extractor,technical=False)
    summary=dict(papers=25,response_equal=byte_equal,response_different=changed,
        NER=score({ner_key(r) for r in gold},set(nn)),
        RE=score({re_key(r) for r in gold if r["entity_id"] and r["relation_type"]},set(rr)),
        machine_comparison=rows,policy="Keep machine provenance; do not tune frozen rules on these results")
    save(output,summary)
    return {k:v for k,v in summary.items() if k!="machine_comparison"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    runp=sub.add_parser("run")
    runp.add_argument("--scope",choices=["dev","all"],required=True)
    runp.add_argument("--shard-index",type=int,default=0)
    runp.add_argument("--shard-count",type=int,default=1)
    runp.add_argument("--machine-id",required=True)
    runp.add_argument("--backend",choices=["CUDA","Metal","CPU"],required=True)
    runp.add_argument("--output-dir",type=Path,required=True)
    runp.add_argument("--limit",type=int,help="Smoke run; resume without this flag")
    mergep=sub.add_parser("merge")
    mergep.add_argument("--inputs",nargs="+",type=Path,required=True)
    mergep.add_argument("--output-dir",type=Path,required=True)
    comparep=sub.add_parser("compare-dev")
    comparep.add_argument("--input",type=Path,required=True)
    comparep.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="run":
        result=run(REPO_ROOT,args.output_dir,args.scope,args.shard_index,args.shard_count,
                   args.machine_id,args.backend,args.limit)
    elif args.command=="merge":result=merge(REPO_ROOT,args.inputs,args.output_dir)
    else:result=compare_dev(REPO_ROOT,args.input,args.output)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__": main()
