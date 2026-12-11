"""UI regressions: offline navigation, snapshot binding and graph display semantics."""
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.lib.network_view import display_graph, edition_members, network_records
from app.lib.subgraph import build_network

ROOT = Path(__file__).resolve().parents[1]


def graph_fixture():
    nodes = {
        "a": {"id": "a", "name": "A", "label": "Author"},
        "b": {"id": "b", "name": "B", "label": "Author"},
        "c": {"id": "c", "name": "C", "label": "Author"},
        "i": {"id": "i", "name": "I", "label": "Institution"},
        "p1": {"label": "Paper", "conference": "CVPR", "conference_year": 2024},
        "p2": {"label": "Paper", "conference": "CVPR", "conference_year": 2025},
    }
    outgoing = defaultdict(list, {
        ("a", "AUTHORED"): [{"dst": "p1"}, {"dst": "p1"}, {"dst": "p2"}],
        ("b", "AUTHORED"): [{"dst": "p1"}],
        ("a", "AFFILIATED_WITH"): [{"dst": "i", "paper_ids": ["p2"]}],
        ("a", "COAUTHORED_WITH"): [{"dst": "b", "paper_ids": ["p1", "p2"], "weight": 2}],
    })
    return SimpleNamespace(nodes=nodes, outgoing=outgoing)


class GraphDisplayTests(unittest.TestCase):
    def test_full_graph_html_has_no_remote_asset_dependencies(self):
        from html.parser import HTMLParser
        from app.lib.full_graph import full_graph_html

        class Assets(HTMLParser):
            def __init__(self):
                super().__init__()
                self.urls = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                url = attrs.get("src") if tag == "script" else attrs.get("href") if tag == "link" else None
                if url:
                    self.urls.append(url)

        html = full_graph_html(("offline-assets-test",), graph_fixture())
        assets = Assets()
        assets.feed(html)
        self.assertFalse(any(url.startswith(("http://", "https://", "//")) for url in assets.urls), assets.urls)
        self.assertIn("new vis.Network", html)
        self.assertIn("fitVisibleGraph", html)

    def test_full_graph_keeps_every_node_and_parallel_edge(self):
        from app.lib.full_graph import build_full_network
        graph = graph_fixture()
        graph.nodes.update({f"isolated-{i}": {"label": "Task", "name": f"Task {i}"}
                            for i in range(120)})
        graph.outgoing["a", "AUTHORED"] = [
            {"dst": "p1", "edge_id": "authored-1"},
            {"dst": "p1", "edge_id": "authored-2"},
            {"dst": "p2", "edge_id": "authored-3"},
        ]
        graph.outgoing["b", "AUTHORED"][0]["edge_id"] = "authored-4"
        net = build_full_network(graph)
        self.assertEqual({node["id"] for node in net.nodes}, set(graph.nodes))
        self.assertEqual(len(net.edges), sum(map(len, graph.outgoing.values())))
        authored = [edge for edge in net.edges if edge["title"] == "AUTHORED"]
        self.assertEqual({edge["id"] for edge in authored},
                         {"authored-1", "authored-2", "authored-3", "authored-4"})
        self.assertTrue(all(edge["arrows"] == "to" for edge in authored))
        collaboration = next(edge for edge in net.edges if "COAUTHORED_WITH" in edge["title"])
        self.assertEqual(collaboration["arrows"], "")

    def test_period_members_distinct_and_affiliation_bound_to_paper(self):
        graph = graph_fixture()
        self.assertEqual(edition_members(graph, "CVPR2024"), {"a": 1, "b": 1})
        self.assertEqual(edition_members(graph, "CVPR2025"), {"a": 1, "i": 1})

    def test_period_edges_preserve_selected_isolates_and_restrict_weight(self):
        graph = graph_fixture()
        records = network_records(graph, ["a", "b", "c"], "CVPR2024")
        self.assertEqual([r["id"] for r in records if "id" in r], ["a", "b", "c"])
        self.assertEqual([r["weight"] for r in records if "source" in r], [1])
        self.assertEqual(len(network_records(graph, ["a", "b"], "ICCV2025")), 2)
        self.assertEqual(network_records(graph, ["a", "b"])[-1]["weight"], 2)

    def test_collaboration_is_undirected_authorship_is_directed(self):
        nodes = [{"id": "a", "label": "Author", "name": "A"}, {"id": "b", "label": "Author", "name": "B"}]
        net = build_network(nodes + [{"source": "a", "target": "b", "type": "COAUTHORED_WITH", "weight": 3}])
        self.assertEqual(net.edges[0]["arrows"], "")
        self.assertEqual(net.edges[0]["label"], "3")
        net = build_network(nodes + [{"source": "a", "target": "b", "type": "AUTHORED"}])
        self.assertEqual(net.edges[0]["arrows"], "to")

    def test_mismatched_sna_never_loads_graph(self):
        from app.a.data import DataError
        with patch("app.lib.network_view._verified_graph") as loader:
            with self.assertRaises(DataError):
                display_graph({"snapshot_id": "wrong", "content_hash": "wrong", "project_id": "wrong"})
            loader.assert_not_called()


