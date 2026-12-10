"""Practical C3: lock the unchanged C2 candidate, export only A's 30 CVPR texts.

No B labels/text, predictions or model responses are read by this module.
The historical strict human/AB gold gate remains unchanged.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import subprocess

from .topic_coverage import ROOT, text_bytes, digest, json_bytes, csv_bytes, local, verify_sample_files, publish_new
from .topic_coverage_eval import validate_span
from .topic_coverage_kit import top_level_paper_id

COMMIT = 'fb00a3f15956f52e50769efe34f25a8213ffe73f'
AUDIT = 'outputs/trend/v5/audit/c0_r2'
OUTPUT = 'outputs/trend/v5/c3_holdout_A'
LOCK = 'outputs/trend/v5/audit/c2_lock_fb00a3f1_practical.json'
EDITIONS = ('CVPR2024', 'CVPR2025', 'CVPR2026')


def validate_scope(rows):
    if (len(rows) != 30 or len({r['paper_id'] for r in rows}) != 30
            or any(r.get('split') != 'holdout' or r.get('venue_edition') not in EDITIONS for r in rows)
            or Counter((r['venue_edition'], r['v4_has_topic']) for r in rows)
            != Counter({(e, s): 5 for e in EDITIONS for s in (False, True)})):
        raise ValueError('A scope requires exactly 30 locked CVPR hold-out IDs, 5 per original stratum')


def lock_candidate(root):
    """Pin Git content, dictionary and frozen inference before opening any text."""
    root = Path(root)
    current = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    if current != COMMIT and not (root / LOCK).exists():
        raise ValueError('Expected the user-approved C2 commit')
    names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', COMMIT, 'src/nlp'], cwd=root, text=True).splitlines()
    names = [p for p in names if p.endswith('.py') and not Path(p).name.startswith('test_')]
    names += ['config/a_h7_v5_release.json', 'config/a_trend_dictionary_v5.json',
              'config/a_trend_dictionary_v4.json', 'config/a_h7_freeze_v1.json', 'config/a_slm_inference_v1.json']
    hashes = {}
    for name in names:
        raw = subprocess.check_output(['git', 'show', COMMIT + ':' + name], cwd=root).replace(b'\r\n', b'\n')
        if text_bytes(local(root, name)) != raw:
            raise ValueError('Locked candidate file changed: ' + name)
        hashes[name] = digest(raw)
    spec = json.loads(text_bytes(root / 'config/a_slm_inference_v1.json'))
    manifest = json.loads(text_bytes(root / AUDIT / 'sampling_manifest.json'))
    lock = dict(checkpoint='C2', status='locked', evaluation_profile='practical_v2_single_assisted_review',
        code_commit=COMMIT, locked_at=datetime.now(timezone.utc).isoformat(),
        authorization='User explicitly approved simplified workflow and requested opening 30 CVPR hold-out papers for A on 2026-12-11.',
        B_review=dict(source='user_forwarded_B_report', tests='66/66', replay='matches', ICCV_dev_precision=1.0, ICCV_dev_recall=0.729),
        files_sha256_lf=hashes, model=dict(id=spec['model'], weights_sha256=spec['model_digest']),
        prompt_sha256=spec['prompt_sha256'], c0_protocol_sha256=manifest['protocol_sha256'],
        sampling_manifest_sha256_lf=digest(text_bytes(root / AUDIT / 'sampling_manifest.json')),
        scope=dict(A_cvpr_holdout=30, B_iccv_holdout=20), official_gold=False,
        rules=['No candidate NLP/config/dictionary edits after opening.',
               'A and B annotate their own editions; escalate important cases only.',
               'A assistant annotations retain model_proposal source and no fabricated human/AB confirmations.',
               'Freeze A annotations before reading candidate/baseline predictions.',
               'The historical strict human AB gold gate is not invoked or weakened.'])
    target = root / LOCK
    if target.exists():
        old = json.loads(text_bytes(target))
        if old['files_sha256_lf'] != hashes or old['code_commit'] != COMMIT:
            raise ValueError('Existing C2 lock differs')
        return old
    target.write_bytes(json_bytes(lock))
    return lock


def selected_texts(root, selected, bindings):
    validate_scope(selected)
    by_id = {r['paper_id']: r for r in selected}
    texts, papers = {}, {}
    # Only the three CVPR manifests/tables; ICCV table contents remain unopened.
    for binding in bindings:
        if 'snapshot_id' not in binding or not any('/' + e.lower() + '/' in binding['path'] for e in EDITIONS):
            continue
        raw = text_bytes(local(root, binding['path']))
        manifest = json.loads(raw)
        if digest(raw) != binding['sha256'] or manifest['snapshot_id'] != binding['snapshot_id']:
            raise ValueError('Locked CVPR H5 manifest changed')
        for name in ('papers.jsonl', 'text_versions.jsonl'):
            entries = [f for f in manifest['files'] if Path(f['path']).name == name]
            if len(entries) != 1:
                raise ValueError('Missing text table')
            entry = entries[0]
            raw_hash, lf_hash, count = hashlib.sha256(), hashlib.sha256(), 0
            with local(root, entry['path']).open('rb') as stream:
                for raw_line in stream:
                    raw_hash.update(raw_line)
                    lf_hash.update(raw_line.replace(b'\r\n', b'\n'))
                    if not raw_line.strip():
                        continue
                    count += 1
                    line = raw_line.decode('utf-8-sig')
                    pid = top_level_paper_id(line)
                    if pid not in by_id:
                        continue
                    record = json.loads(line)
                    if name == 'papers.jsonl':
                        if pid in papers:
                            raise ValueError('Duplicate selected paper')
                        papers[pid] = record
                    else:
                        for field in ('title', 'abstract'):
                            if record['text_version_id'] == by_id[pid][field + '_text_version_id']:
                                key = (field, pid)
                                if key in texts:
                                    raise ValueError('Duplicate selected text')
                                texts[key] = dict(record, field_name=field)
            if entry['sha256'] not in (raw_hash.hexdigest(), lf_hash.hexdigest()) or count != entry['record_count']:
                raise ValueError('Locked CVPR table changed')
    if set(papers) != set(by_id) or set(texts) != {(f, pid) for pid in by_id for f in ('title', 'abstract')}:
        raise ValueError('Incomplete authorized title/abstract bindings')
    result = []
    for item in selected:
        pid = item['paper_id']
        for field in ('title', 'abstract'):
            text = texts[(field, pid)]
            if papers[pid][field] != text['normalized_text'] or papers[pid][field + '_text_version_id'] != text['text_version_id']:
                raise ValueError('Paper/text mismatch')
            validate_span(dict(text, start_char=0, end_char=len(text['normalized_text']), evidence_text=text['normalized_text']), by_id, texts)
            result.append(dict(text, venue_edition=item['venue_edition'], source_url=papers[pid].get('cvf_url')))
    return result


def prepare(root=ROOT):
    root = Path(root)
    lock = lock_candidate(root)
    audit = root / AUDIT
    selected = verify_sample_files(audit, audit, audit / 'exposure_receipt.json')
    selected = sorted((r for r in selected if r['split'] == 'holdout' and r['venue_edition'] in EDITIONS),
                      key=lambda r: (r['venue_edition'], r['paper_id']))
    validate_scope(selected)
    protocol = json.loads(text_bytes(audit / 'protocol.json'))
    texts = selected_texts(root, selected, protocol['input_bindings'])
    inventory = [dict(paper_index=i, **{k: r[k] for k in ('paper_id', 'venue_edition', 'title_text_version_id',
        'title_sha256', 'abstract_text_version_id', 'abstract_sha256')}) for i, r in enumerate(selected, 1)]
    cards = []
    for row in inventory:
        cards.append(f"<article><h2>{row['paper_index']}. {row['venue_edition']}</h2>")
        for field in ('title', 'abstract'):
            text = next(t for t in texts if t['paper_id'] == row['paper_id'] and t['field_name'] == field)
            cards.append('<h3>' + field + '</h3><pre>' + html.escape(text['normalized_text']) + '</pre>')
        cards.append('</article>')
    files = {'holdout_inventory_A.csv': csv_bytes(inventory, tuple(inventory[0])),
             'texts_A_holdout.jsonl': b''.join(json.dumps(r, ensure_ascii=False, sort_keys=True).encode() + b'\n' for r in texts),
             'reading_A_holdout.html': ('<!doctype html><meta charset="utf-8"><title>A: 30 CVPR hold-out</title><style>body{max-width:1000px;margin:2rem auto;font:16px system-ui}pre{white-space:pre-wrap;font:inherit}article{border-bottom:1px solid #aaa}</style><h1>A — 30 CVPR hold-out</h1><p>Title/abstract only; no predictions or B labels.</p>' + ''.join(cards)).encode()}
    files['scope_manifest.json'] = json_bytes(dict(papers=30, text_records=60, candidate_commit=COMMIT,
        candidate_lock=LOCK, lock_sha256_lf=digest(text_bytes(root / LOCK)),
        files_sha256_lf={name: digest(body) for name, body in files.items()},
        prediction_content_read=False, B_labels_read=False, ICCV_holdout_text_read=False,
        annotation_source='model_proposal', official_gold=False))
    publish_new(root / OUTPUT, files)
    return dict(papers=30, text_records=60, output=OUTPUT, locked_commit=lock['code_commit'])


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(prepare()))
