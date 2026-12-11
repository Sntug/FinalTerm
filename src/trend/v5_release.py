"""V5-only integration of sealed H7/H8/H9, preserving v4 code and artifacts.

Same H10 statistics/leader algorithms; missing legacy H7 summary pins are
supplied by an explicit hash-bound v5 config. No model calls or SNA reruns.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from src.clean.text import canonical_json, sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.collect.contract import contract, load_records
from src.graph.load_neo4j import content_hash, read_snapshot
from . import inputs, pipeline, query_check, leaders
from .inputs import manifest_bundle, checked_json, validate_receipt, selection_check, RELATIONS

CONFIG = 'config/trend_metrics_v5.json'
QUERY = 'config/a_trend_queries_v5.json'
LEADERS = 'config/a_topic_leaders_v5.json'
CODE = 'src/trend/v5_release.py'
FOLDER = 'outputs/trend/v5/metrics'
PROVENANCE = {'config/a_slm_inference_v1.json': 'inference_sha256',
              'config/a_h7_freeze_v1.json': 'freeze_sha256',
              'config/a_h7_runtime_patch_v1.json': 'runtime_patch_sha256'}


def verify_provenance(root, cfg, summary, sources):
    for path, key in PROVENANCE.items():
        expected = cfg['provenance_pins'][path]
        if key in summary and summary[key] != expected:
            raise ValueError('H7 summary conflicts with explicit v5 protocol pin: ' + key)
        checked_json(root, path, sources, expected)


def combined_quality(A, B):
    a, b = A['metrics']['v5'], B['precision']['overall']
    correct, wrong = a['tp'] + b['correct'], a['fp'] + b['wrong']
    uncertain = a['uncertain_predictions'] + b['uncertain']
    total = correct + wrong + uncertain
    return dict(papers=50, correct=correct, wrong=wrong, uncertain=uncertain, total_predicted=total,
        precision_conservative=correct / total, precision_excluding_uncertain=correct / (correct + wrong),
        target_90_conservative_met=correct / total >= .9, official_gold=False,
        reference_kind='A_assisted_and_B_single_annotation_holdout',
        limitations=['Point agreement on 46 predictions in 50 selected papers; not full-corpus accuracy.',
                     'Conservative score counts both uncertain predictions as errors.',
                     'No post-holdout NLP tuning. Small-world remains insufficient evidence.'])


def write_json(root, path, value):
    publish({within(root, path): json_bytes(value)})


def prepare_h10a_config(root):
    cfg = json.loads((root / 'config/trend_metrics_v4.json').read_text('utf8'))
    cfg['materialization_note'] = 'Same SPEC thresholds; sealed v5 title/abstract NLP and H8. Single-annotation holdout conservative precision 40/46 (87.0%), not a 90% quality claim.'
    cfg['snapshot_manifest'] = 'data/processed/mxh_cv_trend_v5/graph/snapshot_manifest.json'
    cfg['lock_report'] = 'outputs/trend/v5/snapshot_check.json'
    cfg['h7_manifest'] = 'data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json'
    for key in ('snapshot_manifest', 'lock_report', 'h7_manifest'):
        cfg[key + '_sha256'] = sha256((root / cfg[key]).read_bytes())
    report = json.loads((root / cfg['lock_report']).read_text('utf8'))
    cfg.update(snapshot_id=report['snapshot_id'], content_sha256=report['content_sha256'], output_dir=FOLDER,
               candidate_commit='fb00a3f15956f52e50769efe34f25a8213ffe73f',
               provenance_pins={p: sha256((root / p).read_bytes()) for p in PROVENANCE})
    write_json(root, CONFIG, cfg)
    return cfg


def seal_h9(root, cfg):
    folder = root / 'outputs/trend/v5/sna'
    summary = json.loads((folder / 'summary.json').read_text('utf8'))
    snap = summary['snapshot']
    if (snap['snapshot_id'], snap['content_hash'], snap['project_id']) != (
            cfg['snapshot_id'], cfg['content_sha256'], cfg['project_id']):
        raise ValueError('H9 CSV outputs do not match v5 H8')
    entries = []
    for name in sorted(leaders.H9_FILES):
        body = (folder / name).read_bytes()
        item = dict(path=name, bytes=len(body), sha256=sha256(body))
        if name.endswith('.csv'):
            item['record_count'] = len(leaders.table(body))
        entries.append(item)
    meta = dict(version='h9-v5-sealed-csv-binding-1', project_id=cfg['project_id'], snapshot_id=cfg['snapshot_id'],
        content_sha256=cfg['content_sha256'], files=entries,
        code_commit=subprocess.check_output(['git', 'rev-parse', 'aa6a843'], cwd=root, text=True).strip(),
        validation_profile='existing_B_outputs_byte_binding_and_group_recount',
        runtime_benchmark_performed=False, SNA_recomputed_by_A=False)
    write_json(root, 'outputs/trend/v5/sna/manifest.json', meta)
    return meta


def prepare_queries(root):
    cfg = json.loads((root / 'config/a_trend_queries_v4.json').read_text('utf8'))
    cfg.update(metrics_config=CONFIG, metrics_config_sha256=sha256((root / CONFIG).read_bytes()),
        metrics_manifest=FOLDER + '/metrics_manifest.json',
        metrics_manifest_sha256=sha256((root / FOLDER / 'metrics_manifest.json').read_bytes()),
        output_dir='outputs/trend/v5/h11_a', limit_note='Same H11 bounds, bound to sealed v5 H8/H10a.')
    write_json(root, QUERY, cfg)
    cfg = json.loads((root / 'config/a_topic_leaders_v4.json').read_text('utf8'))
    cfg.update(query_config=QUERY, query_config_sha256=sha256((root / QUERY).read_bytes()),
        h9_manifest='outputs/trend/v5/sna/manifest.json',
        h9_manifest_sha256=sha256((root / 'outputs/trend/v5/sna/manifest.json').read_bytes()), output_dir=FOLDER)
    write_json(root, LEADERS, cfg)


def patched_inputs():
    return patch.multiple(pipeline, load_inputs=load_v5_inputs,
                          CODE_PATHS=(*pipeline.CODE_PATHS, CODE))


def h10a(root, mode):
    with patched_inputs():
        cfg, output, summary = pipeline.build(root, CONFIG)
    summary['limitations'] = ['Fixed 350-paper sample per edition, using frozen title+abstract v5 NLP.',
        'Wilson/Fisher/BH quantify sampling variation, not NLP error.',
        f"Topic universe is {summary['topic_count']} accepted H8 nodes; no UI filtering before BH.", cfg['materialization_note']]
    output['summary.json'] = json_bytes(summary)
    meta = json.loads(output['metrics_manifest.json'])
    next(e for e in meta['files'] if e['path'] == 'summary.json')['sha256'] = sha256(output['summary.json'])
    output['metrics_manifest.json'] = json_bytes(meta)
    return publish_output(root, mode, FOLDER, output)


def h11(root, mode):
    with patch.object(query_check, 'CONFIG', QUERY), patch.object(query_check, 'load_inputs', load_v5_inputs):
        return query_check.run(root, mode)


def load_leaders(root):
    cfg = json.loads((root / LEADERS).read_text('utf8'))
    with patch.object(query_check, 'CONFIG', QUERY), patch.object(query_check, 'load_inputs', load_v5_inputs):
        _, _, verified, graph = query_check.load(root)
    sources = dict(verified['sources'])
    sources[LEADERS] = sha256((root / LEADERS).read_bytes())
    sources[QUERY] = sha256((root / QUERY).read_bytes())
    meta = json.loads(leaders.checked(root, cfg['h9_manifest'], cfg['h9_manifest_sha256'], sources))
    if (meta['snapshot_id'], meta['content_sha256'], meta['project_id']) != (
            graph.snapshot_id, verified['content_sha256'], graph.project_id):
        raise ValueError('H9 binding differs from v5 H8')
    if {e['path'] for e in meta['files']} != leaders.H9_FILES or len(meta['files']) != len(leaders.H9_FILES):
        raise ValueError('H9 file inventory differs')
    h9 = {}
    for entry in meta['files']:
        path = 'outputs/trend/v5/sna/' + entry['path']
        raw = leaders.checked(root, path, entry['sha256'], sources)
        if len(raw) != entry['bytes']:
            raise ValueError('H9 byte count differs')
        h9[entry['path']] = leaders.table(raw) if path.endswith('.csv') else json.loads(raw)
        if 'record_count' in entry and len(h9[entry['path']]) != entry['record_count']:
            raise ValueError('H9 row count differs')
    snap = h9['summary.json']['snapshot']
    if (snap['snapshot_id'], snap['content_hash'], snap['project_id']) != (
            graph.snapshot_id, verified['content_sha256'], graph.project_id):
        raise ValueError('H9 summary binding differs')
    member, groups, cores = leaders.memberships(graph, h9)
    return cfg, verified, graph, member, groups, cores, sources, meta


def h10b(root, mode):
    cfg, verified, graph, member, groups, cores, sources, h9 = load_leaders(root)
    eligible = {ed: row['eligible_ids'] for ed, row in verified['editions'].items()}
    rows, evidence, coverage = leaders.calculate(graph, eligible, member, groups, cores)
    summary = dict(version=leaders.VERSION, project_id=graph.project_id, snapshot_id=graph.snapshot_id,
        content_sha256=verified['content_sha256'], authors=len(member), groups=len(groups), row_count=len(rows),
        rows_by_type=dict(Counter(r['leader_type'] for r in rows)), editions={e: len(ids) for e, ids in eligible.items()},
        topic_coverage=coverage, network_requests=0, model_calls=0,
        limitations=['Same distinct-paper leader algorithm on sealed v5 H8/H9.',
                    'Coauthor communities are not verified laboratories; missing affiliation is not inferred.',
                    'Overlapping leader shares must not be added to 100%.'])
    output = {'topic_leaders.csv': record_bytes('topic_leaders.csv', leaders.FIELDS, rows),
        'topic_leader_evidence.jsonl': b''.join((canonical_json(r) + '\n').encode() for r in evidence),
        'h10b_summary.json': json_bytes(summary)}
    code = (*leaders.CODE, CODE)
    sources.update({p: sha256((root / p).read_bytes().replace(b'\r\n', b'\n')) for p in code})
    upstream = json.loads((root / FOLDER / 'metrics_manifest.json').read_text('utf8'))
    meta = dict(version=leaders.VERSION, project_id=graph.project_id, snapshot_id=graph.snapshot_id,
        content_sha256=verified['content_sha256'], config_path=LEADERS, config_sha256=sources[LEADERS],
        h9_code_commit=h9['code_commit'], h9_manifest_sha256=cfg['h9_manifest_sha256'],
        lf_normalized_sources=sorted(set(code) | set(upstream['lf_normalized_sources'])), sources=dict(sorted(sources.items())),
        files=[dict(path=p, sha256=sha256(raw), **({'record_count': len(rows)} if p != 'h10b_summary.json' else {})) for p, raw in output.items()])
    output['topic_leaders_manifest.json'] = json_bytes(meta)
    return publish_output(root, mode, FOLDER, output)


def publish_output(root, mode, folder, output):
    if mode == 'export':
        publish({within(root, folder + '/' + p): raw for p, raw in output.items()})
    elif mode == 'verify':
        for p, raw in output.items():
            if (root / folder / p).read_bytes() != raw:
                raise ValueError('V5 replay mismatch: ' + p)
    else:
        raise ValueError('Expected export or verify')
    return dict(passed=True, mode=mode, files=len(output), model_calls=0)


# Same H8/H7 and selected-paper validation as inputs.load_inputs; only the
# legacy summary provenance section above is adapted for the sealed v5 export.
def load_v5_inputs(root, cfg):
    sources = {}
    manifest, files = manifest_bundle(root, cfg["snapshot_manifest"], sources, cfg["snapshot_manifest_sha256"])
    if (set(files) != set(contract()["files"]) or manifest["project_id"] != cfg["project_id"]
            or manifest["snapshot_id"] != cfg["snapshot_id"] or manifest.get("h7", {}).get("fixture") is not False):
        raise ValueError("Expected complete real H8")
    _, nodes, rels = read_snapshot(within(root, cfg["snapshot_manifest"]).parent, cfg["project_id"])
    digest = content_hash(nodes, rels)
    if digest != cfg["content_sha256"]:
        raise ValueError("H8 graph content mismatch")
    report = checked_json(root, cfg["lock_report"], sources, cfg["lock_report_sha256"])
    validate_receipt(report, manifest, digest, cfg["project_id"])
    h7, h7files = manifest_bundle(root, cfg["h7_manifest"], sources, cfg["h7_manifest_sha256"])
    if (h7.get("fixture") is not False or h7["snapshot_id"] != manifest["h7"]["snapshot_id"]
            or h7["project_id"] != cfg["project_id"] or h7["dictionary_versions"] != manifest["dictionary_versions"]):
        raise ValueError("H7 does not match H8")
    summary = json.loads(h7files["summary.json"].read_text("utf-8"))
    if summary.get("candidate_commit") != cfg["candidate_commit"]:
        raise ValueError("H7 candidate differs from v5 metrics configuration")
    verify_provenance(root, cfg, summary, sources)
    policy = checked_json(root, cfg["selection_policy"], sources, lf=True)
    if set(policy["venue_ids"]) != {"venue:" + e[:-4] + ":" + e[-4:] + ":main" for e in cfg["selection_locks"]}:
        raise ValueError("Selection editions differ")
    papers = {p["paper_id"]: p for p in load_records(files["papers.jsonl"])}
    registry = {r["paper_id"]: r for r in load_records(files["paper_registry.csv"])}
    texts = {t["text_version_id"]: t for t in load_records(files["text_versions.jsonl"])}
    paper_nodes = {p["id"] for label, p in nodes if label == "Paper"}
    topics = {p["id"]: {"topic_id": p["id"], "topic_type": label, "topic_name": p["name"]}
              for label, p in nodes if label in RELATIONS.values()}
    if paper_nodes != set(papers) or set(registry) != set(papers):
        raise ValueError("Paper/registry/node sets differ")
    provenance = {}
    for line in h7files["inference_provenance.jsonl"].read_text("utf-8").splitlines():
        row = json.loads(line)
        pid = row["paper_id"]
        if pid in provenance or pid not in papers:
            raise ValueError("Duplicate or foreign NLP provenance")
        if row["protocol_sha256"] != summary["inference_sha256"] or not row["attempts"]:
            raise ValueError("NLP protocol/attempt mismatch")
        if row["attempts"][-1]["valid"] is not True or not row.get("receipt_sha256") or not row.get("source_commit"):
            raise ValueError("NLP provenance is not a verified success")
        paper, text = papers[pid], texts.get(row["text_version_id"])
        if (not text or paper["abstract_text_version_id"] != row["text_version_id"] or text["paper_id"] != pid
                or paper["abstract"] != text["normalized_text"] or row["normalized_text_sha256"] != text["normalized_text_sha256"]
                or sha256(text["normalized_text"].encode()) != row["normalized_text_sha256"]
                or row["venue_edition"] != f'{paper["conference"]}{paper["conference_year"]}'):
            raise ValueError("Stale or cross-paper NLP abstract binding: " + pid)
        provenance[pid] = row
    machines = dict(Counter(r["machine"]["machine_id"] for r in provenance.values()))
    if machines != summary["machines"]:
        raise ValueError("NLP machine receipt counts differ")
    editions, all_selected = {}, set()
    for edition, path in cfg["selection_locks"].items():
        lock, verified = selection_check(root, edition, path, policy, sources)
        selected = {p["paper_id"] for p in lock["papers"]}
        if selected & all_selected or not selected <= set(papers):
            raise ValueError("Overlapping or missing selected papers")
        all_selected.update(selected)
        eligible, text_count, nlp_count = set(), 0, 0
        for pid in selected:
            p, reg = papers[pid], registry[pid]
            if p["venue_id"] != reg["venue_id"] or f'{p["conference"]}{p["conference_year"]}' != edition:
                raise ValueError("Paper/registry edition mismatch")
            accepted = p["scope"] == reg["scope"] == "core" and p["track"] == reg["track"] == "main" and reg["status"] == "cvf_verified"
            has_text = bool(accepted and p.get("title", "").strip() and (p.get("abstract") or "").strip())
            success = pid in provenance
            text_count += has_text
            nlp_count += success
            if has_text and success:
                eligible.add(pid)
        if len(selected) != summary["papers_by_edition"][edition]:
            raise ValueError("H7 selected-paper count mismatch")
        editions[edition] = dict(selected_count=len(selected), text_count=text_count, nlp_count=nlp_count,
                                 eligible_ids=eligible, selection_verified=verified,
                                 selection_snapshot_id=lock["source_snapshot_id"])
    if all_selected != set(papers) or len(provenance) != sum(summary["papers_by_edition"].values()):
        raise ValueError("Incomplete five-edition H7/H8 inventory")
    h7edges = {e["edge_id"]: e for e in load_records(h7files["edges.csv"])}
    links, seen = [], set()
    for src, kind, dst, props in rels:
        if kind not in RELATIONS:
            continue
        old = h7edges.get(props["edge_id"])
        if (src not in papers or dst not in topics or topics[dst]["topic_type"] != RELATIONS[kind]
                or not old or (src, kind, dst, props["evidence_ids"]) != (old["src"], old["type"], old["dst"], old["evidence_ids"])):
            raise ValueError("Invalid H8 topic edge or H7 mismatch")
        seen.add(props["edge_id"])
        links.append((src, dst))
    if seen != set(h7edges):
        raise ValueError("H8 omitted H7 topic edges")
    return dict(editions=editions, topics=topics, links=links, sources=dict(sorted(sources.items())),
                snapshot_id=manifest["snapshot_id"], content_sha256=digest, machines=machines)


def run(root=REPO_ROOT, mode="export"):
    root = Path(root).resolve()
    if mode not in ('export', 'verify'):
        raise ValueError('Expected export or verify')
    if mode == 'export':
        cfg = prepare_h10a_config(root)
        seal_h9(root, cfg)
    a = h10a(root, mode)
    if mode == 'export':
        prepare_queries(root)
    q = h11(root, mode)
    b = h10b(root, mode)
    return dict(H10a=a, H11=q, H10b=b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    args = parser.parse_args()
    print(json.dumps(run(mode=args.mode), ensure_ascii=False, indent=2))
