import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))
from lib import load_table
from lib.data import TABLES
from lib.sna import leader_rows, leader_view, members, ranked_groups

RANKING = pd.DataFrame(
    [["E1", "C002", 2, 3, "a3"], ["E1", "L001", 5, 4, "a1"], ["E1", "C001", 2, 3, "a2"], ["E2", "L001", 1, 1, "a1"]],
    columns=["venue_edition", "community_id", "n_papers", "n_active_authors", "core_author_id"],
)


def page(name, **query):
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=120)
    at.switch_page(f"pages/{name}")
    for key, value in query.items():
        at.query_params[key] = value
    at.run()
    return at


class HelperTest(unittest.TestCase):
    def test_ranked_groups_orders_and_numbers_one_edition(self):
        out = ranked_groups(RANKING, "E1")
        self.assertEqual(list(out.community_id), ["L001", "C001", "C002"])
        self.assertEqual(list(out["rank"]), [1, 2, 3])

    def test_members_keeps_community_only_ordered_by_internal_pagerank(self):
        communities = pd.DataFrame({"author_id": ["a1", "a2", "a3"], "community_id": ["L001", "L001", "C001"]})
        kcore = pd.DataFrame({"author_id": ["a1", "a2", "a3"], "name": ["A", "B", "C"], "core_number": [1, 2, 3],
                              "in_main_core": [0, 0, 1], "community_pagerank": [0.2, 0.8, 1.0], "is_community_core": [0, 1, 1]})
        pagerank = pd.DataFrame({"author_id": ["a1", "a2", "a3"], "rank": [3, 2, 1], "n_papers": [1, 1, 2]})
        out = members(communities, kcore, pagerank, "L001")
        self.assertEqual(list(out.author_id), ["a2", "a1"])
        self.assertEqual(list(out["name"]), ["B", "A"])

    def test_leader_rows_checks_columns_and_drops_non_group_rows(self):
        leaders = pd.DataFrame({"topic_id": ["t", "t", "t"], "venue_edition": ["E1", "E1", "E2"],
                                "community_id": ["L001", None, "L001"]})
        self.assertEqual(list(leader_rows(leaders, "E1").community_id), ["L001"])
        with self.assertRaises(ValueError) as cm:
            leader_rows(leaders.drop(columns="community_id"), "E1")
        self.assertIn("community_id", str(cm.exception))

    def test_leader_view_hides_provenance_and_preserves_counts(self):
        frame = pd.DataFrame(dict(rank=[1], community_id=["C065"], n_papers=[1], n_group_papers=[1.0],
                                  share=[1.0], leader_id=["C065"], snapshot_id=["s"], first_observed_year=[None]))
        before = frame.copy(deep=True)
        view = leader_view(frame)
        self.assertEqual(list(view), ["Hạng", "Nhóm", "Bài có chủ đề", "Tổng bài của nhóm", "Tỷ trọng trong nhóm"])
        self.assertEqual(view.iloc[0].tolist(), [1, "C065", 1, 1, "100.0%"])
        pd.testing.assert_frame_equal(frame, before)
        self.assertEqual(list(leader_view(frame[["community_id"]])), ["Nhóm"])


