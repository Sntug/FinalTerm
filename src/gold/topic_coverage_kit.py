"""Build A's blank C1 kit from locked dev IDs; never export non-dev text or predictions."""
import argparse
from collections import Counter
import html
import hashlib
import json
from pathlib import Path

from .topic_coverage import (ROOT, digest, text_bytes, json_bytes, csv_bytes, local,
    read_rows, load_preflight, verify_sample_files, publish_new)
from .topic_coverage_eval import validate_span

AUDIT = 'outputs/trend/v5/audit/c0_r2'
OUTPUT = 'outputs/trend/v5/audit/c1_dev_A'
ANNOTATION_FIELDS = ('paper_id','relation_type','entity_id','canonical_name','entity_type','field_name',
    'start_char','end_char','evidence_text','text_version_id','normalized_text_sha256',
    'annotator','source','decision','reason')


def top_level_paper_id(line):
    """Decode only top-level keys and the ID scalar; skip other JSON values lexically."""
    decoder = json.JSONDecoder()
    i = 0
    while i < len(line) and line[i].isspace(): i += 1
    if i >= len(line) or line[i] != '{': raise ValueError('Expected JSON object')
    i += 1
    while i < len(line):
        while i < len(line) and (line[i].isspace() or line[i] == ','): i += 1
        if i >= len(line) or line[i] == '}': break
        key, i = decoder.raw_decode(line,i)
        while i < len(line) and line[i].isspace(): i += 1
        if i >= len(line) or line[i] != ':': raise ValueError('Missing JSON colon')
        i += 1
        while i < len(line) and line[i].isspace(): i += 1
        if key == 'paper_id':
            value, _ = decoder.raw_decode(line,i)
            if not isinstance(value,str): raise ValueError('Invalid paper ID')
            return value
        depth = 0; quoted = False; escaped = False
        while i < len(line):
            char = line[i]
            if quoted:
                if escaped: escaped = False
                elif char == chr(92): escaped = True
                elif char == '"': quoted = False
            elif char == '"': quoted = True
            elif char in '[{': depth += 1
            elif char in ']}':
                if depth: depth -= 1
                else: break
            elif char == ',' and depth == 0: break
            i += 1
    raise ValueError('Missing top-level paper_id')


def selected_texts(root, selected, bindings):
    if not selected or any(r.get('split') != 'dev' for r in selected):
        raise ValueError('Only explicitly locked dev papers may be exported')
    by_id = {r['paper_id']:r for r in selected}
    if len(by_id) != len(selected):
        raise ValueError('Duplicate dev ID')
    texts, papers = {}, {}
    for binding in bindings:
        if 'snapshot_id' not in binding:
            continue
        raw = text_bytes(local(root,binding['path']))
        manifest = json.loads(raw)
        if digest(raw) != binding['sha256'] or manifest['snapshot_id'] != binding['snapshot_id']:
            raise ValueError('H5 manifest binding changed')
        for name in ('papers.jsonl','text_versions.jsonl'):
            entries = [f for f in manifest['files'] if Path(f['path']).name == name]
            if len(entries) != 1:
                raise ValueError('Missing/duplicate selected text table')
            entry = entries[0]; path = local(root,entry['path'])
            count = 0; raw_hash = hashlib.sha256(); lf_hash = hashlib.sha256()
            with path.open('rb') as stream:
                for raw_line in stream:
                    raw_hash.update(raw_line); lf_hash.update(raw_line.replace(b'\r\n',b'\n'))
                    if not raw_line.strip():
                        continue
                    line = raw_line.decode('utf-8-sig'); count += 1
                    pid = top_level_paper_id(line)
                    if pid not in by_id:
                        continue  # Other values stay uninterpreted; never fully decode non-dev records.
                    row = json.loads(line)
                    if row['paper_id'] != pid: raise ValueError('Ambiguous top-level paper ID')
                    if name == 'papers.jsonl':
                        if pid in papers:
                            raise ValueError('Duplicate selected paper')
                        papers[pid] = row
                    else:
                        for field in ('title','abstract'):
                            if row['text_version_id'] != by_id[pid][field+'_text_version_id']:
                                continue
                            key = (field,pid)
                            if key in texts:
                                raise ValueError('Duplicate selected text version')
                            texts[key] = dict(row,field_name=field)
            if entry['sha256'] not in (raw_hash.hexdigest(),lf_hash.hexdigest()):
                raise ValueError('H5 table hash changed')
            if count != entry['record_count']:
                raise ValueError('H5 row count changed')
    if set(papers) != set(by_id) or set(texts) != {(f,pid) for pid in by_id for f in ('title','abstract')}:
        raise ValueError('Incomplete dev title/abstract inventory')
    result = []
    for selected_row in selected:
        pid = selected_row['paper_id']
        for field in ('title','abstract'):
            record = texts[field,pid]; value = record['normalized_text']
            if papers[pid][field] != value or papers[pid][field+'_text_version_id'] != record['text_version_id']:
                raise ValueError('Selected paper/text mismatch')
            validate_span(dict(record,start_char=0,end_char=len(value),evidence_text=value),by_id,texts)
            result.append(dict(record,venue_edition=selected_row['venue_edition'],source_url=papers[pid].get('cvf_url')))
    return result


