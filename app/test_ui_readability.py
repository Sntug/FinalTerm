"""UI simplification and readable dense subgraphs without changing graph records."""
import re
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from app.lib.subgraph import build_network
from app.lib.theme import THEME
ROOT = Path(__file__).resolve().parents[1]

class ReadableGraphTests(unittest.TestCase):
    def test_hundred_nodes_have_spaced_positions_and_wrapped_names(self):
        records = [dict(id=f'i{i}', label='Institution', name=f'University of Computer Vision Research {i}') for i in range(100)]
        records += [dict(source=f'i{i}', target=f'i{i+1}', type='COLLABORATED_WITH', weight=3) for i in range(99)]
        net = build_network(records, height=430)
        self.assertEqual({n['id'] for n in net.nodes}, {f'i{i}' for i in range(100)})
        self.assertEqual(len(net.edges), 99)
        self.assertTrue(all('x' in n and 'y' in n for n in net.nodes), 'Every node needs a stable display position')
        self.assertGreaterEqual(int(net.height.removesuffix('px')), 930)
        for i, node in enumerate(net.nodes):
            self.assertLessEqual(max(map(len, node['label'].splitlines())), 24)
            self.assertIn('University of Computer Vision Research', node['title'])
            for other in net.nodes[i+1:]:
                self.assertTrue(abs(node['x']-other['x']) >= 150 or abs(node['y']-other['y']) >= 80, 'Names need separate display space')
        self.assertFalse(net.options['physics']['enabled'])
        self.assertLessEqual(max(n['x'] for n in net.nodes)-min(n['x'] for n in net.nodes)+200, 1300/.8)
        self.assertLessEqual(max(n['y'] for n in net.nodes)-min(n['y'] for n in net.nodes)+150, int(net.height.removesuffix('px'))/.8)

    def test_long_real_institution_name_stays_within_three_lines(self):
        name = 'Beijing National Research Center for Information Science and Technology'
        net = build_network([dict(id='i', name=name, label='Institution')])
        self.assertLessEqual(len(net.nodes[0]['label'].splitlines()), 3)
        self.assertIn(name, net.nodes[0]['title'])

    def test_topic_star_keeps_papers_links_and_directed_edges(self):
        records = [dict(id='t',name='Topic',label='Method')]
        for i in range(62):
            records += [dict(id=f'p{i}',name=f'A long paper title about computer vision and image reconstruction {i}',label='Paper',cvf_url=f'https://openaccess.thecvf.com/p{i}'),dict(source=f'p{i}',target='t',type='USES_METHOD')]
        net = build_network(records,height=380)
        self.assertEqual((len(net.nodes),len(net.edges)),(63,62))
        self.assertGreaterEqual(int(net.height.removesuffix('px')),750)
        self.assertTrue(all(e['arrows']=='to' for e in net.edges))
        self.assertTrue(all(n.get('href') for n in net.nodes if n['id']!='t'))
        self.assertTrue(all(len(n['label'].splitlines()) <= 3 for n in net.nodes))

class SimpleViewTests(unittest.TestCase):
    def app(self,page=None):
        app=AppTest.from_file(str(ROOT/'app/Home.py'),default_timeout=180)
        if page:app.switch_page('pages/'+page)
        return app.run(timeout=180)

    def test_trends_have_two_tabs_and_descriptive_changes(self):
        app=self.app('1_Xu_huong.py')
        self.assertEqual(list(app.exception),[])
        self.assertEqual([t.label for t in app.tabs],['Phổ biến','Tăng / giảm'])
        tab=app.tabs[1]
        self.assertFalse(any('bằng chứng' in m.label for m in tab.metric))
        self.assertNotIn('Đọc kết quả tăng / giảm như thế nào?',[e.label for e in tab.expander])
        for frame in tab.dataframe:
            self.assertNotIn('Kết luận',frame.value.columns)
            self.assertNotIn('Kiểm định đã hiệu chỉnh (q)',frame.value.columns)

    def test_change_colors_follow_values_not_significance_labels(self):
        from app.a.ui import delta_chart
        rows=[dict(topic_name='Rise',delta_pp=2,label='giảm có bằng chứng',share_before=.03,share_after=.05),dict(topic_name='Fall',delta_pp=-1,label='tăng có bằng chứng',share_before=.05,share_after=.04)]
        with patch('app.a.ui.st.plotly_chart') as plot:
            delta_chart(rows,'Change')
        figure=plot.call_args.args[0]
        colors=dict(zip(figure.data[0].y,figure.data[0].marker.color))
        self.assertEqual(colors,{'Rise':THEME['up'],'Fall':THEME['down']})
        self.assertNotIn('bằng chứng',figure.to_json())

    def test_home_hides_removed_explanations_but_keeps_graph(self):
        app=self.app()
        self.assertEqual(list(app.exception),[])
        self.assertFalse(app.info)
        self.assertNotIn('Cách đọc số liệu và phạm vi kết luận',[e.label for e in app.expander])
        self.assertEqual(len(app.get('iframe')),1)

    def test_network_has_no_coverage_tab_and_expands_dense_graph(self):
        app=self.app('3_Mang_luoi.py')
        self.assertEqual(list(app.exception),[])
        self.assertEqual([t.label for t in app.tabs],['Ai nổi bật?','Nhóm hợp tác','Khoảng cách kết nối'])
        slider=next(s for s in app.slider if s.label=='Số tác giả / tổ chức')
        slider.set_value(100).run(timeout=180)
        self.assertEqual(list(app.exception),[])
        canvas_height = re.search(r'#mynetwork\s*\{[^}]*height:\s*(\d+)px', app.get('iframe')[0].proto.srcdoc)
        self.assertIsNotNone(canvas_height)
        self.assertGreaterEqual(int(canvas_height.group(1)), 950)

        app.radio[0].set_value('Tổ chức').run(timeout=180)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(app.get('iframe'))
        html = app.get('iframe')[0].proto.srcdoc
        marker = 'nodes = new vis.DataSet('
        start = html.rfind(marker)
        self.assertGreaterEqual(start, 0)
        nodes, _ = json.JSONDecoder().raw_decode(html[start+len(marker):])
        self.assertEqual(len(nodes), 100)
        self.assertTrue(all(len(n['label'].splitlines()) <= 3 for n in nodes))
        self.assertLessEqual(max(n['x'] for n in nodes)-min(n['x'] for n in nodes)+200, 1300/.8)
        self.assertLessEqual(max(n['y'] for n in nodes)-min(n['y'] for n in nodes)+150, 1400/.8)

        app.radio[0].set_value('Tác giả').run(timeout=180)
        app.slider(key='min_core').set_value(3).run(timeout=180)
        self.assertEqual(list(app.exception), [])
        self.assertTrue(app.get('iframe'))

    def test_lcc_filter_shows_only_authors_from_louvain_groups(self):
        from app.lib.data import load_table
        app=self.app('3_Mang_luoi.py')
        self.assertIn('Chỉ xem cụm lớn nhất (LCC)',[box.label for box in app.checkbox])
        app.checkbox(key='network_lcc_only').check().run(timeout=180)
        self.assertEqual(list(app.exception),[])
        expected=set(load_table('communities').query("community_id.str.startswith('L')",engine='python').author_id)
        html=app.get('iframe')[0].proto.srcdoc
        marker='nodes = new vis.DataSet('
        nodes,_=json.JSONDecoder().raw_decode(html[html.rfind(marker)+len(marker):])
        self.assertTrue({n['id'] for n in nodes} <= expected)
        self.assertTrue(any(f"/{len(expected)} kết quả" in c.value for c in app.caption))


