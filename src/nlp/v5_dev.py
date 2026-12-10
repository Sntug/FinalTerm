"""Offline C2 diagnostics, restricted to the locked 100 C1 dev papers.

Only selected dev receipts/responses are read from the historical archive.
Predictions are materialized before the assisted reference is read.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import zipfile

from src.collect.common import REPO_ROOT
from src.slm import client
from . import slm_shards as shards
from .evaluate_dev import score
from .v4_experimental import V4Extractor, replay_v4
from .v5_coverage import V5Extractor, canonical_entity_id, predict_paper

CONFIG = 'config/a_h7_v5_release.json'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_dictionary_mapping(raw, mapping):
    expected = mapping.get('dictionary_sha256_lf', mapping['dictionary_sha256'])
    if sha(raw.replace(b'\r\n', b'\n')) != expected:
        raise ValueError('Dictionary differs from curated mappings')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_lines(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def save_lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')


def save_csv(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def load_dev(root, kit):
    inventory = csv_rows(root / kit / 'dev_inventory_A.csv')
    texts = read_lines(root / kit / 'texts_A_dev.jsonl')
    ids = {r['paper_id'] for r in inventory}
    editions = Counter(r['venue_edition'] for r in inventory)
    if len(inventory) != 100 or len(ids) != 100 or len(editions) != 5 or set(editions.values()) != {20}:
        raise ValueError('Requires exactly the locked 100 dev papers, 20 per edition')
    by_key = {(r['paper_id'], r['field_name']): r for r in texts}
    if len(texts) != 200 or len(by_key) != 200 or {r['paper_id'] for r in texts} != ids:
        raise ValueError('Requires exactly 200 dev title/abstract bindings')
    papers, titles = [], {}
    for item in inventory:
        for field in ('title', 'abstract'):
            record = by_key[(item['paper_id'], field)]
            if (sha(record['normalized_text'].encode()) != item[field + '_sha256']
                    or record['normalized_text_sha256'] != item[field + '_sha256']
                    or record['text_version_id'] != item[field + '_text_version_id']):
                raise ValueError('Dev text binding mismatch')
        paper = dict(by_key[(item['paper_id'], 'abstract')], venue_edition=item['venue_edition'])
        papers.append(paper)
        titles[item['paper_id']] = by_key[(item['paper_id'], 'title')]
    return inventory, sorted(papers, key=lambda r: r['paper_id']), titles, by_key


def load_dev_cache(root, archive, folder, papers):
    spec, protocol_hash = shards.verify_freeze(root)
    responses, provenance = {}, []
    (folder / 'papers').mkdir(parents=True, exist_ok=True)
    (folder / 'cache').mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(root / archive) as bundle:
        names = bundle.namelist()  # Names only; never read other papers' content.
        for paper in papers:
            filename = shards.entry_name(paper['paper_id'])
            candidates = sorted(n for n in names if n.endswith('/papers/' + filename))
            if not candidates:
                raise ValueError('Missing frozen dev receipt: ' + paper['paper_id'])
            entry = candidates[0]
            raw = bundle.read(entry)
            receipt = json.loads(raw)
            if receipt['status'] != 'ok':
                raise ValueError('Dev cache inference failed')
            (folder / 'papers' / filename).write_bytes(raw)
            prefix = entry.rsplit('/papers/', 1)[0]
            for attempt in receipt['attempts']:
                name = attempt['cache_key'] + '.json'
                (folder / 'cache' / name).write_bytes(bundle.read(prefix + '/cache/' + name))
            response = shards.validate_entry(folder, receipt, spec, protocol_hash, paper)
            responses[paper['paper_id']] = response
            provenance.append(dict(paper_id=paper['paper_id'], archive=archive, archive_receipt=entry,
                receipt_sha256=sha(raw), attempts=receipt['attempts'], protocol_sha256=protocol_hash))
    return spec, responses, provenance


def relation_key(row, context):
    return (row['paper_id'], row['relation_type'], canonical_entity_id(row['entity_id'], context))


def evaluate(reference, mapping, v4_rows, v5_rows, papers, titles, common_catalog_ids=None):
    contexts = {p['paper_id']: titles[p['paper_id']]['normalized_text'] + '\n' + p['normalized_text'] for p in papers}
    accepted, common, uncertain = set(), set(), set()
    refs, backlog = {}, []
    mappings = {r['record_id']: r for r in mapping['proposal_mappings']}
    for row in reference:
        if row['paper_id'] not in contexts:
            raise ValueError('Reference contains a non-dev paper')
        eid = row['final_entity_id']
        proposal = mappings.get(row['record_id'], {})
        if not eid and row['final_decision'] == 'accept':
            eid = proposal.get('entity_id')
        if not eid:
            if row['final_decision'] == 'accept':
                backlog.append(row)
            continue
        key = (row['paper_id'], row['relation_type'], canonical_entity_id(eid, contexts[row['paper_id']]))
        if row['final_decision'] == 'uncertain':
            uncertain.add(key)
        elif row['final_decision'] == 'accept':
            accepted.add(key)
            refs.setdefault(key, []).append(row['record_id'])
            if row['final_entity_id']:
                common.add(key)
    predicted = {version: {relation_key(r, contexts[r['paper_id']]) for r in rows}
                 for version, rows in [('v4', v4_rows), ('v5', v5_rows)]}
    # Common-ID view excludes predictions in the newly curated catalog, for both versions.
    common_ids = common_catalog_ids if common_catalog_ids is not None else {key[2] for key in common}
    metrics = {}
    for version, pred in predicted.items():
        metrics[version] = dict(expanded=score(accepted, pred - uncertain),
            common_known_ids=score(common, {k for k in pred - uncertain if k[2] in common_ids}),
            uncertain_predictions_excluded=len(pred & uncertain),
            by_relation={rel: score({k for k in accepted if k[1] == rel}, {k for k in pred - uncertain if k[1] == rel})
                         for rel in ('STUDIES_TASK', 'USES_METHOD', 'EVALUATED_ON')})
    diagnostics = []
    for version, pred in predicted.items():
        by_key = {relation_key(r, contexts[r['paper_id']]): r for r in (v4_rows if version == 'v4' else v5_rows)}
        for outcome, keys in [('FP_unmatched_reference', pred - accepted - uncertain), ('FN', accepted - pred)]:
            for key in sorted(keys):
                diagnostics.append(dict(version=version, outcome=outcome, paper_id=key[0], relation_type=key[1],
                    entity_id=key[2], reference_ids=refs.get(key, []), prediction=by_key.get(key)))
    coverage = []
    for edition in sorted({p['venue_edition'] for p in papers}):
        ids = {p['paper_id'] for p in papers if p['venue_edition'] == edition}
        for version, pred in predicted.items():
            selected = {k for k in pred if k[0] in ids}
            coverage.append(dict(venue_edition=edition, version=version, papers=len(ids),
                papers_with_task=len({k[0] for k in selected if k[1] == 'STUDIES_TASK'}),
                papers_with_any_relation=len({k[0] for k in selected}), relations=len(selected)))
    return metrics, coverage, diagnostics, backlog, predicted, accepted


def run(root, reference_path, mapping_path, cache_dir):
    cfg = read_json(root / CONFIG)
    if cfg['status'] != 'candidate_dev_only' or cfg['scope'] != 'locked_c1_100_dev' or cfg['replaces_official_snapshot']:
        raise ValueError('C2 runner is development-only')
    for path, expected in cfg['dev_inputs_sha256_lf'].items():
        if sha((root / path).read_bytes().replace(b'\r\n', b'\n')) != expected:
            raise ValueError('Not the locked C1 dev input: ' + path)
    inventory, papers, titles, texts = load_dev(root, Path(cfg['dev_kit']))
    spec, responses, receipts = load_dev_cache(root, cfg['cache_archive'], cache_dir, papers)
    out = root / cfg['output']
    out.mkdir(parents=True, exist_ok=True)
    v4_dictionary = read_json(root / 'config/a_trend_dictionary_v4.json')
    v4_engine = V4Extractor(v4_dictionary, 'blank')
    _, v4_predictions, _ = replay_v4(papers, v4_engine, lambda p: responses[p['paper_id']], spec['schema'], titles)
    v4_rows = list(v4_predictions.values())
    baseline = {(r['src'], r['type'], r['dst']) for r in csv_rows(root / 'data/processed/mxh_cv_trend_v4/nlp/edges.csv')
                if r['src'] in titles}
    if baseline != {(r['paper_id'], r['relation_type'], r['entity_id']) for r in v4_rows}:
        raise ValueError('V4 replay differs from released baseline on these dev papers')
    engine = V5Extractor(read_json(root / cfg['dictionary_path']), 'blank')
    v5_rows, audit = [], []
    for paper in papers:
        rows, log = predict_paper(engine, titles[paper['paper_id']], paper,
            client.parse_json(responses[paper['paper_id']], spec['schema']))
        v5_rows.extend(rows)
        audit.extend(dict(paper_id=paper['paper_id'], **r) for r in log)
    for row in v5_rows:
        text = texts[(row['paper_id'], row['field_name'])]
        if (text['normalized_text'][row['start_char']:row['end_char']] != row['evidence_text']
                or text['text_version_id'] != row['text_version_id']
                or text['normalized_text_sha256'] != row['normalized_text_sha256']):
            raise ValueError('Prediction evidence binding mismatch')
    save_lines(out / 'predictions_v4_dev.jsonl', sorted(v4_rows, key=lambda r: (r['paper_id'], r['relation_type'], r['entity_id'])))
    save_lines(out / 'predictions_v5_dev.jsonl', sorted(v5_rows, key=lambda r: (r['paper_id'], r['relation_type'], r['entity_id'])))
    save_lines(out / 'rule_audit_dev.jsonl', audit)
    save_lines(out / 'cache_receipts_dev.jsonl', receipts)
    # Deliberately after prediction: reference is only used for diagnostics.
    raw = reference_path.read_bytes()
    if sha(raw.replace(b'\r\n', b'\n')) != cfg['reference_sha256_lf']:
        raise ValueError('B reference differs from reviewed commit')
    reference, mapping = read_lines(reference_path), read_json(mapping_path)
    verify_dictionary_mapping((root / cfg['dictionary_path']).read_bytes(), mapping)
    current = {r['record_id']: r for r in reference}
    for proposal in mapping['proposal_mappings']:
        original = current[proposal['record_id']]
        if (original['final_decision'] != 'accept' or original['final_entity_id'] is not None
                or original['final_name'] != proposal['final_name'] or original['entity_type'] != proposal['entity_type']):
            raise ValueError('Proposal differs from reviewed B reference')
        eid = proposal['entity_id']
        if eid and (eid not in engine.entities or engine.entities[eid]['label'] != original['entity_type']):
            raise ValueError('Invalid typed dictionary mapping')
    mapping['reviewed_reference_commit'] = cfg['reference_commit']
    mapping['reviewed_reference_sha256_lf'] = cfg['reference_sha256_lf']
    mapping['proposal_rows_verified_against_reviewed_reference'] = True
    metrics, coverage, diagnostics, backlog, predicted, accepted = evaluate(reference, mapping, v4_rows, v5_rows,
        papers, titles, set(v4_engine.entities))
    by_ref = {r['record_id']: r for r in reference}
    queue = []
    for item in diagnostics:
        if item['version'] != 'v5':
            continue
        pid, eid = item['paper_id'], item['entity_id']
        row = by_ref[item['reference_ids'][0]] if item['reference_ids'] else item['prediction']
        blocked = []
        if item['outcome'] == 'FN':
            context = titles[pid]['normalized_text'] + '\n' + texts[(pid, 'abstract')]['normalized_text']
            for field in ('title', 'abstract'):
                for span, entity in engine.mentions(texts[(pid, field)]['normalized_text']):
                    if canonical_entity_id(entity['id'], context) == eid:
                        _, reason = engine.decide(span.sent, span, entity, field, context)
                        blocked.append(dict(field=field, surface=span.text, reason=reason))
            item['rule_diagnostic'] = blocked or [{'reason': 'no_approved_dictionary_surface'}]
        queue.append(dict(outcome=item['outcome'], paper_id=pid, title=titles[pid]['normalized_text'],
            relation_type=item['relation_type'], entity_id=eid, field_name=row['field_name'],
            evidence_text=row['evidence_text'], reference_ids=json.dumps(item['reference_ids']),
            diagnostic=json.dumps(item.get('rule_diagnostic', []), ensure_ascii=False),
            B_review='', B_notes=''))
    save_lines(out / 'reference_decisions.jsonl', reference)
    save_json(out / 'dictionary_changes.json', mapping)
    save_lines(out / 'diagnostics_dev.jsonl', diagnostics)
    save_csv(out / 'review_queue_v5_dev.csv', queue, list(queue[0]) if queue else
        ['outcome', 'paper_id', 'title', 'relation_type', 'entity_id', 'field_name', 'evidence_text', 'reference_ids', 'diagnostic', 'B_review', 'B_notes'])
    save_lines(out / 'backlog_unmapped_dev.jsonl', backlog)
    save_csv(out / 'coverage_by_edition.csv', coverage, ['venue_edition', 'version', 'papers', 'papers_with_task', 'papers_with_any_relation', 'relations'])
    delta = [dict(change=change, paper_id=k[0], relation_type=k[1], entity_id=k[2])
             for change, keys in [('added', predicted['v5'] - predicted['v4']), ('removed', predicted['v4'] - predicted['v5'])] for k in sorted(keys)]
    save_lines(out / 'delta_dev.jsonl', delta)
    pins = cfg['v4_pins_sha256_lf']
    unchanged = all(sha((root / path).read_bytes().replace(b'\r\n', b'\n')) == digest for path, digest in pins.items())
    if not unchanged:
        raise ValueError('A pinned V4 artifact changed')
    summary = dict(version=cfg['version'], status='candidate_dev_only', evaluation_profile='practical_v2_dev_diagnostic', reference_kind='assisted_adjudicated_dev',
        official_gold=False, holdout_opened=False, reference_commit=cfg['reference_commit'],
        reference_sha256_lf=cfg['reference_sha256_lf'], papers=100, text_bindings=200,
        reference_rows=len(reference), reference_decisions=dict(Counter(r['final_decision'] for r in reference)),
        reference_scored_relations=len(accepted), reference_unmapped_accepts=len(backlog),
        metrics=metrics, coverage=coverage, v4_replay_matches_release=True, v4_pins_unchanged=unchanged,
        v5_evidence_valid=len(v5_rows), frozen_dev_cache_valid=len(receipts),
        limitations=['Fitted on assisted dev reference; not an independent accuracy estimate.',
                      'FP_unmatched_reference may include a valid relation missing from the assisted reference.',
                      'Uncertain P37 VLM excluded; unmapped null proposals remain outside scored catalog.',
                      'No holdout inference/labels opened and no full-corpus v5 release.'],
        inputs_sha256={str(path): sha((root / path).read_bytes()) for path in [CONFIG, cfg['dictionary_path'],
            cfg['dev_kit'] + '/dev_inventory_A.csv', cfg['dev_kit'] + '/texts_A_dev.jsonl',
            'src/nlp/v5_coverage.py', 'src/nlp/v5_dev.py']}, v4_pins=pins)
    save_json(out / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--mapping', type=Path, required=True)
    parser.add_argument('--cache-dir', type=Path, default=REPO_ROOT / '.venv-a4/c2_A_dev/cache_dev')
    args = parser.parse_args()
    result = run(REPO_ROOT, args.reference, args.mapping, args.cache_dir)
    print(json.dumps(dict(papers=result['papers'], metrics=result['metrics'],
        reference_unmapped_accepts=result['reference_unmapped_accepts']), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
