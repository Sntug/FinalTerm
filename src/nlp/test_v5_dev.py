"""Meaningful dev-runner guards and diagnostic denominator tests (synthetic only)."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from .v5_dev import evaluate, load_dev, save_csv, save_lines, verify_dictionary_mapping


class DevScopeTests(unittest.TestCase):
    def test_dictionary_checksum_accepts_checkout_line_endings_but_rejects_edits(self):
        raw = b'{\n"version": "v5"\n}\n'
        mapping = dict(dictionary_sha256=hashlib.sha256(raw).hexdigest())
        verify_dictionary_mapping(raw, mapping)
        verify_dictionary_mapping(raw.replace(b'\n', b'\r\n'), mapping)
        with self.assertRaisesRegex(ValueError, 'Dictionary differs'):
            verify_dictionary_mapping(raw.replace(b'v5', b'v6'), mapping)

    def test_incomplete_inventory_is_rejected_without_reading_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            save_csv(root / 'dev_inventory_A.csv', [], ['paper_id', 'venue_edition'])
            save_lines(root / 'texts_A_dev.jsonl', [])
            with self.assertRaisesRegex(ValueError, '100 dev'):
                load_dev(root, Path('.'))

    def test_exact_100_inputs_reject_corrupt_text_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inventory, texts = [], []
            digest = hashlib.sha256(b'unit').hexdigest()
            for n in range(100):
                pid = 'unit-' + str(n)
                inventory.append(dict(paper_id=pid, venue_edition='edition-' + str(n // 20),
                    title_sha256=digest, abstract_sha256=digest,
                    title_text_version_id='title-' + pid, abstract_text_version_id='abstract-' + pid))
                for field in ('title', 'abstract'):
                    texts.append(dict(paper_id=pid, field_name=field, normalized_text='unit',
                        normalized_text_sha256=digest, text_version_id=field + '-' + pid))
            texts[-1]['normalized_text'] = 'changed'
            save_csv(root / 'dev_inventory_A.csv', inventory, list(inventory[0]))
            save_lines(root / 'texts_A_dev.jsonl', texts)
            with self.assertRaisesRegex(ValueError, 'binding mismatch'):
                load_dev(root, Path('.'))


class DiagnosticTests(unittest.TestCase):
    def test_null_backlog_uncertain_and_common_catalog_are_separate(self):
        def ref(rid, eid, decision='accept'):
            return dict(record_id=rid, paper_id='p', relation_type='STUDIES_TASK',
                        final_entity_id=eid, final_decision=decision)
        refs = [ref('old', 'task:old'), ref('new', None), ref('backlog', None), ref('uncertain', 'task:pending', 'uncertain')]
        mapping = dict(proposal_mappings=[dict(record_id='new', entity_id='task:new')])
        def pred(eid):
            return dict(paper_id='p', relation_type='STUDIES_TASK', entity_id=eid)
        papers = [dict(paper_id='p', normalized_text='body', venue_edition='edition')]
        titles = {'p': dict(normalized_text='title')}
        v4 = [pred('task:old')]
        v5 = [pred('task:old'), pred('task:new'), pred('task:pending'), pred('task:other-old')]
        metrics, _, diagnostics, backlog, _, accepted = evaluate(refs, mapping, v4, v5, papers, titles,
            {'task:old', 'task:other-old', 'task:pending'})
        self.assertEqual(len(accepted), 2)
        self.assertEqual(len(backlog), 1)
        self.assertEqual(metrics['v5']['expanded']['tp'], 2)
        self.assertEqual(metrics['v5']['expanded']['fp'], 1)
        self.assertEqual(metrics['v5']['uncertain_predictions_excluded'], 1)
        self.assertEqual(metrics['v5']['common_known_ids']['fp'], 1)
        self.assertFalse(any(d['entity_id'] == 'task:pending' for d in diagnostics))


if __name__ == '__main__':
    unittest.main()
