"""Keep the complete graph visible and the original v5 quality record intact."""
import json
import os
from pathlib import Path
import unittest

class V5DemoMergeTests(unittest.TestCase):
    def test_home_keeps_complete_graph_and_original_quality_record(self):
        from streamlit.testing.v1 import AppTest
        root = Path(__file__).resolve().parents[2]
        previous = os.environ.get('MXH_RELEASE')
        os.environ['MXH_RELEASE'] = 'v5'
        try:
            app = AppTest.from_file(str(root / 'app/Home.py'), default_timeout=180).run(timeout=180)
        finally:
            if previous is None:
                os.environ.pop('MXH_RELEASE', None)
            else:
                os.environ['MXH_RELEASE'] = previous
        self.assertEqual(list(app.exception), [])
        manifest = json.loads((root / 'data/processed/mxh_cv_trend_v5/graph/snapshot_manifest.json').read_text('utf8'))
        captions = '\n'.join(item.value for item in app.caption)
        self.assertIn(f"{manifest['node_count']:,}/{manifest['node_count']:,}", captions)
        self.assertIn(f"{manifest['edge_count']:,}/{manifest['edge_count']:,}", captions)
        quality = json.loads((root / 'outputs/trend/v5/final_quality_summary.json').read_text('utf8'))
        self.assertEqual((quality['correct'], quality['total_predicted']), (40, 46))
        self.assertNotIn('Cách đọc số liệu và phạm vi kết luận', [item.label for item in app.expander])
        self.assertEqual(len(app.get('iframe')), 1)

    def test_v5_group_page_counts_match_selected_snapshot(self):
        from streamlit.testing.v1 import AppTest
        from app.lib.data import load_table
        root = Path(__file__).resolve().parents[2]
        previous = os.environ.get('MXH_RELEASE')
        os.environ['MXH_RELEASE'] = 'v5'
        try:
            original = load_table('topic_leaders')
            original = original[(original.venue_edition == 'CVPR2026') & (original.topic_id == 'task:3d-reconstruction')]
            original = original.dropna(subset=['community_id']).set_index('community_id')
            self.assertGreater(len(original), 0)
            app = AppTest.from_file(str(root / 'app/Home.py'), default_timeout=180)
            app.switch_page('pages/2b_Nhom.py')
            app.query_params.update(edition='CVPR2026', topic='task:3d-reconstruction', community=str(original.index[0]))
            app.run(timeout=180)
            self.assertEqual(list(app.exception), [])
            frame = next(d.value for d in app.dataframe if 'Bài có chủ đề' in d.value.columns)
            self.assertEqual(set(frame['Nhóm']), set(original.index))
            for row in frame.to_dict('records'):
                self.assertEqual(row['Bài có chủ đề'], int(original.loc[row['Nhóm'], 'n_papers']))
                self.assertEqual(row['Tổng bài của nhóm'], int(original.loc[row['Nhóm'], 'n_group_papers']))
        finally:
            if previous is None:
                os.environ.pop('MXH_RELEASE', None)
            else:
                os.environ['MXH_RELEASE'] = previous