class ExperienceTests(unittest.TestCase):
    def app(self, page=None):
        at = AppTest.from_file(str(ROOT / "app/Home.py"), default_timeout=120)
        if page:
            at.switch_page("pages/" + page)
        return at.run()

    def test_home_is_analysis_first_and_never_requires_database(self):
        with patch("app.lib.data.run_cypher", side_effect=AssertionError("No database on Home")):
            at = self.app()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(at.metric[0].value, "1,750")
        self.assertTrue(any("Tác giả" in m.label for m in at.metric))
        self.assertTrue(any("chưa đủ bằng chứng" in m.value for m in at.info))
        self.assertEqual(len(at.sidebar.get("page_link")), 6)
        self.assertNotIn("Bạn muốn khám phá điều gì?", [h.value for h in at.subheader])
        self.assertIn("Toàn bộ graph nghiên cứu", [h.value for h in at.subheader])
        self.assertEqual(len(at.get("iframe")), 1)
        self.assertEqual(len(at.main.get("page_link")), 0)

    def test_home_keeps_statistics_when_graph_is_unavailable(self):
        with patch("app.lib.network_view.display_graph", side_effect=ValueError("Wrong snapshot")):
            at = self.app()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(at.metric[0].value, "1,750")
        self.assertEqual(len(at.get("iframe")), 0)
        self.assertTrue(any("Chưa thể hiển thị graph" in w.value for w in at.warning))

    def test_offline_network_filters_and_no_result_state(self):
        at = self.app("3_Mang_luoi.py")
        self.assertEqual(list(at.exception), [])
        self.assertEqual(len(at.tabs), 4)
        self.assertFalse(at.selectbox[0].disabled)
        at.selectbox[0].set_value("CVPR2025").run()
        self.assertEqual(list(at.exception), [])
        at.text_input[0].set_value("no-such-author-123456").run()
        self.assertEqual(list(at.exception), [])
        self.assertTrue(any("Không có kết quả khớp" in i.value for i in at.info))
        next(b for b in at.button if b.label == "Xóa bộ lọc tên, nhóm và lõi").click().run()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(at.text_input[0].value, "")
        self.assertFalse(any("Không có kết quả khớp" in i.value for i in at.info))

    def test_trend_filters_only_change_their_own_tab(self):
        at = self.app("1_Xu_huong.py")
        self.assertTrue(any(w.label == "Hội nghị" for w in at.tabs[0].selectbox))
        self.assertTrue(any(w.label == "Cặp kỳ so sánh" for w in at.tabs[1].selectbox))
        self.assertTrue(any(w.label == "Cặp kỳ so sánh" for w in at.tabs[2].selectbox))
        self.assertFalse(any(w.label in ("Hội nghị", "Cặp kỳ so sánh", "Kỳ xem mức phổ biến")
                             for w in at.tabs[3].selectbox))
        before = [[m.value for m in tab.metric] for tab in at.tabs]
        at.text_input(key="a_search").set_value("no-such-topic-123").run()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(at.tabs[0].metric[1].value, "0")
        self.assertEqual([[m.value for m in tab.metric] for tab in at.tabs[1:]], before[1:])
        at.selectbox(key="a_change_venue").set_value("ICCV").run()
        self.assertEqual(at.selectbox(key="a_venue").value, "CVPR")
        self.assertEqual(at.selectbox(key="a_pair").value, "ICCV2023_2025")
        self.assertEqual(at.selectbox(key="a_emerging_pair").value, "CVPR2025_2026")

    def test_topic_ranking_options_belong_to_each_ranking_tab(self):
        at = AppTest.from_file(str(ROOT / "app/Home.py"), default_timeout=120)
        at.query_params.update(topic_id="method:diffusion-model", venue_edition="CVPR2025")
        at.switch_page("pages/2a_Chu_de.py").run()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(len(at.tabs[0].slider), 1)
        self.assertEqual(len(at.tabs[1].slider), 1)
        self.assertEqual(len(at.tabs[2].slider), 0)
        self.assertEqual(len(at.tabs), 3)
        self.assertEqual(len(at.tabs[0].radio), 0)
        self.assertEqual(len(at.tabs[1].radio), 0)
        labels = [e.label for e in at.expander]
        self.assertFalse(any(l in ("Nguồn truy vấn", "Xem bảng và chọn kết quả khác") for l in labels), labels)
        self.assertFalse(any("Bài xác định được tổ chức:" in c.value for c in at.caption))
        self.assertNotIn("Liên quan", [t.label for t in at.tabs])
        at.slider(key="a_query_limit").set_value(5).run()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(at.slider(key="a_country_limit").value, 10)

    def test_chat_followup_disabled_until_context_and_slm_opt_in(self):
        at = self.app("4_Hoi_dap.py")
        self.assertEqual(list(at.exception), [])
        self.assertFalse(at.toggle[0].value)
        self.assertTrue(next(b for b in at.button if b.label == "Nhóm nào đang làm chủ đề đó?").disabled)

    def test_group_page_shows_members_table_without_source_or_member_expanders(self):
        at = self.app("2b_Nhom.py")
        self.assertEqual(list(at.exception), [])
        labels = [e.label for e in at.expander]
        self.assertFalse(any("Nguồn dữ liệu phân tích mạng" in l or "Thành viên và vị trí" in l for l in labels), labels)
        self.assertTrue(any("Thành viên và vị trí trong mạng" in h.value for h in at.subheader))
        self.assertFalse(any(h.value in ("Nhóm nào đang làm chủ đề?", "Nhóm") for h in at.subheader))
        for key in ("edition", "topic", "community"):
            at.selectbox(key=key)
        self.assertTrue(any("PageRank nội bộ" in d.value.columns for d in at.dataframe))

    def test_chat_has_no_method_expander_and_shows_graph_directly(self):
        at = AppTest.from_file(str(ROOT / "app/Home.py"), default_timeout=120)
        at.switch_page("pages/4_Hoi_dap.py")
        at.session_state["rag_turns"] = [dict(
            question="q", answer="a", text="a", fixture=False, route_by="rules", intent="trend", latency_s=0.1,
            explanation="", notes=[], papers={}, context={}, number=0,
            sources=[dict(name="n", path="p.csv", fixture=False, params={})],
            graph=[{"id": "x", "name": "X", "label": "Task"}])]
        at.run()
        self.assertEqual(list(at.exception), [])
        labels = [e.label for e in at.expander]
        self.assertFalse(any("Cách tìm câu trả lời" in l or "Bảng và truy vấn đã dùng" in l for l in labels), labels)
        self.assertEqual(len(at.toggle), 1)  # only the SLM option remains
        self.assertEqual(len(at.get("iframe")), 1)

    def test_topic_page_shows_topic_org_and_country_graphs(self):
        from app.a import data
        real = data.bound_queries
        at = AppTest.from_file(str(ROOT / "app/Home.py"), default_timeout=120)
        at.query_params.update(topic_id="method:diffusion-model", venue_edition="CVPR2025")
        at.switch_page("pages/2a_Chu_de.py")
        with patch("app.a.data.bound_queries", lambda root, graph, t, e, limit, source="snapshot": real(root, graph, t, e, limit, "snapshot")):
            at.run()
        self.assertEqual(list(at.exception), [])
        self.assertEqual(len(at.get("iframe")), 4, "chủ đề + tổ chức + cặp quốc gia + bài")


if __name__ == "__main__":
    unittest.main()
