"""Finish v5 profile, real local Neo4j RAG checks and Streamlit smoke, with no SLM."""
import argparse
import csv
import json
import os
from pathlib import Path

from src.collect.common import REPO_ROOT, json_bytes, publish
from src.clean.text import sha256
from src.trend.v5_release import combined_quality

OUTPUT = 'outputs/trend/v5/finalization'


def configure_environment(root, env_file=None):
    if env_file:
        values = json.loads(Path(env_file).read_text('utf8'))
        for key in ('NEO4J_URI', 'NEO4J_USER', 'NEO4J_PASSWORD', 'NEO4J_DATABASE'):
            if key in values:
                os.environ[key] = values[key]
    if os.environ.get('NEO4J_DATABASE', 'neo4j') != 'neo4j':
        raise ValueError('This release supports NEO4J_DATABASE=neo4j only')
    os.environ['MXH_RELEASE'] = 'v5'


def activation_check(root, expected):
    """Only select the default after real checks on this exact H8."""
    base = Path(root) / OUTPUT
    for name in ('rag_receipt.json', 'app_smoke.json'):
        proof = json.loads((base / name).read_text('utf8'))
        if not proof.get('passed') or any(proof.get(k) != expected[k] for k in ('snapshot_id', 'content_sha256')):
            raise ValueError('Missing, failed or stale v5 check: ' + name)
        if proof.get('model_calls') != 0:
            raise ValueError('Expected no-model finalization receipt')
        if name == 'rag_receipt.json':
            summary = proof['summary']
            if (not proof.get('content_unchanged') or summary['n'] != 20 or summary['auto_correct'] < 18
                    or summary['sources_ok'] != 20 or summary['not_scored'] or summary['any_fixture']):
                raise ValueError('RAG check must use 20 real cases with sources and >=18 correct')


def prepare_profile(root=REPO_ROOT, default=False):
    root = Path(root)
    H8 = json.loads((root / 'outputs/trend/v5/snapshot_check.json').read_text('utf8'))
    if default:
        activation_check(root, H8)
    folder = root / 'outputs/trend/v5/embed'
    entries = []
    for name in ('similar_topics.csv', 'topic_umap.csv'):
        raw = (folder / name).read_bytes()
        with (folder / name).open(encoding='utf-8-sig', newline='') as stream:
            count = sum(1 for _ in csv.DictReader(stream))
        entries.append(dict(path=name, sha256=sha256(raw), bytes=len(raw), record_count=count))
    meta = dict(version='h12-v5-sealed-csv-binding-1', project_id=H8['project_id'], snapshot_id=H8['snapshot_id'],
        content_sha256=H8['content_sha256'], files=entries, source_config='config/b_embed_v5.json',
        source_config_sha256=sha256((root / 'config/b_embed_v5.json').read_bytes()),
        source_commit='aa6a843', validation_profile='B_outputs_binding_no_rerun', embedding_rerun_by_A=False)
    publish({folder / 'manifest.json': json_bytes(meta)})
    cfg = json.loads((root / 'config/a_pages_v4.json').read_text('utf8'))
    cfg = json.loads(json.dumps(cfg).replace('/v4/', '/v5/').replace('_v4.json', '_v5.json').replace('mxh_cv_trend_v4', 'mxh_cv_trend_v5'))
    cfg.update(snapshot_id=H8['snapshot_id'], content_sha256=H8['content_sha256'],
        metrics_manifest_sha256=sha256((root / cfg['metrics_manifest']).read_bytes()),
        query_manifest_sha256=sha256((root / cfg['query_manifest']).read_bytes()),
        display_note='Same display limits, sealed v5 H8/H10/H11; candidate NLP quality shown separately.')
    publish({root / 'config/a_pages_v5.json': json_bytes(cfg)})
    A = json.loads((root / 'outputs/trend/v5/c3_holdout_A/comparison_summary_A.json').read_text('utf8'))
    B = json.loads((root / 'outputs/trend/v5/c3_B_holdout_iccv20/summary_iccv20_holdout.json').read_text('utf8'))
    quality = combined_quality(A, B)
    quality.update(candidate_commit='fb00a3f1', snapshot_id=H8['snapshot_id'], source_files=[
        'outputs/trend/v5/c3_holdout_A/comparison_summary_A.json',
        'outputs/trend/v5/c3_B_holdout_iccv20/summary_iccv20_holdout.json'])
    publish({root / 'outputs/trend/v5/final_quality_summary.json': json_bytes(quality)})
    active = root / 'config/active_release.json'
    payload = json.loads(active.read_text('utf8'))
    v4_before = payload['releases']['v4']
    profile = json.loads(json.dumps(v4_before).replace('/v4/', '/v5/').replace('_v4.json', '_v5.json').replace('mxh_cv_trend_v4', 'mxh_cv_trend_v5'))
    profile.update(name='v5', status='candidate', quality_summary='outputs/trend/v5/final_quality_summary.json')
    payload['releases']['v5'] = profile
    if default:
        payload['default'] = 'v5'
    assert payload['releases']['v4'] == v4_before
    active.write_bytes(json_bytes(payload))
    return dict(profile='v5', default=payload['default'], v4_preserved=True, quality=quality)


