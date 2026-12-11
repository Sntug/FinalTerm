"""Streamlit views for A's two pages; published metrics are never recalculated."""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.lib.theme import THEME, apply_theme, finding
from .graph_view import render_subgraph
from src.collect.common import record_bytes
from src.trend.query_reference import TOPIC_TYPES
from . import data

KINDS = {"all": "Tất cả", "Task": "Bài toán", "Method": "Phương pháp", "Dataset": "Bộ dữ liệu"}
ROOT = data.ROOT


@st.cache_data(show_spinner=False, max_entries=3)
def get_metrics(root, signature):
    return data.load_metrics(Path(root))


@st.cache_resource(show_spinner=False, max_entries=2)
def get_graph(root, signature):
    return data.load_graph(Path(root))


@st.cache_data(show_spinner=False, max_entries=40, ttl=60)
def query_results(root, signature, tid, edition, limit, source, _graph):
    return data.bound_queries(Path(root), _graph, tid, edition, limit, source)


@st.cache_data(show_spinner=False, max_entries=16)
def get_evidence(root, signature, pid, ids):
    return data.evidence(Path(root), pid, ids)


def setup(title):
    apply_theme(title + " · " + THEME["title"])
    st.caption("KHÁM PHÁ NGHIÊN CỨU · CVPR / ICCV")
    st.title(title)


def percent(value):
    return "N/A" if value is None else f"{100 * value:.1f}%"


def gate_reason(reason):
    side, _, rule = reason.partition(":")
    period = "kỳ trước" if side == "before" else "kỳ sau"
    labels = {"selection_rule_not_verified": "chưa xác minh quy tắc chọn mẫu ở ",
              "text_count_below_threshold": "độ phủ văn bản chưa đạt ngưỡng ở ",
              "nlp_count_below_threshold": "độ phủ NLP thành công chưa đạt ngưỡng ở ",
              "empty_denominator": "chưa có bài đủ điều kiện ở "}
    if rule in labels:
        return labels[rule] + period
    return "chênh lệch độ phủ văn bản giữa hai kỳ vượt ngưỡng" if reason == "text_coverage_gap_exceeds_threshold" else reason


def load_page(needs_graph=False):
    try:
        sig = data.signature(ROOT, needs_graph)
        with st.spinner("Đang kiểm tra bản dữ liệu đã khóa…"):
            bundle = get_metrics(str(ROOT), sig)
            graph = get_graph(str(ROOT), sig) if needs_graph else None
        return bundle, graph, sig
    except (ValueError, KeyError, OSError) as error:
        st.error("Không thể dùng bản dữ liệu hiện tại. " + str(error))
        st.info("Cần đúng gói H8 đã khóa và các bảng xu hướng đi kèm. Xem hướng dẫn chuẩn bị dữ liệu trong docs/A_PAGES.md.")
        st.stop()


def table_view(rows, columns, key, download_name=None):
    if not rows:
        st.info("Không có kết quả trong phạm vi lọc này.")
        return None
    frame = pd.DataFrame([{label: KINDS.get(row.get(name), row.get(name)) if name == "topic_type" else row.get(name) for name, label in columns.items()} for row in rows])
    with st.expander("Xem bảng và chọn kết quả khác"):
        st.caption("Chọn một dòng. Mặc định xem kết quả đầu tiên.")
        selection = st.dataframe(frame, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key=key)
    if download_name:
        st.download_button("Tải toàn bộ kết quả lọc", record_bytes("filtered.csv", list(rows[0]), rows),
                           file_name=download_name, mime="text/csv", key=key + "-download")
    indices = selection.selection.rows
    return rows[indices[0]] if indices and indices[0] < len(rows) else rows[0]


def topic_link(row, edition, label=None):
    if row:
        st.page_link("pages/2a_Chu_de.py", label=label or "Mở chủ đề: " + row["topic_name"], icon=":material/arrow_forward:",
                     query_params={"topic_id": row["topic_id"], "venue_edition": edition or "all"})


