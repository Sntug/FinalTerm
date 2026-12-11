"""Full graph remains complete while layout and client state are reusable."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from app.test_ui_experience import graph_fixture
from app.lib.full_graph import build_full_network, full_graph_html
from app.lib.subgraph import build_network, subgraph_html

class GraphCacheUiTests(unittest.TestCase):
    def test_full_graph_has_fixed_positions_and_keeps_edges_for_selection(self):
        graph=graph_fixture()
        net=build_full_network(graph)
        self.assertFalse(net.options['physics'].get('enabled',True))
        self.assertEqual({n['id'] for n in net.nodes},set(graph.nodes))
        self.assertTrue(all('x' in n and 'y' in n for n in net.nodes))
        self.assertEqual(len(net.edges),sum(map(len,graph.outgoing.values())))
        self.assertTrue(all(e.get('hidden') for e in net.edges))

    def test_full_html_is_cached_and_browser_view_is_snapshot_scoped(self):
        from app.lib import full_graph
        full_graph_html.clear()
        real=full_graph.build_full_network
        with patch.object(full_graph,'build_full_network',wraps=real) as builder:
            html=full_graph_html('snapshot-test-1',graph_fixture())
            self.assertEqual(html,full_graph_html('snapshot-test-1',graph_fixture()))
            self.assertEqual(builder.call_count,1)
            html2=full_graph_html('snapshot-test-2',graph_fixture())
            self.assertEqual(builder.call_count,2)
        self.assertTrue('sessionStorage' in html)
        self.assertTrue('snapshot-test-1' in html)
        self.assertTrue('snapshot-test-2' in html2)
        self.assertIn('Hiện toàn bộ cạnh',html)

    def test_popular_chart_has_no_wilson_error_bars_or_hover(self):
        from app.a.ui import popular_chart
        rows=[dict(topic_name='Topic',share=.2,x=20,n=100,wilson95_high=.3,wilson95_low=.1)]
        with patch('app.a.ui.st.plotly_chart') as plot:
            popular_chart(rows,'CVPR2026')
        fig=plot.call_args.args[0]
        self.assertFalse(fig.data[0].error_x.to_plotly_json())
        self.assertNotIn('Wilson',fig.to_json())
        self.assertEqual(list(fig.data[0].x),[20])

    def test_collaboration_weights_are_available_for_collision_aware_labels(self):
        records=[dict(id='a',name='A',label='Author'),dict(id='b',name='B',label='Author'),dict(source='a',target='b',type='COAUTHORED_WITH',weight=5)]
        net=build_network(records)
        self.assertTrue(net.edges[0].get('weightLabel'))
        self.assertEqual(net.edges[0]['weight'],5)
        self.assertIn('installWeightLabels',subgraph_html(records))

    def test_sidebar_and_popular_page_hide_removed_explanations(self):
        from streamlit.testing.v1 import AppTest
        root=Path(__file__).resolve().parents[1]
        app=AppTest.from_file(str(root/'app/Home.py'),default_timeout=180)
        app.switch_page('pages/1_Xu_huong.py').run(timeout=180)
        self.assertEqual(list(app.exception),[])
        self.assertFalse(any('Trên điện thoại' in c.value for c in app.sidebar.caption))
        self.assertNotIn('Cách tính và độ chắc chắn',[e.label for e in app.expander])
        self.assertNotIn('Khoảng ước lượng 95%', app.tabs[0].dataframe[0].value.columns)