def database_binding(driver, expected):
    from src.graph.load_neo4j import content_hash
    with driver.session(database='neo4j') as session:
        nodes = [(r['labels'][0], r['props']) for r in session.run(
            'MATCH (n {project_id:$p}) RETURN labels(n) AS labels, properties(n) AS props', p=expected['project_id'])]
        edges = [(r['s'], r['t'], r['d'], r['props']) for r in session.run(
            'MATCH (a {project_id:$p})-[r]->(b {project_id:$p}) RETURN a.id AS s,type(r) AS t,b.id AS d,properties(r) AS props', p=expected['project_id'])]
    digest = content_hash(nodes, edges)
    if digest != expected['content_sha256']:
        raise ValueError('Live Neo4j content differs from selected v5 snapshot')
    return digest


def load_database(root):
    from neo4j import GraphDatabase
    from src.graph.load_neo4j import credentials, load, read_snapshot, content_hash
    if os.environ.get('NEO4J_DATABASE', 'neo4j') != 'neo4j':
        raise ValueError('This release supports NEO4J_DATABASE=neo4j only')
    expected = json.loads((root / 'outputs/trend/v5/snapshot_check.json').read_text('utf8'))
    folder = root / 'data/processed/mxh_cv_trend_v5/graph'
    manifest, nodes, edges = read_snapshot(folder, expected['project_id'])
    if (manifest.get('snapshot_id') != expected['snapshot_id'] or manifest.get('project_id') != expected['project_id']
            or content_hash(nodes, edges) != expected['content_sha256']):
        raise ValueError('Disk graph differs from sealed v5 H8; DB left unchanged')
    uri, user, password = credentials()
    with GraphDatabase.driver(uri, auth=(user, password)) as driver, driver.session(database='neo4j') as session:
        prior = [r['snapshot_id'] for r in session.run('MATCH (n {project_id:$p}) RETURN DISTINCT n.snapshot_id AS snapshot_id', p=expected['project_id'])]
    if prior and set(prior) != {expected['snapshot_id']}:
        raise ValueError('Refusing to overwrite a different snapshot (including v4) in this Neo4j instance')
    result = load(root / 'data/processed/mxh_cv_trend_v5/graph', expected['project_id'], connection=(uri, user, password))
    assert result['content_sha256'] == expected['content_sha256']
    target = root / OUTPUT / 'local_neo4j_load.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json_bytes(dict(result, isolated_instance=True)))
    return result


