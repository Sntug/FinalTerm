"""Export adapter: exact evidence, null provenance, corpus completeness, graph compatibility."""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import unittest
import tempfile
from src.nlp.v5_dev import save_csv, save_lines

from src.collect.common import REPO_ROOT
from test_a4_nlp import fixture
from .v5_coverage import V5Extractor


def api():
    try:
        return importlib.import_module('src.nlp.v5_export')
    except ModuleNotFoundError:
        raise AssertionError('Full-corpus v5 exporter is not implemented')


class V5ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = V5Extractor(json.loads((REPO_ROOT / 'config/a_trend_dictionary_v5.json').read_text('utf8')), 'blank')

    def fixture(self):
        original = fixture(title='Image Generation via Transformer', abstract='We evaluate on COCO. We propose NovelNet.')
        paper = original['papers.jsonl'][0]
        by_id = {t['text_version_id']: t for t in original['text_versions.jsonl']}
        def row(field, surface, eid, label, relation, rule):
            text = by_id[paper[field + '_text_version_id']]
            start = text['normalized_text'].index(surface)
            return dict(paper_id=paper['paper_id'], field_name=field, text_version_id=text['text_version_id'],
                normalized_text_sha256=text['normalized_text_sha256'], start_char=start, end_char=start + len(surface),
                evidence_text=surface, entity_id=eid, entity_type=label, relation_type=relation, rule_id=rule)
        predictions = [row('title', 'Image Generation', 'task:image-generation', 'Task', 'STUDIES_TASK', 'v5-title-studied-task'),
                       row('title', 'Transformer', 'method:transformer', 'Method', 'USES_METHOD', 'b5-method-title'),
                       row('abstract', 'COCO', 'dataset:coco', 'Dataset', 'EVALUATED_ON', 'v5-dataset-current-evaluation')]
        mentions = [row('abstract', 'NovelNet', '', 'Method', '', 'slm-dev-entity-role')]
        return original, predictions, mentions

    def test_title_abstract_and_null_review_are_contract_valid(self):
        original, predictions, mentions = self.fixture()
        before = deepcopy(predictions)
        data = api().make_tables(original, predictions, mentions, self.engine)
        self.assertEqual(len(data['edges.csv']), 3)
        self.assertEqual(len(data['needs_review.csv']), 1)
        self.assertIsNone(data['needs_review.csv'][0]['entity_id'])
        self.assertEqual(data['needs_review.csv'][0]['candidate_ids'], [])
        self.assertEqual(len(data['evidence.jsonl']), 4)
        self.assertTrue(any(e['rule_id'].startswith('a4-task-v5-') for e in data['evidence.jsonl']))
        self.assertEqual(predictions, before, 'Adapter must not change frozen predictions')

    def test_stale_hash_or_wrong_source_span_is_rejected(self):
        for name, value in [('normalized_text_sha256', '0' * 64), ('evidence_text', 'invented')]:
            original, predictions, mentions = self.fixture()
            predictions[0][name] = value
            with self.assertRaises(ValueError):
                api().make_tables(original, predictions, mentions, self.engine)

    def test_unknown_accepted_id_cannot_create_graph_node(self):
        original, predictions, mentions = self.fixture()
        predictions[0]['entity_id'] = 'task:invented'
        with self.assertRaises(ValueError):
            api().make_tables(original, predictions, mentions, self.engine)

    def test_corpus_quota_duplicate_and_missing_papers(self):
        rows = [dict(paper_id=e + ':' + str(n), venue_edition=e) for e in
            ('CVPR2024', 'CVPR2025', 'CVPR2026', 'ICCV2023', 'ICCV2025') for n in range(350)]
        api().validate_inventory(rows)
        for bad in (rows[:-1], [*rows[:-1], rows[0]]):
            with self.assertRaises(ValueError):
                api().validate_inventory(bad)

    def test_subset_comparison_includes_previously_zero_prediction_papers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p1 = dict(paper_id='p1', relation_type='STUDIES_TASK', entity_id='task:image-generation')
            p2 = dict(paper_id='p2', relation_type='STUDIES_TASK', entity_id='task:image-generation')
            save_lines(root / 'pred.jsonl', [p1])
            save_csv(root / 'inventory.csv', [dict(paper_id='p1'), dict(paper_id='p2')], ['paper_id'])
            with self.assertRaises(ValueError):
                api().verify_subset(root, [p1, p2], 'pred.jsonl', 1, 'inventory.csv', 2)


if __name__ == '__main__':
    unittest.main()
