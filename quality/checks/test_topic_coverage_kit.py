"""Synthetic safety checks for a prediction-free dev annotation kit."""
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from src.gold.topic_coverage import digest,json_bytes

def api():
    try:return importlib.import_module('src.gold.topic_coverage_kit')
    except ModuleNotFoundError as exc:raise AssertionError('dev kit not implemented') from exc

class DevKitTests(unittest.TestCase):
    def fixture(self,root):
        pid='cvf:CVPR2024:synthetic';value='Méthode 🧪 uses diffusion.';sha=digest(value.encode())
        sample=[dict(paper_id=pid,venue_edition='CVPR2024',split='dev',title_text_version_id='text:v2:title',abstract_text_version_id='text:v2:abstract',title_sha256=sha,abstract_sha256=sha)]
        paper=dict(paper_id=pid,title=value,abstract=value,title_text_version_id='text:v2:title',abstract_text_version_id='text:v2:abstract',cvf_url='https://example.invalid/dev')
        texts=[dict(paper_id=pid,text_version_id='text:v2:'+f,normalized_text=value,normalized_text_sha256=sha,source_record_id='source:fixture',field_path=f,normalization_version='nfc-ws-1') for f in ('title','abstract')]
        # Non-dev rows intentionally lack fields: they must be filtered before access.
        records={'papers.jsonl':[dict(title='DO_NOT_DECODE_HOLDOUT with nested {"paper_id": "'+pid+'"}',paper_id='synthetic:holdout'),paper], 'text_versions.jsonl':[dict(title='DO_NOT_DECODE_HOLDOUT with nested {"paper_id": "'+pid+'"}',paper_id='synthetic:holdout'),*texts]}
        files=[]
        for name,rows in records.items():
            body=b''.join(json.dumps(r,ensure_ascii=False).encode()+b'\n' for r in rows);(root/name).write_bytes(body);files.append(dict(path=name,sha256=digest(body),record_count=len(rows)))
        raw=json_bytes(dict(files=files,snapshot_id='snapshot:fixture'));(root/'snapshot_manifest.json').write_bytes(raw)
        return sample,[dict(path='snapshot_manifest.json',sha256=digest(raw),snapshot_id='snapshot:fixture')]
    def test_selected_text_only_and_unicode_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sample,bindings=self.fixture(root);texts=api().selected_texts(root,sample,bindings)
            self.assertEqual(len(texts),2);self.assertEqual({r['paper_id'] for r in texts},{sample[0]['paper_id']})
            self.assertEqual(texts[0]['normalized_text'],'Méthode 🧪 uses diffusion.')
    def test_holdout_split_rejected_before_any_text_read(self):
        with self.assertRaises(ValueError):api().selected_texts(Path('nonexistent'),[dict(paper_id='x',split='holdout')],[])
    def test_non_dev_payload_never_reaches_full_json_decoder(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sample,bindings=self.fixture(root);real_loads=json.loads
            def guarded(value,*args,**kwargs):
                if 'DO_NOT_DECODE_HOLDOUT' in str(value):raise AssertionError('Non-dev payload decoded')
                return real_loads(value,*args,**kwargs)
            with patch.object(api().json,'loads',side_effect=guarded):
                self.assertEqual(len(api().selected_texts(root,sample,bindings)),2)
    def test_stale_selected_hash_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sample,bindings=self.fixture(root);sample[0]['title_sha256']='f'*64
            with self.assertRaises(ValueError):api().selected_texts(root,sample,bindings)
    def test_changed_config_or_reference_dictionary_blocks_kit(self):
        for target in ('config.json','config/a_trend_dictionary_v4.json'):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as d:
                root=Path(d);(root/'config').mkdir();dictionary=b'{"tasks":[],"methods":[],"datasets":[]}\n'
                (root/'config/a_trend_dictionary_v4.json').write_bytes(dictionary)
                config=json_bytes(dict(baseline=dict(file_hashes={'config/a_trend_dictionary_v4.json':digest(dictionary)})))
                (root/'config.json').write_bytes(config);protocol=dict(config_path='config.json',config_sha256=digest(config))
                api().verify_reference_inputs(root,protocol)
                (root/target).write_bytes(b'{}\n')
                with self.assertRaises(ValueError):api().verify_reference_inputs(root,protocol)
    def test_forms_start_blank_and_require_both_fields(self):
        rows=[dict(paper_id='cvf:CVPR2024:one',venue_edition='CVPR2024'),dict(paper_id='cvf:ICCV2025:two',venue_edition='ICCV2025')]
        forms=api().blank_forms(rows)
        self.assertEqual(len(forms['annotations_A_dev.csv'].decode().splitlines()),1)
        tracking=[json.loads(x) for x in forms['tracking_A_dev.jsonl'].decode().splitlines()]
        self.assertEqual([r['assignment'] for r in tracking],['primary','cross_review'])
        self.assertTrue(all(r['complete'] is False and r['source'] is None and r['annotation_count'] is None for r in tracking))
        self.assertTrue(all(r['fields']==['title','abstract'] and r['confirmed_by']==[] for r in tracking))

if __name__=='__main__':unittest.main()