def rag(root):
    from neo4j import GraphDatabase
    from src.graph.load_neo4j import credentials
    from src.rag import eval as evaluator
    expected = json.loads((root / 'outputs/trend/v5/snapshot_check.json').read_text('utf8'))
    uri, user, password = credentials()
    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        before = database_binding(driver, expected)
        questions = evaluator.read_questions(root / 'quality/rag/questions_A.jsonl') + evaluator.read_questions(root / 'src/rag/questions_B.jsonl')
        if len(questions) != 20 or len({q['id'] for q in questions}) != 20:
            raise ValueError('Expected original 10 A + 10 B questions')
        summary = evaluator.run(questions, root / 'outputs/trend/v5/rag', slm=None, explain=False)
        after = database_binding(driver, expected)
    proof = dict(snapshot_id=expected['snapshot_id'], content_sha256=before, content_unchanged=before == after,
        passed=summary['n'] == 20 and summary['auto_correct'] >= 18 and summary['sources_ok'] == 20 and not summary['any_fixture'] and summary['not_scored'] == 0,
        summary=summary, slm_enabled=False, model_calls=0, fixtures_allowed=False, manual_human_review=False,
        limits=['Known functional cases on a sealed snapshot; does not test Qwen explanations.',
                'Sources require separate evidence review; automatic consistency is not semantic relevance.'])
    (root / OUTPUT).mkdir(parents=True, exist_ok=True)
    (root / OUTPUT / 'rag_receipt.json').write_bytes(json_bytes(proof))
    return proof


def h11_live(root, http_url):
    from unittest.mock import patch
    from src.trend import query_check
    from src.trend.v5_release import QUERY, load_v5_inputs
    with patch.object(query_check, 'CONFIG', QUERY), patch.object(query_check, 'load_inputs', load_v5_inputs):
        proof = query_check.check_neo4j(root, http_url)
    (root / OUTPUT).mkdir(parents=True, exist_ok=True)
    (root / OUTPUT / 'h11_live.json').write_bytes(json_bytes(proof))
    return proof


def smoke(root):
    from streamlit.testing.v1 import AppTest
    rows = []
    for name in ['Home.py', 'pages/1_Xu_huong.py', 'pages/2a_Chu_de.py', 'pages/2b_Nhom.py', 'pages/3_Mang_luoi.py', 'pages/4_Hoi_dap.py']:
        app = AppTest.from_file(str(root / 'app/Home.py'), default_timeout=180)
        if name != 'Home.py':
            app.switch_page(name)
        app.run(timeout=180)
        errors = [e.value for e in app.exception] + [e.value for e in app.error]
        rows.append(dict(page=name, errors=errors, passed=not errors))
        if name == 'pages/4_Hoi_dap.py' and not errors:
            app.chat_input[0].set_value('Chủ đề nào tăng mạnh nhất ở CVPR?').run(timeout=180)
            errors = [e.value for e in app.exception] + [e.value for e in app.error]
            turns = app.session_state['rag_turns']
            answer_ok = bool(turns and turns[-1]['answered'] and turns[-1]['text'] and not turns[-1]['violations'] and not turns[-1]['fixture'])
            rows.append(dict(page=name, action='submit real question with SLM disabled', errors=errors, answer_ok=answer_ok, passed=not errors and answer_ok))
    expected = json.loads((root / 'outputs/trend/v5/snapshot_check.json').read_text('utf8'))
    proof = dict(profile='v5', snapshot_id=expected['snapshot_id'], content_sha256=expected['content_sha256'], real_snapshot=True, pages=rows, passed=all(r['passed'] for r in rows), model_calls=0)
    (root / OUTPUT).mkdir(parents=True, exist_ok=True)
    (root / OUTPUT / 'app_smoke.json').write_bytes(json_bytes(proof))
    return proof


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('prepare', 'load-db', 'rag', 'smoke', 'h11', 'activate'))
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--http-url', default='http://127.0.0.1:17475')
    args = parser.parse_args()
    root = REPO_ROOT
    if args.mode in ('prepare', 'activate'):
        result = prepare_profile(root, default=args.mode == 'activate')
    else:
        configure_environment(root, args.env_file)
        result = h11_live(root, args.http_url) if args.mode == 'h11' else {'load-db': load_database, 'rag': rag, 'smoke': smoke}[args.mode](root)
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if result.get('passed') is False:
        raise SystemExit(1)
