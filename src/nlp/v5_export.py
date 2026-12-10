"""Export all 1,750 papers with the unchanged C2 algorithm, bound to the new H5.

Offline frozen-cache replay; no annotation reads, inference requests or active
release changes. New rule-ID prefixes are a Contract v2 serialization adapter.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from contract_v2.text import canonical_json, evidence_id, identifier, sha256
from src.collect.common import REPO_ROOT, json_bytes, record_bytes, publish, within
from src.collect.contract import contract
from src.collect.pilot import snapshot_payload
from src.gold.topic_coverage_holdout_a import lock_candidate
from .dev_slm import parse_predictions
from .evaluate_dev import re_key
from .validation import TABLES, TREND_PROJECT, field_binding, load_inputs, validate_nlp
from .v5_coverage import V5Extractor, predict_paper, VERSION as ENGINE_VERSION
from .v5_dev import load_dev_cache
from . import slm_shards as shards

CONFIG = 'config/a_h7_v5_corpus.json'
VERSION = 'h7-v5-corpus-export-1.0.0'
EDITIONS = ('CVPR2024', 'CVPR2025', 'CVPR2026', 'ICCV2023', 'ICCV2025')
RELATIONS = {'Task': 'STUDIES_TASK', 'Method': 'USES_METHOD', 'Dataset': 'EVALUATED_ON'}
PREFIXES = {'Task': 'a4-task-', 'Method': 'b5-method-', 'Dataset': 'a4-dataset-'}


def validate_inventory(papers):
    if (len(papers) != 1750 or len({p['paper_id'] for p in papers}) != 1750
            or Counter(p['venue_edition'] for p in papers) != Counter({e: 350 for e in EDITIONS})):
        raise ValueError('Expected 1750 unique papers, exactly 350 per edition')


def make_tables(original, predictions, mentions, extractor):
    by_id = {p['paper_id']: p for p in original['papers.jsonl']}
    texts = {t['text_version_id']: t for t in original['text_versions.jsonl']}
    sources = {s['source_record_id']: s for s in original['source_records.jsonl']}
    provenance = {(r['paper_id'], r['field_name']): r for r in original['field_provenance.csv']}
    nodes, edges, evidence, reviews = {}, {}, {}, {}

    def make_evidence(row, rule):
        paper = by_id[row['paper_id']]
        fields = [f for f in ('title', 'abstract') if paper[f + '_text_version_id'] == row['text_version_id']]
        if len(fields) != 1 or (row.get('field_name') and row['field_name'] != fields[0]):
            raise ValueError('Prediction is not bound to selected paper field')
        field = fields[0]
        text = field_binding(paper, field, texts, sources, provenance)
        a, b = int(row['start_char']), int(row['end_char'])
        if (not 0 <= a < b <= len(text['normalized_text'])
                or row['normalized_text_sha256'] != text['normalized_text_sha256']
                or text['normalized_text'][a:b] != row['evidence_text']):
            raise ValueError('Prediction evidence span/hash mismatch')
        source = sources[text['source_record_id']]
        ev = dict(evidence_kind='nlp', paper_id=paper['paper_id'], source_record_id=source['source_record_id'],
            source_url=source['url'], field_path=text['field_path'], evidence_text=row['evidence_text'],
            start_char=a, end_char=b, rule_id=rule, rule_version=VERSION + '+' + ENGINE_VERSION,
            captured_at=text['captured_at'], supporting_evidence_ids=[], owner=paper['owner'],
            text_version_id=text['text_version_id'], normalized_text_sha256=text['normalized_text_sha256'],
            normalization_version=text['normalization_version'])
        ev['evidence_id'] = evidence_id(ev)
        evidence[ev['evidence_id']] = ev
        return paper, source, ev, field

    for row in sorted(predictions, key=canonical_json):
        entity = extractor.entities.get(row['entity_id'])
        if not entity or entity['label'] != row['entity_type'] or RELATIONS[entity['label']] != row['relation_type']:
            raise ValueError('Accepted relation has an unapproved dictionary ID/type')
        prefix = PREFIXES[entity['label']]
        original_rule = row['rule_id']
        rule = original_rule if original_rule.startswith(prefix) else prefix + 'v5-' + original_rule
        paper, source, ev, _ = make_evidence(row, rule)
        key = re_key(row)
        eid = identifier('edge', *key)
        if eid in edges:
            raise ValueError('Duplicate relation from frozen engine')
        edges[eid] = dict(edge_id=eid, src=key[0], dst=key[2], type=key[1], weight=1, derivation='nlp',
            validation_status='accepted', evidence_ids=[ev['evidence_id']], paper_ids=[key[0]], owner=paper['owner'],
            source_origin=[source['source']], project_id=TREND_PROJECT)
        node = nodes.setdefault(entity['id'], dict(id=entity['id'], label=entity['label'], name=entity['name'],
            owner=paper['owner'], source_origin=[], source_record_ids=[], validation_status='accepted',
            project_id=TREND_PROJECT, properties_json={k: entity[k] for k in contract()['node_properties'][entity['label']] if k in entity}))
        node['owner'] = '|'.join(sorted(set(node['owner'].split('|') + [paper['owner']])))
        node['source_origin'] = sorted(set(node['source_origin'] + [source['source']]))
        node['source_record_ids'] = sorted(set(node['source_record_ids'] + [source['source_record_id']]))
    for row in sorted(mentions, key=canonical_json):
        if row.get('entity_id'):
            continue
        paper, _, ev, field = make_evidence(row, 'slm-' + row['entity_type'].lower() + '-v5-unmapped-ner')
        rid = identifier('review', 'h7-v5-unmapped', row['paper_id'], row['text_version_id'],
                         str(row['start_char']), str(row['end_char']), row['entity_type'])
        reviews[rid] = dict(review_id=rid, paper_id=paper['paper_id'], entity_type=row['entity_type'], entity_id=None,
            field_name=field, reason='unmapped_entity: ' + row['evidence_text'], candidate_ids=[],
            evidence_ids=[ev['evidence_id']], review_status='open', assigned_to=paper['owner'], resolution_decision_id=None)
    data = dict(zip(TABLES, [sorted(v.values(), key=canonical_json) for v in (nodes, edges, evidence, reviews)]))
    validate_nlp(data, original, TREND_PROJECT)
    return data


def verify_subset(root, predictions, path, expected_count, inventory_path, expected_papers):
    """Check only previously materialized machine outputs; never open labels."""
    file = root / path
    if not file.exists():
        return dict(checked=False, reason='prior machine output not present')
    prior = [json.loads(line) for line in file.read_text('utf8').splitlines() if line.strip()]
    with (root / inventory_path).open(encoding='utf-8-sig', newline='') as stream:
        inventory = list(csv.DictReader(stream))
    ids = {r['paper_id'] for r in inventory}
    if len(inventory) != expected_papers or len(ids) != expected_papers or not {r['paper_id'] for r in prior} <= ids:
        raise ValueError('Frozen subset inventory differs')
    expected = {re_key(r) for r in prior}
    selected = {re_key(r) for r in predictions if r['paper_id'] in ids}
    if len(prior) != expected_count or selected != expected:
        raise ValueError('Full export changes previously verified frozen predictions: ' + path)
    return dict(checked=True, prediction_keys_match=True, relations=len(expected), papers_checked=len(ids),
                papers_with_predictions=len({r['paper_id'] for r in prior}))


def build(root=REPO_ROOT, cache_dir=None):
    root = Path(root).resolve()
    lock = lock_candidate(root)
    cfg = json.loads((root / CONFIG).read_text('utf8'))
    if (cfg['candidate_commit'] != lock['code_commit'] or cfg['status'] != 'candidate_full_corpus'
            or cfg['replaces_official_snapshot'] or cfg['output_dir'] != 'data/processed/mxh_cv_trend_v5/nlp'):
        raise ValueError('Unexpected candidate or output scope')
    inputs, original = load_inputs(root, cfg['input_manifests'])
    if inputs[2]['snapshot_id'] != cfg['metadata_cvpr2026_snapshot']:
        raise ValueError('CVPR2026 metadata differs from agreed snapshot')
    texts = {t['text_version_id']: t for t in original['text_versions.jsonl']}
    sources = {s['source_record_id']: s for s in original['source_records.jsonl']}
    provenance = {(r['paper_id'], r['field_name']): r for r in original['field_provenance.csv']}
    papers, titles = [], {}
    for paper in original['papers.jsonl']:
        edition = paper['conference'] + str(paper['conference_year'])
        bound = field_binding(paper, 'abstract', texts, sources, provenance)
        papers.append(dict(bound, venue_edition=edition))
        titles[paper['paper_id']] = field_binding(paper, 'title', texts, sources, provenance)
    papers.sort(key=lambda p: (p['venue_edition'], p['paper_id']))
    validate_inventory(papers)
    print('H5 verified: 1750 papers / 3500 selected text fields', flush=True)
    cache_dir = Path(cache_dir) if cache_dir else root / '.venv-a4/v5_corpus_cache'
    spec, responses, receipts = load_dev_cache(root, cfg['cache_archive'], cache_dir, papers)
    print('Frozen cache verified: 1750 receipts, no network requests', flush=True)
    engine = V5Extractor(json.loads((root / cfg['dictionary_path']).read_text('utf8')), 'blank')
    lookup = {}
    for entity in engine.entities.values():
        for term in [entity['name'], *entity['aliases']]:
            lookup.setdefault((entity['label'], term.casefold()), {})[entity['id']] = entity
    predictions, mentions, audit = [], [], []
    for index, paper in enumerate(papers, 1):
        proposals = shards.client.parse_json(responses[paper['paper_id']], spec['schema'])
        rows, log = predict_paper(engine, titles[paper['paper_id']], paper, proposals)
        predictions.extend(rows)
        audit.extend(dict(paper_id=paper['paper_id'], **r) for r in log)
        parsed, _, _ = parse_predictions(paper, proposals, engine)
        doc = engine.nlp(paper['normalized_text'])
        for row in parsed.values():
            if not row.get('entity_id'):
                candidates = lookup.get((row['entity_type'], row['evidence_text'].casefold()), {})
                span = doc.char_span(row['start_char'], row['end_char'])
                if len(candidates) == 1 and span is not None:
                    eid, entity = next(iter(candidates.items()))
                    if not engine.meaning_error(span, entity, paper['normalized_text']):
                        row = dict(row, entity_id=eid)
            mentions.append(row)
        if index % 350 == 0:
            print(f'Predicted {index}/1750 with locked C2 engine', flush=True)
    # These are pre-existing predictions, read only after corpus predictions finish.
    compatibility = dict(dev100=verify_subset(root, predictions, 'outputs/trend/v5/c2_A_dev/predictions_v5_dev.jsonl', 174,
        'outputs/trend/v5/audit/c1_dev_A/dev_inventory_A.csv', 100),
        A_cvpr_holdout30=verify_subset(root, predictions, 'outputs/trend/v5/c3_holdout_A/predictions_v5_holdout_A.jsonl', 23,
        'outputs/trend/v5/c3_holdout_A/holdout_inventory_A.csv', 30))
    data = make_tables(original, predictions, mentions, engine)
    edition_by_id = {p['paper_id']: p['venue_edition'] for p in papers}
    matched = {e['src'] for e in data['edges.csv']}
    by_edition = {edition: dict(papers=350, matched=sum(edition_by_id[pid] == edition for pid in matched)) for edition in EDITIONS}
    for values in by_edition.values():
        values['unmatched'] = values['papers'] - values['matched']
    provenance_rows = []
    for paper, proof in zip(papers, receipts):
        receipt = json.loads((cache_dir / 'papers' / shards.entry_name(paper['paper_id'])).read_text('utf8'))
        provenance_rows.append({**shards.bindings([paper])[0], **{k: receipt[k] for k in
            ('machine', 'attempts', 'request_sha256', 'protocol_sha256', 'source_commit', 'recorded_at')},
            'receipt_sha256': proof['receipt_sha256'], 'archive_receipt': proof['archive_receipt'],
            'candidate_commit': lock['code_commit']})
    summary = dict(status='candidate_full_corpus', replaces_official_snapshot=False, configuration='C2_fb00a3f1_title_abstract_v5',
        candidate_commit=lock['code_commit'], candidate_NLP_unchanged=True, abstract_only=False, network_requests=0,
        papers=len(papers), matched=len(matched), unmatched=len(papers) - len(matched),
        matched_by_edition={e: counts['matched'] for e, counts in by_edition.items()}, coverage_by_edition=by_edition,
        nodes=len(data['nodes.csv']), edges=len(data['edges.csv']), ner_mentions=len(mentions),
        unresolved_mentions=len(data['needs_review.csv']), counts_by_label=dict(Counter(n['label'] for n in data['nodes.csv'])),
        counts_by_type=dict(Counter(e['type'] for e in data['edges.csv'])),
        papers_by_edition=dict(Counter(p['venue_edition'] for p in papers)),
        edges_by_edition=dict(Counter(edition_by_id[e['src']] for e in data['edges.csv'])),
        machines=dict(Counter(r['machine']['machine_id'] for r in provenance_rows)),
        inference_sha256=receipts[0]['protocol_sha256'],
        dictionary_sha256=sha256((root / cfg['dictionary_path']).read_bytes().replace(b'\r\n', b'\n')),
        config_sha256=sha256((root / CONFIG).read_bytes().replace(b'\r\n', b'\n')),
        exporter_sha256=sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')),
        frozen_subset_checks=compatibility, input_manifests=[dict(path=path, snapshot_id=m['snapshot_id'],
            sha256=sha256((root / path).read_bytes())) for path, m in zip(cfg['input_manifests'], inputs)],
        limitations=['Graph-ready export is a technical compatibility result, not independent semantic accuracy.',
            'Null/unmapped mentions stay out of accepted topic graph.', 'No active release, graph/SNA or app update.'])
    extras = {'ner_predictions.jsonl': mentions, 'relation_predictions.jsonl': predictions,
              'inference_provenance.jsonl': provenance_rows, 'postprocess_audit.jsonl': audit}
    output = cfg['output_dir']
    files, contents = [], {}
    for name, rows in [*data.items(), *extras.items()]:
        body = record_bytes(name, contract()['files'][name]['fields'] if name in TABLES else [], sorted(rows, key=canonical_json))
        contents[within(root, output + '/' + name)] = body
        files.append(dict(path=output + '/' + name, sha256=sha256(body), record_count=len(rows),
                          role=contract()['files'][name]['stage'] if name in TABLES else 'provenance'))
    body = json_bytes(summary)
    contents[within(root, output + '/summary.json')] = body
    files.append(dict(path=output + '/summary.json', sha256=sha256(body), record_count=1, role='provenance'))
    manifest = dict(project_id=TREND_PROJECT, schema_version=contract()['schema_version'], code_version=VERSION,
        normalization_version='nfc-ws-1', parser_versions=sorted({v for m in inputs for v in m['parser_versions']} | {engine.runtime}),
        rule_versions={e['rule_id']: e['rule_version'] for e in data['evidence.jsonl']},
        dictionary_versions={'v5': 'v5:' + summary['dictionary_sha256']}, applied_decision_ids=[], graph_ready=True,
        node_count=summary['nodes'], edge_count=summary['edges'], files=files,
        source_snapshot_id=identifier('snapshot:v2', *[m['snapshot_id'] for m in inputs]),
        created_at=max([r['recorded_at'] for r in provenance_rows] + [m['created_at'] for m in inputs]),
        input_manifests=cfg['input_manifests'], model=spec['model'] + ':' + spec['model_digest'] + '+' + engine.runtime,
        configuration=summary['configuration'], fixture=False)
    manifest['snapshot_id'] = 'snapshot:v2:' + sha256(canonical_json(snapshot_payload(manifest)).encode())
    contents[within(root, output + '/snapshot_manifest.json')] = json_bytes(manifest)
    lock_candidate(root)
    return manifest, contents, summary, original


def run(root=REPO_ROOT, verify=False, cache_dir=None):
    root = Path(root).resolve()
    manifest, contents, summary, original = build(root, cache_dir)
    if verify:
        if any(not p.is_file() or p.read_bytes() != body for p, body in contents.items()):
            raise ValueError('Full NLP export differs from deterministic replay')
    else:
        publish(contents)
    from src.graph.snapshot import read_h7
    read_h7(root, 'data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json', original, TREND_PROJECT)
    return dict(passed=True, B_h7_reader_passed=True, deterministic_replay=verify, snapshot_id=manifest['snapshot_id'], **summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(verify=args.verify), ensure_ascii=False, indent=2))
