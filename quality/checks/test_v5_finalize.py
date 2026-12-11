"""V5 integration pins and conservative combined hold-out denominators."""
import importlib
import json
import subprocess
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from hashlib import sha256


def api():
    try:
        return importlib.import_module('src.trend.v5_release')
    except ModuleNotFoundError:
        raise AssertionError('V5 integration adapter is not implemented')


class V5FinalizeTests(unittest.TestCase):
    def fixture(self, root):
        paths = ['config/a_slm_inference_v1.json', 'config/a_h7_freeze_v1.json', 'config/a_h7_runtime_patch_v1.json']
        pins = {}
        for p in paths:
            path = root / p
            path.parent.mkdir(parents=True, exist_ok=True)
            body = (json.dumps({'fixture': p}) + '\n').encode()
            path.write_bytes(body)
            pins[p] = sha256(body).hexdigest()
        return dict(provenance_pins=pins), dict(inference_sha256=pins[paths[0]])

    def test_missing_legacy_summary_keys_use_explicit_pins_without_rewriting_h7(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cfg, summary = self.fixture(root)
            before = dict(summary)
            sources = {}
            api().verify_provenance(root, cfg, summary, sources)
            self.assertEqual(summary, before)
            self.assertEqual(sources, cfg['provenance_pins'])

    def test_changed_protocol_or_conflicting_summary_hash_is_rejected(self):
        for mode in ('file', 'summary'):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                cfg, summary = self.fixture(root)
                if mode == 'file':
                    (root / 'config/a_h7_freeze_v1.json').write_bytes(b'{}\n')
                else:
                    summary['freeze_sha256'] = '0' * 64
                with self.assertRaises(ValueError):
                    api().verify_provenance(root, cfg, summary, {})

    def test_verify_never_rebuilds_pins_or_writes_derived_inputs(self):
        module = api()
        with patch.object(module, 'prepare_h10a_config', side_effect=AssertionError('verify must not write')), \
             patch.object(module, 'seal_h9', side_effect=AssertionError('verify must not write')), \
             patch.object(module, 'prepare_queries', side_effect=AssertionError('verify must not write')), \
             patch.object(module, 'h10a', return_value={'passed': True}), \
             patch.object(module, 'h11', return_value={'passed': True}), \
             patch.object(module, 'h10b', return_value={'passed': True}):
            result = module.run(Path('.'), 'verify')
        self.assertTrue(all(value['passed'] for value in result.values()))

    def test_combined_precision_retains_both_uncertain_predictions(self):
        A = dict(metrics=dict(v5=dict(tp=21, fp=1, uncertain_predictions=1)))
        B = dict(precision=dict(overall=dict(correct=19, wrong=3, uncertain=1)))
        result = api().combined_quality(A, B)
        self.assertEqual((result['correct'], result['wrong'], result['uncertain'], result['total_predicted']), (40, 4, 2, 46))
        self.assertAlmostEqual(result['precision_conservative'], 40 / 46)
        self.assertAlmostEqual(result['precision_excluding_uncertain'], 40 / 44)
        self.assertFalse(result['target_90_conservative_met'])


class ReleaseSafetyTests(unittest.TestCase):
    def test_embedding_config_retains_lf_with_windows_checkout_filters(self):
        root = Path(__file__).resolve().parents[2]
        filtered = subprocess.check_output(['git', '-c', 'core.autocrlf=true', 'cat-file', '--filters', 'HEAD:config/b_embed_v5.json'], cwd=root)
        self.assertNotIn(b'\r\n', filtered)

    def locked_fixture(self, root):
        expected = dict(project_id='p', snapshot_id='v5', content_sha256='good')
        path = root / 'outputs/trend/v5/snapshot_check.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(expected))
        return expected

    def test_load_rejects_wrong_disk_snapshot_before_connect_or_write(self):
        from src.integration.v5_finalize import load_database
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = self.locked_fixture(root)
            with patch('src.graph.load_neo4j.read_snapshot', return_value=({'snapshot_id': 'other'}, [], [])), \
                 patch('src.graph.load_neo4j.credentials', return_value=('bolt://local', 'u', 'p')), \
                 patch('neo4j.GraphDatabase.driver', side_effect=AssertionError('must reject before DB connect')), \
                 patch('src.graph.load_neo4j.load') as load:
                with self.assertRaises(ValueError):
                    load_database(root)
                load.assert_not_called()

    def test_load_protects_foreign_nonpaper_nodes(self):
        from src.integration.v5_finalize import load_database
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = self.locked_fixture(root)
            driver = MagicMock()
            driver.__enter__.return_value = driver
            session = driver.session.return_value.__enter__.return_value
            session.run.side_effect = lambda query, **kwargs: [] if ':Paper' in query else [{'snapshot_id': None}]
            with patch('src.graph.load_neo4j.read_snapshot', return_value=(expected, [], [])), \
                 patch('src.graph.load_neo4j.content_hash', return_value='good'), \
                 patch('src.graph.load_neo4j.credentials', return_value=('bolt://local', 'u', 'p')), \
                 patch('neo4j.GraphDatabase.driver', return_value=driver), \
                 patch('src.graph.load_neo4j.load', return_value=expected) as load:
                with self.assertRaises(ValueError):
                    load_database(root)
                load.assert_not_called()

    def test_load_rejects_unsupported_database(self):
        from src.integration.v5_finalize import load_database
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'NEO4J_DATABASE': 'other'}):
            root = Path(directory)
            self.locked_fixture(root)
            with patch('src.graph.load_neo4j.credentials', return_value=('bolt://local', 'u', 'p')), \
                 patch('neo4j.GraphDatabase.driver', side_effect=AssertionError('must reject unsupported database')):
                with self.assertRaises(ValueError):
                    load_database(root)

    def test_v5_rag_blocks_mixed_or_empty_db_before_live_query(self):
        from src.rag.data import Store, Missing
        for total, matching in [(2, 1), (0, 0)]:
            with self.subTest(total=total), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'config').mkdir()
                (root / 'queries').mkdir()
                (root / 'queries/trend_q1b.cypher').write_text('RETURN 1')
                (root / 'sna.json').write_text(json.dumps(dict(snapshot=dict(project_id='p', snapshot_id='v5'))))
                (root / 'config/active_release.json').write_text(json.dumps(dict(default='v5', releases=dict(v5=dict(name='v5', sna_summary='sna.json')))))
                runner = MagicMock(return_value=[dict(total=total, matching=matching)])
                store = Store(dict(use_fixtures=False, columns={}, project_id='p'), root=root, runner=runner)
                with patch.dict(os.environ, {'MXH_RELEASE': 'v5'}), self.assertRaises(Missing):
                    store.query('trend_q1b')
                self.assertTrue(all(c.args[0] != 'trend_q1b' for c in runner.call_args_list))


class ActivationTests(unittest.TestCase):
    def test_activation_requires_passing_same_snapshot_receipts(self):
        from src.integration.v5_finalize import activation_check
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / 'outputs/trend/v5/finalization'
            base.mkdir(parents=True)
            expected = dict(snapshot_id='v5', content_sha256='hash')
            with self.assertRaises((OSError, ValueError)):
                activation_check(root, expected)
            rag = dict(expected, passed=True, content_unchanged=True,
                       summary=dict(n=20, auto_correct=19, sources_ok=20, not_scored=0, any_fixture=False), model_calls=0)
            smoke = dict(expected, passed=True, model_calls=0)
            (base / 'rag_receipt.json').write_text(json.dumps(rag))
            (base / 'app_smoke.json').write_text(json.dumps(smoke))
            activation_check(root, expected)
            for change in [dict(snapshot_id='v4'), dict(passed=False), dict(content_sha256='stale')]:
                (base / 'app_smoke.json').write_text(json.dumps(dict(smoke, **change)))
                with self.assertRaises(ValueError):
                    activation_check(root, expected)


if __name__ == '__main__':
    unittest.main()
