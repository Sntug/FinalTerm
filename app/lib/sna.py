import json

import pandas as pd
import streamlit as st

from .data import ROOT, run_cypher
from .release import active_release

SUMMARY = ROOT / active_release(ROOT)["sna_summary"]
OFFICIAL = active_release(ROOT)["graph_dir"]
LEADER_COLUMNS = ("topic_id", "venue_edition", "community_id")


def edition_order(edition):
    return edition[-4:], edition


def ranked_groups(ranking, edition):
    rows = ranking[ranking.venue_edition == edition].sort_values(
        ["n_papers", "n_active_authors", "community_id"], ascending=[False, False, True]).reset_index(drop=True)
    return rows.assign(rank=range(1, len(rows) + 1))


def members(communities, kcore, pagerank, community_id):
    ids = communities.loc[communities.community_id == community_id, ["author_id"]]
    columns = ["author_id", "name", "core_number", "in_main_core", "community_pagerank", "is_community_core"]
    out = ids.merge(kcore[columns], how="left", on="author_id")
    out = out.merge(pagerank[["author_id", "rank", "n_papers"]], how="left", on="author_id")
    return out.sort_values(["community_pagerank", "author_id"], ascending=[False, True]).reset_index(drop=True)


def leader_rows(leaders, edition):
    missing = [c for c in LEADER_COLUMNS if c not in leaders.columns]
    if missing:
        raise ValueError(f"topic_leaders.csv thiếu cột: {', '.join(missing)}")
    return leaders[leaders.venue_edition == edition].dropna(subset=["topic_id", "community_id"])


def leader_view(rows):
    """Project H10b to user-facing columns without changing source counts."""
    labels = {"rank": "Hạng", "community_id": "Nhóm", "n_papers": "Bài có chủ đề",
              "n_group_papers": "Tổng bài của nhóm", "share": "Tỷ trọng trong nhóm"}
    view = rows[[column for column in labels if column in rows]].copy()
    for column in ("rank", "n_papers", "n_group_papers"):
        if column in view:
            view[column] = view[column].astype("Int64")
    if "share" in view:
        view["share"] = view["share"].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
    return view.rename(columns=labels)


@st.cache_data(show_spinner=False)
def _evidence(path, mtime):
    with open(path, encoding="utf-8") as f:
        return {r["evidence_id"]: r["evidence_text"] for r in map(json.loads, f) if "evidence_text" in r}


def evidence_texts(snapshot_path):
    path = ROOT / snapshot_path / "evidence.jsonl"
    return _evidence(str(path), path.stat().st_mtime) if path.exists() else {}


def graph_problem(snapshot):
    try:
        loaded = run_cypher("trend_snapshot_ids", project_id=snapshot["project_id"])[0]["ids"]
    except Exception:
        return "Chưa kết nối được Neo4j. Bảng phân tích đã lưu vẫn xem được; truy vấn trực tiếp cần kết nối đúng bản dữ liệu."
    if loaded != [snapshot["snapshot_id"]]:
        return "Neo4j đang giữ snapshot khác với bảng SNA, các phần truy vấn đồ thị bị tắt để không trộn số liệu."
    return None


def snapshot_header(check_graph=True):
    rel = active_release(ROOT)
    summary_path = ROOT / rel["sna_summary"]
    official_path = rel["graph_dir"]
    if not summary_path.exists():
        st.error(f"Chưa có {rel['sna_summary']} (H9). Chạy src.analysis.sna trước.")
        st.stop()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    snapshot = summary["snapshot"]
    with st.expander("Nguồn dữ liệu phân tích mạng"):
        st.caption("Số liệu từ kết quả SNA đã lưu; bộ lọc chỉ đổi phạm vi hiển thị, không chạy lại thuật toán.")
        st.code(snapshot['snapshot_id'], language=None)
    if snapshot["path"] != official_path:
        st.warning(f"Số liệu tạm: bảng mạng xã hội tính trên {snapshot['path']}, chưa phải snapshot chính thức.")
    problem = graph_problem(snapshot) if check_graph else None
    if problem:
        st.warning(problem)
    return summary, check_graph and problem is None