def popular_chart(rows, title):
    rows = list(reversed([row for row in rows if row["share"] is not None]))
    if not rows:
        st.info("Chưa có mẫu số đủ điều kiện để vẽ tỷ trọng ở kỳ này.")
        return
    figure = go.Figure(go.Bar(
        x=[100 * r["share"] for r in rows], y=[r["topic_name"] for r in rows], orientation="h",
        marker_color=THEME["primary"],
        error_x=dict(type="data", symmetric=False, array=[100 * (r["wilson95_high"] - r["share"]) for r in rows],
                     arrayminus=[100 * (r["share"] - r["wilson95_low"]) for r in rows]),
        customdata=[[r["x"], r["n"], 100 * r["wilson95_low"], 100 * r["wilson95_high"]] for r in rows],
        hovertemplate="%{y}<br>%{customdata[0]}/%{customdata[1]} bài · %{x:.2f}%<br>Wilson 95%: [%{customdata[2]:.2f}; %{customdata[3]:.2f}]%<extra></extra>"))
    figure.update_layout(title=title, xaxis_title="Tỷ trọng bài (%)", yaxis_title=None, height=max(340, 32 * len(rows)),
                         margin=dict(l=10, r=35, t=55, b=40), plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def delta_chart(rows, title, cross_venue=False):
    rows = list(reversed([row for row in rows if row["delta_pp"] is not None]))
    if not rows:
        st.info("Chưa có đủ mẫu số hai phía để tính chênh lệch.")
        return
    colors = [THEME["primary"] if cross_venue else
              (THEME["up"] if r.get("label") == "tăng có bằng chứng" else THEME["down"] if r.get("label") == "giảm có bằng chứng" else THEME["neutral"])
              for r in rows]
    figure = go.Figure(go.Bar(x=[r["delta_pp"] for r in rows], y=[r["topic_name"] for r in rows], orientation="h", marker_color=colors,
                             text=["↑" if r.get("label") == "tăng có bằng chứng" else "↓" if r.get("label") == "giảm có bằng chứng" else "" for r in rows], textposition="outside", customdata=[[r.get("label", "chỉ mô tả")] for r in rows],
                             hovertemplate="%{y}<br>%{x:+.2f} điểm phần trăm<br>%{customdata[0]}<extra></extra>"))
    figure.add_vline(x=0, line_color="#6B7280", line_width=1)
    figure.update_layout(title=title, xaxis_title="Chênh lệch (điểm phần trăm)", yaxis_title=None,
                         height=max(340, 32 * len(rows)), margin=dict(l=10, r=35, t=55, b=40), plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def topic_filters(prefix, chart=True):
    fields = st.columns([1, 2, 1], vertical_alignment="bottom")
    kind = fields[0].selectbox("Loại chủ đề", list(KINDS), format_func=KINDS.get, key=prefix + "_kind")
    search = fields[1].text_input("Tìm chủ đề", placeholder="Ví dụ: Diffusion, 3D…", key=prefix + "_search")
    def clear():
        st.session_state[prefix + "_kind"] = "all"
        st.session_state[prefix + "_search"] = ""
    fields[2].button("Xóa bộ lọc chủ đề", key=prefix + "_reset", on_click=clear)
    top = None
    if chart:
        with st.expander("Tùy chọn hiển thị"):
            top = st.slider("Số chủ đề trên biểu đồ", 5, 30, 10, 5, key=prefix + "_top")
    return kind, search, top


def comparison_filters(tables, prefix, pair_key):
    fields = st.columns(2)
    venue = fields[0].selectbox("Hội nghị", ["CVPR", "ICCV"], key=prefix + "_venue")
    pairs = [r for r in tables["comparability"] if r["before"].startswith(venue)]
    pairs.sort(key=lambda r: (not r["gate_passed"], r["priority"] != "primary", -int(r["after"][-4:]), -int(r["before"][-4:])))
    ids = [r["pair_id"] for r in pairs]
    if st.session_state.get(pair_key) not in ids:
        st.session_state[pair_key] = ids[0]
    selected = fields[1].selectbox("Cặp kỳ so sánh", ids, key=pair_key,
                                  format_func=lambda pid: next(r["before"] + " → " + r["after"] for r in pairs if r["pair_id"] == pid))
    return next(r for r in pairs if r["pair_id"] == selected)


def comparison_note(pair):
    if not pair["gate_passed"]:
        st.warning("Chỉ mô tả cho cặp " + pair["before"] + " → " + pair["after"] + ": "
                   + "; ".join(gate_reason(reason) for reason in pair["reasons"]))
    else:
        st.caption(pair["before"] + " → " + pair["after"] + " · Đủ điều kiện so sánh")


def trends_page():
    setup("Xu hướng nghiên cứu")
    bundle, _, _ = load_page()
    tables, summary = bundle["tables"], bundle["summary"]
    st.write("Chủ đề nào phổ biến? Điều gì đang thay đổi qua các kỳ?")
    st.caption("Mỗi tab có bộ lọc riêng. Chọn một chủ đề trong kết quả để xem nhóm nghiên cứu và bài nguồn.")
    popular, changes, emerging, gap = st.tabs(["Phổ biến", "Tăng / giảm", "Mới nổi", "CVPR và ICCV 2025"])
    with popular:
        with st.container(border=True, key="trend-popular-filters"):
            link_edition = st.query_params.get("venue_edition")
            if link_edition in summary["editions"] and st.session_state.get("a_trend_last_link") != link_edition:
                st.session_state["a_venue"] = link_edition[:-4]
                st.session_state["a_edition"] = link_edition
                st.session_state["a_trend_last_link"] = link_edition
            fields = st.columns(2)
            venue = fields[0].selectbox("Hội nghị", ["CVPR", "ICCV"], key="a_venue")
            editions = sorted(e for e in summary["editions"] if e.startswith(venue))
            if st.session_state.get("a_edition") not in editions:
                st.session_state["a_edition"] = editions[-1]
            edition = fields[1].selectbox("Kỳ xem mức phổ biến", editions, key="a_edition")
            kind, search, top = topic_filters("a")
        info = summary["editions"][edition]
        share_rows = data.filter_topics([r for r in tables["topic_share"] if r["edition"] == edition], kind, search,
                                        sort_key=lambda r: (-r["x"], r["topic_id"]))
        cards = st.columns(3)
        cards[0].metric("Bài đủ điều kiện · " + edition, f"{info['n']}/{info['selected_count']}")
        cards[1].metric("Chủ đề trong bộ lọc", len(share_rows))
        cards[2].metric("Bài chưa nhận diện chủ đề", f"{info['papers_without_topic']}/{info['n']}",
                        help="Tính trên mọi loại chủ đề trong kỳ, kể cả khi đang lọc một loại.")
        st.subheader("Chủ đề phổ biến · " + edition)
        if share_rows:
            lead = share_rows[0]
            finding(lead["topic_name"] + " có nhiều bài nhất trong bộ lọc",
                    f"{lead['x']}/{lead['n']} bài · {percent(lead['share'])} trong {edition}. Chọn Xem chủ đề bên dưới để tìm hiểu tiếp.")
        st.caption("Tỷ trọng = số bài có chủ đề / số bài đủ điều kiện. Một bài có thể có nhiều chủ đề.")
        with st.expander("Cách tính và độ chắc chắn"):
            st.write("Thanh sai số là khoảng Wilson 95%. Khoảng này phản ánh độ bất định của tỷ trọng trong mẫu; chưa bao gồm sai số nhận diện chủ đề.")
        popular_chart(share_rows[:top], edition)
        display = [dict(r, fraction=f"{r['x']}/{r['n']}", percentage=percent(r["share"]),
                        ci="N/A" if r["wilson95_low"] is None else f"{100*r['wilson95_low']:.2f}%–{100*r['wilson95_high']:.2f}%") for r in share_rows]
        selected = table_view(display, {"topic_name": "Chủ đề", "topic_type": "Loại", "fraction": "Bài có chủ đề / tổng bài", "percentage": "Tỷ trọng", "ci": "Khoảng ước lượng 95%"}, "a-popular")
        topic_link(selected, edition, "Xem chủ đề phổ biến: " + selected["topic_name"] if selected else None)
        if share_rows:
            st.download_button("Tải bảng phổ biến đã lọc", record_bytes("share.csv", list(share_rows[0]), share_rows), file_name=f"topic_share_{edition}.csv", mime="text/csv")
    with changes:
        with st.container(border=True, key="trend-change-filters"):
            pair = comparison_filters(tables, "a_change", "a_pair")
            kind, search, top = topic_filters("a_change")
        pair_id = pair["pair_id"]
        change_rows = data.filter_topics([r for r in tables["topic_change"] if r["pair_id"] == pair_id], kind, search,
                                         sort_key=lambda r: (-abs(r["delta_pp"] or 0), r["topic_id"]))
        st.metric("Biến động có bằng chứng", sum(r["label"] in ("tăng có bằng chứng", "giảm có bằng chứng") for r in change_rows),
                  help="Trong cặp kỳ và bộ lọc của tab này; q giữ hiệu chỉnh trên toàn bộ chủ đề.")
        comparison_note(pair)
        st.subheader(pair["before"] + " → " + pair["after"])
        if change_rows:
            lead = change_rows[0]
            finding(lead["topic_name"] + " · " + lead["label"],
                    f"{lead['x_before']}/{lead['n_before']} → {lead['x_after']}/{lead['n_after']} bài. "
                    + (f"Chênh {lead['delta_pp']:+.2f} điểm phần trăm." if lead['delta_pp'] is not None else "Chưa đủ dữ liệu tính chênh lệch."))
        st.caption("↑ Xanh: tăng có bằng chứng · ↓ Đỏ: giảm có bằng chứng · Xám: chưa đủ bằng chứng / chỉ mô tả.")
        with st.expander("Đọc kết quả tăng / giảm như thế nào?"):
            st.write("Từ 5% lên 8% là tăng 3 điểm phần trăm. q là giá trị kiểm định đã hiệu chỉnh khi so sánh nhiều chủ đề. Dùng cột Kết luận để phân biệt biến động có bằng chứng với chênh lệch chỉ mang tính mô tả.")
        delta_chart(change_rows[:top], "Biến động tỷ trọng")
        display = [dict(r, before_ratio=f"{r['x_before']}/{r['n_before']}", after_ratio=f"{r['x_after']}/{r['n_after']}") for r in change_rows]
        selected = table_view(display, {"topic_name": "Chủ đề", "before_ratio": pair["before"], "after_ratio": pair["after"],
                                       "delta_pp": "Δ (điểm phần trăm)", "q_value": "Kiểm định đã hiệu chỉnh (q)", "label": "Kết luận"}, "a-changes")
        topic_link(selected, pair["after"], "Xem chủ đề biến động: " + selected["topic_name"] if selected else None)
        if change_rows:
            st.download_button("Tải bảng biến động đã lọc", record_bytes("change.csv", list(change_rows[0]), change_rows), file_name=f"topic_change_{pair_id}.csv", mime="text/csv")
    with emerging:
        with st.container(border=True, key="trend-emerging-filters"):
            pair = comparison_filters(tables, "a_emerging", "a_emerging_pair")
            kind, search, _ = topic_filters("a_emerging", chart=False)
        pair_id = pair["pair_id"]
        comparison_note(pair)
        st.subheader("Ứng viên mới nổi · " + pair["before"] + " → " + pair["after"])
        thresholds = bundle["metrics_config"]["emerging"]
        st.caption(f"Kỳ trước < {100*thresholds['before_share_lt']:g}%; kỳ sau ≥ {100*thresholds['after_share_ge']:g}% và ≥ {thresholds['after_count_ge']} bài, đồng thời qua cổng so sánh.")
        rows = data.filter_topics([r for r in tables["emerging"] if r["pair_id"] == pair_id and r["is_candidate"]], kind, search)
        if not pair["gate_passed"]:
            st.info("Cặp kỳ chỉ mô tả; chưa kết luận ứng viên mới nổi.")
        elif not rows:
            st.info("Chưa có chủ đề trong phạm vi lọc đạt điều kiện mới nổi ở cặp kỳ này.")
        else:
            selected = table_view(rows, {"topic_name": "Chủ đề", "x_before": "Bài kỳ trước", "n_before": "Mẫu số trước", "x_after": "Bài kỳ sau", "n_after": "Mẫu số sau", "label": "Kết luận"}, "a-emerging")
            topic_link(selected, pair["after"])
        st.caption("0 ở kỳ trước nghĩa là chưa thấy trong mẫu kỳ trước.")
    with gap:
        with st.container(border=True, key="trend-gap-filters"):
            kind, search, top = topic_filters("a_gap")
        st.subheader("CVPR 2025 − ICCV 2025")
        st.caption("Chênh lệch mô tả giữa hai hội nghị trong năm 2025; hai số đếm x/n luôn được giữ cùng kết quả.")
        rows = data.filter_topics(tables["venue_gap_2025"], kind, search, sort_key=lambda r: (-abs(r["delta_pp"] or 0), r["topic_id"]))
        delta_chart(rows[:top], "Chênh tỷ trọng CVPR 2025 − ICCV 2025", True)
        selected = table_view([dict(r, left_ratio=f"{r['x_left']}/{r['n_left']}", right_ratio=f"{r['x_right']}/{r['n_right']}") for r in rows],
                              {"topic_name": "Chủ đề", "left_ratio": "CVPR 2025 x/n", "right_ratio": "ICCV 2025 x/n", "delta_pp": "Δ (điểm phần trăm)"}, "a-venue-gap")
        topic_link(selected, "CVPR2025", "Xem chủ đề giữa hai hội nghị: " + selected["topic_name"] if selected else None)


def paper_table(papers, key):
    st.dataframe(pd.DataFrame([dict(title=p["title"], edition=p["venue_edition"], url=p["cvf_url"], paper_id=p["paper_id"]) for p in papers]),
                 hide_index=True, width="stretch", key=key,
                 column_config={"title": "Bài nghiên cứu", "edition": "Kỳ", "url": st.column_config.LinkColumn("Bài gốc", display_text="Mở CVF ↗"), "paper_id": "Paper ID"})


def ranking_options(prefix):
    with st.container(border=True):
        limit = st.slider("Số kết quả xếp hạng", 5, 30, 10, 5, key=prefix + "_limit")
        with st.expander("Nguồn truy vấn"):
            mode = st.radio("Nguồn truy vấn", ["snapshot", "neo4j"],
                            format_func=lambda value: "Dữ liệu đã kiểm tra" if value == "snapshot" else "Neo4j",
                            key=prefix + "_mode")
    return mode, limit


def topic_page():
    setup("Khám phá chủ đề")
    st.write("Từ một chủ đề, tìm tổ chức nghiên cứu, hợp tác quốc gia và bài báo làm bằng chứng.")
    bundle, graph, sig = load_page(True)
    topic_nodes = {tid: p for tid, p in graph.nodes.items() if p["label"] in TOPIC_TYPES}
    editions = list(bundle["summary"]["editions"])
    # Accept legacy topic/edition links; canonical parameters take precedence.
    link = (st.query_params.get("topic_id", st.query_params.get("topic")),
            st.query_params.get("venue_edition", st.query_params.get("edition")))
    if (st.session_state.get("a_topic_link") != link
            or (link[0] is not None and "a_topic_id" not in st.session_state)
            or (link[1] is not None and "a_topic_edition" not in st.session_state)):
        st.session_state["a_topic_link"] = link
        if link[0] is not None:
            st.session_state["a_topic_id"] = link[0] if link[0] in topic_nodes else None
            st.session_state["a_invalid_topic_link"] = link[0] not in topic_nodes
            if link[0] in topic_nodes and st.session_state.get("a_topic_kind", "all") not in ("all", topic_nodes[link[0]]["label"]):
                st.session_state["a_topic_kind"] = "all"
        if link[1] is not None:
            st.session_state["a_topic_edition"] = link[1] if link[1] in editions else None
    with st.container(border=True, key="topic-filters"):
        st.markdown("**Chọn chủ đề**")
        fields = st.columns([1, 2, 1])
        kind = fields[0].selectbox("Loại chủ đề", list(KINDS), format_func=KINDS.get, key="a_topic_kind")
        ids = sorted((tid for tid, p in topic_nodes.items() if kind == "all" or p["label"] == kind), key=lambda tid: (topic_nodes[tid]["name"].casefold(), tid))
        if st.session_state.get("a_topic_id") not in ids:
            st.session_state["a_topic_id"] = None
        tid = fields[1].selectbox("Chủ đề", ids, index=None, key="a_topic_id", placeholder="Tìm và chọn chủ đề…",
                                  format_func=lambda value: topic_nodes[value]["name"] + " · " + KINDS[topic_nodes[value]["label"]])
        edition = fields[2].selectbox("Kỳ nghiên cứu", [None, *editions], key="a_topic_edition", format_func=lambda value: value or "Tất cả 5 kỳ")
    st.page_link("pages/1_Xu_huong.py", label="Về bảng xu hướng", icon=":material/arrow_back:", query_params={"venue_edition": edition or "all"})
    if tid is None:
        if st.session_state.get("a_invalid_topic_link"):
            st.warning("Chủ đề trong liên kết không có trong bản dữ liệu này. Chọn một chủ đề hợp lệ trong bộ lọc phía trên.")
        else:
            st.info("Chọn một chủ đề trong bộ lọc phía trên để xem tổ chức, hợp tác quốc gia và bài nguồn.")
            st.subheader("Bắt đầu từ một chủ đề có dữ liệu")
            popular = sorted(bundle["tables"]["topic_share"], key=lambda row: (-row["x"], row["topic_id"]))
            seen = set()
            for row in popular:
                if row["topic_id"] not in seen and row["x"]:
                    topic_link(row, row["edition"], row["topic_name"] + " · " + row["edition"])
                    seen.add(row["topic_id"])
                if len(seen) == 4:
                    break
        return
    st.session_state["a_invalid_topic_link"] = False
    st.query_params["topic_id"] = tid
    st.query_params["venue_edition"] = edition or "all"
    st.session_state["a_topic_link"] = (tid, edition or "all")
    st.subheader(topic_nodes[tid]["name"])
    st.caption(KINDS[topic_nodes[tid]["label"]] + " · " + (edition or "Toàn mẫu 5 kỳ"))
    baseline = query_results(str(ROOT), sig, tid, edition, 10, "snapshot", graph)
    share = data.topic_share(bundle, tid, edition)
    cards = st.columns(4)
    cards[0].metric("Bài có chủ đề / đủ điều kiện", f"{share['x']}/{share['n']}")
    cards[1].metric("Tỷ trọng trong mẫu", percent(share["share"]))
    cards[2].metric("Bài biết tổ chức tác giả", f"{baseline["Q1"][0]['n_topic_papers_with_affiliation']}/{baseline["Q1"][0]['n_topic_papers']}")
    cards[3].metric("Bài hợp tác quốc tế", f"{baseline["Q3"][0]['n_topic_papers_with_international_pair']}/{baseline["Q3"][0]['n_topic_papers']}")
    organizations, countries, proofs, related = st.tabs(["Tổ chức", "Hợp tác quốc gia", "Bài & bằng chứng", "Liên quan"])
    with organizations:
        mode, limit = ranking_options("a_query")
        try:
            q1 = query_results(str(ROOT), sig, tid, edition, limit, mode, graph)["Q1"]
        except data.DataError as error:
            st.error(str(error))
        else:
            st.subheader("Tổ chức có bài về chủ đề")
            st.caption(f"Bài xác định được tổ chức: {percent(q1[0]['affiliation_coverage'])}; theo cặp bài–tác giả: {percent(q1[0]['authorship_affiliation_coverage'])}. Số đếm giữ nguyên khi cắt bảng xếp hạng.")
            rows = [r for r in q1 if r["institution_id"] is not None]
            if rows:
                selected = table_view(rows, {"institution_name": "Tổ chức", "n_papers": "Số bài riêng biệt"}, "a-institutions")
                st.caption("Bài của tổ chức đang chọn: " + selected["institution_name"])
                paper_table(selected["source_papers"], "a-institution-papers")
            else:
                st.info("Chưa có tổ chức với affiliation hợp lệ theo đúng bài trong phạm vi này.")
    with countries:
        mode, limit = ranking_options("a_country")
        try:
            q3 = query_results(str(ROOT), sig, tid, edition, limit, mode, graph)["Q3"]
        except data.DataError as error:
            st.error(str(error))
        else:
            st.subheader("Cặp quốc gia hợp tác")
            st.caption(f"Bài xác định được quốc gia: {percent(q3[0]['country_coverage'])}; theo cặp bài–tác giả: {percent(q3[0]['authorship_country_coverage'])}. Quốc gia là nơi đặt tổ chức.")
            rows = [r for r in q3 if r["country_a_id"] is not None]
            if rows:
                selected = table_view(rows, {"country_a_name": "Quốc gia A", "country_b_name": "Quốc gia B", "n_papers": "Số bài riêng biệt"}, "a-countries")
                st.caption("Bài nguồn của cặp đang chọn")
                paper_table(selected["source_papers"], "a-country-papers")
            else:
                st.info("Chưa có cặp quốc gia với hai tác giả khác nhau trên cùng bài trong phạm vi này.")
    with proofs:
        sources = graph.paper_sources(tid, edition)[1]
        if not sources:
            st.info("Chưa thấy bài có chủ đề này trong mẫu của kỳ đã chọn.")
        else:
            paper_table([sources[pid] for pid in sorted(sources)], "a-all-topic-papers")
            ids = sorted(sources)
            if st.session_state.get("a_paper") not in ids:
                st.session_state["a_paper"] = ids[0]
            pid = st.selectbox("Bài để xem đồ thị và bằng chứng", ids, key="a_paper", format_func=lambda value: sources[value]["title"])
            records, shown = data.paper_graph(graph, pid, tid, bundle["config"]["display_defaults"]["max_graph_authors"], bundle["config"]["display_defaults"]["max_graph_nodes"])
            st.caption(f"Đồ thị con có hướng · {shown['nodes']} nút · {shown['authors_shown']}/{shown['authors_total']} tác giả hiển thị. Bấm nút bài để mở CVF.")
            render_subgraph(records, height=440)
            st.caption("Bài → chủ đề; tác giả → bài; tác giả → tổ chức; tổ chức → quốc gia. Màu theo loại nút.")
            evidence_ids = tuple(sorted({eid for edge in sources[pid]["topic_edges"] for eid in edge["evidence_ids"]}))
            with st.expander("Bằng chứng trích xuất và ID để đối chiếu"):
                for item in get_evidence(str(ROOT), sig, pid, evidence_ids):
                    st.write(item.get("evidence_text") or "Không có đoạn trích văn bản")
                    st.caption(item["evidence_id"])
                    st.code(json.dumps({k: item.get(k) for k in ("rule_id", "rule_version", "field_path", "start_char", "end_char", "text_version_id", "source_record_id")}, ensure_ascii=False, indent=2), language="json")
                    if item.get("source_url"):
                        st.link_button("Mở nguồn bằng chứng", item["source_url"])
                st.json(sources[pid]["topic_edges"])
    with related:
        left, right = st.columns(2)
        with left:
            st.subheader("Chủ đề tương tự")
            state, rows = data.similar_topics(ROOT, graph, tid)
            if state != "ready":
                st.info("Chưa có dữ liệu chủ đề tương tự đã xác nhận cùng bản dữ liệu này.")
            elif not rows:
                st.info("Không có chủ đề tương tự đạt ngưỡng trong bộ embedding đã bàn giao.")
            else:
                for row in rows:
                    topic_link(row, edition, f"{row['topic_name']} · cosine {row['cosine']:.3f}")
        with right:
            st.subheader("Nhóm đang làm chủ đề")
            state, rows = data.related_groups(ROOT, graph, tid, edition)
            if state != "ready":
                st.info("Chưa có phân nhóm đã xác nhận cùng bản dữ liệu này.")
            elif not rows:
                st.info("Chưa thấy nhóm có bài về chủ đề trong phạm vi này.")
            else:
                selected = table_view([dict(r, fraction=f"{r['n_topic_papers']}/{r['n_group_papers']}", proportion=percent(r["share"])) for r in rows],
                                      {"community_id": "Nhóm", "fraction": "Bài chủ đề / bài nhóm", "proportion": "Tỷ trọng trong nhóm"}, "a-related-groups")
                if edition is None:
                    st.caption("Chọn một kỳ nghiên cứu để mở nhóm ở đúng kỳ đó.")
                elif (ROOT / "app/pages/2b_Nhom.py").exists():
                    st.page_link("pages/2b_Nhom.py", label="Mở nhóm " + selected["community_id"],
                                 query_params={"community": selected["community_id"], "edition": edition, "topic": tid})
                else:
                    st.caption("Trang Nhóm sẽ mở được khi phần giao diện nhóm được bàn giao.")