class PageTest(unittest.TestCase):
    def assert_clean(self, at):
        self.assertEqual([e.value for e in at.exception], [])
        self.assertEqual([e.value for e in at.error], [])

    def test_home_counts_snapshot_project_and_shows_hash(self):
        rows = [{"kind": "node", "type": "Paper", "count": 1750}, {"kind": "node", "type": "Author", "count": 6555},
                {"kind": "edge", "type": "AUTHORED", "count": 100}]
        with mock.patch("lib.run_cypher", return_value=rows) as run:
            at = AppTest.from_file(str(APP / "Home.py"), default_timeout=120)
            at.run()
        run.assert_called_once_with("trend_count_by_type", project_id="mxh_cv_trend")
        self.assertEqual("Project mxh_cv_trend: 8.305 node, 100 cạnh", at.caption[0].value)
        self.assertIn("95073a7c04488af7", str(at.json[0].value))

    def test_network_page_all_filters(self):
        at = page("3_Mang_luoi.py")
        self.assert_clean(at)
        self.assertTrue(any("LCC" in m.label for m in at.metric))
        edition = at.sidebar.selectbox[0]
        edition.set_value(edition.options[1]).run()
        self.assert_clean(at)
        at.sidebar.slider(key="min_core").set_value(3).run()
        self.assert_clean(at)
        at.sidebar.radio[0].set_value("Tổ chức").run()
        self.assert_clean(at)

    def test_group_page_without_h10b(self):
        ranking = load_table("group_ranking")
        top = ranked_groups(ranking, "CVPR2024").iloc[1]
        with tempfile.TemporaryDirectory(prefix="b-page-test-", dir=APP.parent / "outputs/trend") as tmp:
            with mock.patch.dict(TABLES, {"topic_leaders": str(Path(tmp) / "missing.csv")}):
                at = page("2b_Nhom.py", edition="CVPR2024", community=top.community_id, topic="method:none")
        self.assert_clean(at)
        self.assertEqual(at.selectbox(key="edition").value, "CVPR2024")
        self.assertEqual(at.selectbox(key="community").value, top.community_id)
        self.assertTrue(any("H10b" in i.value for i in at.info))

    def test_group_page_isolated_author_community(self):
        ids = [c for c in load_table("communities").community_id.unique() if c.startswith("S")]
        if not ids:
            self.skipTest("communities.csv chưa có nhóm S")
        at = page("2b_Nhom.py", community=ids[0])
        self.assert_clean(at)
        self.assertEqual(at.selectbox(key="community").value, ids[0])

    def test_group_page_has_five_readable_h10b_columns(self):
        with mock.patch("lib.sna.graph_problem", return_value="Offline view test"):
            at = page("2b_Nhom.py", edition="CVPR2026", topic="task:3d-reconstruction", community="C065")
        self.assert_clean(at)
        frame = next(d.value for d in at.dataframe if "Bài có chủ đề" in d.value.columns)
        self.assertEqual(list(frame.columns), ["Hạng", "Nhóm", "Bài có chủ đề", "Tổng bài của nhóm", "Tỷ trọng trong nhóm"])
        self.assertEqual(list(frame["Nhóm"])[:3], ["C065", "C213", "C516"])
        self.assertTrue(all(frame["Bài có chủ đề"].iloc[:3] == 1))
        self.assertTrue(all(frame["Tổng bài của nhóm"].iloc[:3] == 1))
        original = load_table("topic_leaders")
        original = original[(original.venue_edition == "CVPR2026") & (original.topic_id == "task:3d-reconstruction")]
        original = original.dropna(subset=["community_id"]).set_index("community_id")
        self.assertEqual(set(frame["Nhóm"]), set(original.index))
        for row in frame.to_dict("records"):
            self.assertEqual(row["Bài có chủ đề"], int(original.loc[row["Nhóm"], "n_papers"]))
            self.assertEqual(row["Tổng bài của nhóm"], int(original.loc[row["Nhóm"], "n_group_papers"]))

    def test_group_page_unknown_community(self):
        at = page("2b_Nhom.py", community="L999")
        self.assertEqual([e.value for e in at.exception], [])
        self.assertTrue(any("L999" in w.value for w in at.warning))

    def test_group_page_with_h10b_fixture_picks_topic_group(self):
        top = ranked_groups(load_table("group_ranking"), "CVPR2024").iloc[2]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "topic_leaders.csv"
            pd.DataFrame({"topic_id": ["method:fixture"], "venue_edition": ["CVPR2024"],
                          "community_id": [top.community_id]}).to_csv(path, index=False)
            with mock.patch.dict(TABLES, {"topic_leaders": str(path)}):
                at = page("2b_Nhom.py", edition="CVPR2024", topic="method:fixture")
                self.assert_clean(at)
                self.assertEqual(at.selectbox(key="community").value, top.community_id)


if __name__ == "__main__":
    unittest.main()