def blank_forms(selected):
    tracking = [dict(paper_id=r['paper_id'],venue_edition=r['venue_edition'],annotator='A',split='dev',
        assignment='primary' if r['venue_edition'].startswith('CVPR') else 'cross_review',
        fields=['title','abstract'],status='not_started',complete=False,confirmed_by=[],source=None,
        title_reviewed=False,abstract_reviewed=False,annotation_count=None,reviewed_at=None,notes='') for r in selected]
    return {'annotations_A_dev.csv':csv_bytes([],ANNOTATION_FIELDS),
        'tracking_A_dev.jsonl':b''.join(json.dumps(r,ensure_ascii=False).encode()+b'\n' for r in tracking),
        'findings_A_dev.csv':csv_bytes([],('paper_id','venue_edition','category','relation_type','entity_id',
            'canonical_name','entity_type','field_name','start_char','end_char','evidence_text',
            'text_version_id','normalized_text_sha256','proposed_fix','source','confirmed_by','notes'))}


def verify_reference_inputs(root, protocol):
    raw = text_bytes(local(root,protocol['config_path']))
    if digest(raw) != protocol['config_sha256']:
        raise ValueError('C0 annotation configuration changed')
    cfg = json.loads(raw)
    path = 'config/a_trend_dictionary_v4.json'
    if digest(text_bytes(local(root,path))) != cfg['baseline']['file_hashes'][path]:
        raise ValueError('Reference dictionary changed')
    return cfg


def build(root=ROOT):
    root = Path(root); audit = local(root,AUDIT)
    selected = verify_sample_files(audit,audit,audit/'exposure_receipt.json')
    selected = sorted((r for r in selected if r['split']=='dev'),key=lambda r:(r['venue_edition'],r['paper_id']))
    if len(selected)!=100 or Counter(r['venue_edition'] for r in selected)!=Counter({e:20 for e in ('CVPR2024','CVPR2025','CVPR2026','ICCV2023','ICCV2025')}):
        raise ValueError('Expected 100 dev papers across five editions')
    protocol,ph,_,_=load_preflight(audit)
    for binding in protocol['input_bindings']:
        if digest(text_bytes(local(root,binding['path']))) != binding['sha256']:
            raise ValueError('C0 input metadata changed')
    cfg = verify_reference_inputs(root,protocol)
    texts = selected_texts(root,selected,protocol['input_bindings'])
    files = blank_forms(selected)
    fields = ('paper_id','venue_edition','assignment','title_text_version_id','title_sha256','abstract_text_version_id','abstract_sha256')
    inventory = [dict(**{k:r[k] for k in fields if k!='assignment'},assignment='primary' if r['venue_edition'].startswith('CVPR') else 'cross_review') for r in selected]
    files['dev_inventory_A.csv'] = csv_bytes(inventory,fields)
    files['texts_A_dev.jsonl'] = b''.join(json.dumps(r,ensure_ascii=False,sort_keys=True).encode()+b'\n' for r in texts)
    dictionary = 'config/a_trend_dictionary_v4.json'
    files['dictionary_v4_reference.json'] = text_bytes(local(root,dictionary))
    files['annotation_protocol.json'] = json_bytes({k:cfg[k] for k in ('scope','annotation','canonical_ids','dataset_version_policy')})
    cards=[]
    for index,row in enumerate(inventory,1):
        cards.append('<article><h2>'+html.escape(str(index)+'. '+row['venue_edition']+' | '+row['assignment'])+'</h2><code>'+html.escape(row['paper_id'])+'</code>')
        for field in ('title','abstract'):
            record=next(t for t in texts if t['paper_id']==row['paper_id'] and t['field_name']==field)
            cards.append('<h3>'+field+'</h3><pre>'+html.escape(record['normalized_text'])+'</pre>')
        cards.append('</article>')
    files['reading_A_dev.html'] = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>A: 100 dev papers</title><style>body{max-width:1000px;margin:2rem auto;font:16px system-ui}article{border-top:1px solid #aaa;padding:1rem}pre{white-space:pre-wrap;font:inherit}code{overflow-wrap:anywhere}</style><h1>A — 100 dev papers</h1><p>60 CVPR primary / 40 ICCV cross review. No predictions or completed labels. Edit the separate CSV and JSONL forms.</p>'+''.join(cards)+'</html>').encode()
    manifest = dict(version='topic-coverage-dev-kit-A-v1',papers=100,title_records=100,abstract_records=100,
        assignments=dict(primary=60,cross_review=40),annotation_rows=0,tracking_not_started=100,
        c0_protocol_sha256=ph,sampling_manifest_sha256=digest(text_bytes(audit/'sampling_manifest.json')),
        dev_ids_sha256=digest(text_bytes(audit/'dev_ids.csv')),dictionary_reference=dictionary,
        code_sha256_lf=digest(text_bytes(Path(__file__))),files_sha256_lf={n:digest(b) for n,b in files.items()},
        non_dev_text_exported=False,non_dev_records_fully_decoded=False,holdout_content_opened=False,predictions_read=False,model_calls=0,
        human_gold_created=False,forms_are_initial_blanks=True,
        limitations=['Dictionary v4 is an ID reference, not a frozen v5 target. Unknown concepts keep entity_id null.',
                     'Tracking/source/confirmations remain unset until actual review. A/B submissions remain independent.',
                     'C0 ID/hash-only holdout metadata is verified for replay; only dev text is exported.'])
    files['package_manifest.json']=json_bytes(manifest)
    return files


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output-dir',default=OUTPUT);args=parser.parse_args()
    files=build();publish_new(local(ROOT,args.output_dir),files)
    print(json.dumps(dict(papers=100,primary=60,cross_review=40,text_records=200,annotation_rows=0,holdout_content_opened=False,output_dir=args.output_dir)))

if __name__=='__main__':main()
