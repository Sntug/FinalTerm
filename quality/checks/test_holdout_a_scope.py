"""Synthetic scope checks for the simplified A CVPR hold-out export."""
import importlib
import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch


class HoldoutScopeTests(unittest.TestCase):
    def api(self):
        try:
            return importlib.import_module('src.gold.topic_coverage_holdout_a')
        except ModuleNotFoundError:
            self.fail('A hold-out scope reader is not implemented')

    def rows(self):
        return [dict(paper_id=f'cvf:CVPR{year}:unit-{i}', venue_edition=f'CVPR{year}', split='holdout',
                     v4_has_topic=i >= 5) for year in (2024, 2025, 2026) for i in range(10)]

    def test_exact_thirty_cvpr_with_original_strata(self):
        self.api().validate_scope(self.rows())

    def test_iccv_and_dev_are_rejected(self):
        for field, value in [('venue_edition', 'ICCV2025'), ('split', 'dev')]:
            rows = self.rows()
            rows[0][field] = value
            with self.assertRaises(ValueError):
                self.api().validate_scope(rows)

    def test_duplicate_missing_and_wrong_strata_are_rejected(self):
        rows = self.rows()
        variants = [rows[:-1], rows + rows[:1], [dict(r, v4_has_topic=False) for r in rows]]
        for variant in variants:
            with self.assertRaises(ValueError):
                self.api().validate_scope(variant)

    def test_nonselected_text_is_not_fully_decoded(self):
        api = self.api()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            selected = self.rows()
            papers, texts = [], []
            value = 'Méthode 🧪'
            digest = api.digest(value.encode())
            for row in selected:
                pid = row['paper_id']
                paper = dict(paper_id=pid)
                for field in ('title', 'abstract'):
                    version = field + ':' + pid
                    row[field + '_text_version_id'] = version
                    row[field + '_sha256'] = digest
                    paper[field] = value
                    paper[field + '_text_version_id'] = version
                    texts.append(dict(paper_id=pid, normalized_text=value, text_version_id=version, normalized_text_sha256=digest))
                papers.append(paper)
            base = root / 'data/processed/cvpr2024'
            base.mkdir(parents=True)
            files = []
            for name, records in [('papers.jsonl', papers), ('text_versions.jsonl', texts)]:
                sentinel = dict(paper_id='cvf:ICCV2025:excluded', secret='NEVER_DECODE_NONSELECTED')
                body = b''.join(json.dumps(r).encode() + b'\n' for r in [sentinel, *records])
                path = base / name
                path.write_bytes(body)
                files.append(dict(path=path.relative_to(root).as_posix(), sha256=api.digest(body), record_count=len(records) + 1))
            raw = api.json_bytes(dict(snapshot_id='fixture', files=files))
            path = base / 'snapshot_manifest.json'
            path.write_bytes(raw)
            bindings = [dict(path=path.relative_to(root).as_posix(), snapshot_id='fixture', sha256=api.digest(raw)),
                        dict(path='data/processed/iccv2025/UNOPENED.json', snapshot_id='excluded', sha256='irrelevant')]
            real_loads = json.loads
            def guarded(value, *args, **kwargs):
                if 'NEVER_DECODE_NONSELECTED' in str(value):
                    raise AssertionError('Nonselected payload decoded')
                return real_loads(value, *args, **kwargs)
            with patch.object(api.json, 'loads', side_effect=guarded):
                self.assertEqual(len(api.selected_texts(root, selected, bindings)), 60)


if __name__ == '__main__':
    unittest.main()