class SmallWorldViewTests(unittest.TestCase):
    app = SimpleViewTests.app
    def test_lcc_passes_sigma_without_claiming_whole_network_passes(self):
        app = self.app('3_Mang_luoi.py')
        self.assertEqual(list(app.exception), [])
        ranking = next(d.value for d in app.tabs[0].dataframe if 'PageRank' in d.value.columns)
        self.assertFalse({'Thuộc lõi k cao nhất', 'Cộng đồng', 'Hạt nhân nhóm'} & set(ranking.columns))
        self.assertIn('k-core', ranking.columns)
        tab = app.tabs[2]
        self.assertTrue(any('LCC' in s.value and '63.44' in s.value for s in tab.success),
                        'The measured sigma passes on LCC despite the old path/reachability thresholds')
        self.assertTrue(any('Toàn mạng' in i.value and '817' in i.value for i in tab.info),
                        'A disconnected whole network must not inherit the LCC verdict')
        visible = '\n'.join(e.value for kind in ('markdown', 'caption', 'success', 'info') for e in getattr(tab, kind))
        self.assertNotIn('L/L_rand <= 1.5', visible)
        self.assertNotIn('liên thông >= 0.5', visible)
        self.assertNotIn('Chưa đạt bộ tiêu chí', visible)


class SmallWorldAssessmentTests(unittest.TestCase):
    def summary(self, sigma, connected=False):
        return {'coauthor': {'nodes': 10, 'lcc_nodes': 10 if connected else 6,
                              'components': 1 if connected else 3},
                'small_world': {'scope': 'largest_component', 'sigma': sigma,
                                'path_ratio': 5, 'conclusion': {'lcc': 'insufficient_evidence'}}}

    def test_sigma_strict_boundary_and_disconnected_scope(self):
        from app.lib.sna import small_world_assessment
        for sigma, expected in ((0, False), (.99, False), (1, False), (1.01, True), (63.44132, True)):
            with self.subTest(sigma=sigma):
                result = small_world_assessment(self.summary(sigma))
                self.assertIs(result['lcc'], expected)
                self.assertIsNone(result['whole_network'])

    def test_whole_network_can_use_sigma_only_when_it_is_the_lcc(self):
        from app.lib.sna import small_world_assessment
        for sigma, expected in ((1, False), (2, True)):
            with self.subTest(sigma=sigma):
                result = small_world_assessment(self.summary(sigma, connected=True))
                self.assertIs(result['whole_network'], expected)

    def test_invalid_or_wrong_scope_sigma_is_unknown(self):
        from app.lib.sna import small_world_assessment
        for sigma in (None, float('nan'), float('inf'), -1, True, '63.44'):
            with self.subTest(sigma=sigma):
                result = small_world_assessment(self.summary(sigma, connected=True))
                self.assertEqual(result, {'sigma': None, 'lcc': None, 'whole_network': None})
        data = self.summary(2)
        data['small_world']['scope'] = 'whole_network'
        self.assertIsNone(small_world_assessment(data)['lcc'])

    def test_sealed_measurements_and_legacy_verdict_are_not_mutated(self):
        import copy
        from app.lib.sna import small_world_assessment
        data = self.summary(63.44132)
        original = copy.deepcopy(data)
        self.assertTrue(small_world_assessment(data)['lcc'])
        self.assertEqual(data, original)
