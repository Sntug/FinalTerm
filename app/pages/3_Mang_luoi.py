import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import apply_theme, load_table, render_subgraph, run_cypher
from lib.sna import edition_order, ranked_groups, snapshot_header

HEADERS = {"name": "Tên", "country_code": "Quốc gia", "pagerank": "PageRank", "rank": "Hạng", "degree": "Bậc",
           "strength": "Bậc có trọng số", "n_papers": "Số bài", "n_edition_papers": "Số bài trong kỳ",
           "core_number": "k-core", "in_main_core": "Main core", "community_id": "Cộng đồng", "is_community_core": "Hạt nhân",
           "n_active_authors": "Tác giả hoạt động", "hub": "Hạt nhân"}

apply_theme("Mạng lưới")
st.title("Mạng lưới đồng tác giả và tổ chức")
summary, graph_ok = snapshot_header()
project_id = summary["snapshot"]["project_id"]
periods = summary.get("periods", {})
editions = sorted(periods.get("with_data", []), key=edition_order)

communities = load_table("communities")
kcore = load_table("kcore")
author_pagerank = load_table("pagerank_author")
ranking = load_table("group_ranking")
names = dict(zip(kcore.author_id, kcore["name"]))
sizes = communities.community_id.value_counts()
hubs = dict(zip(kcore.community_id[kcore.is_community_core == 1], kcore["name"][kcore.is_community_core == 1]))

kind = st.sidebar.radio("Mạng", ["Tác giả", "Tổ chức"])
choice = st.sidebar.selectbox("Kỳ", ["Tất cả"] + editions)
edition = None if choice == "Tất cả" else choice
top_n = st.sidebar.slider("Số node hạng đầu", 5, 100, 20)

if kind == "Tác giả":
    id_column, label = "author_id", "Author"
    table = author_pagerank.merge(kcore.drop(columns="name"), on="author_id", how="left")
    min_core = st.sidebar.slider("k-core tối thiểu", 0, int(kcore.core_number.max()), 0, key="min_core")
    table = table[table.core_number >= min_core]
    in_edition = ranked_groups(ranking, edition).community_id if edition else sizes.index
    community = st.sidebar.selectbox(
        "Cộng đồng", ["Tất cả"] + list(in_edition),
        format_func=lambda c: c if c == "Tất cả" else f"{c} · {sizes[c]} tác giả · {hubs.get(c, '?')}")
    if community != "Tất cả":
        table = table[table.community_id == community]
else:
    id_column, label, community = "institution_id", "Institution", "Tất cả"
    table = load_table("pagerank_institution")

if periods.get("without_data"):
    st.info("Chưa có dữ liệu cho kỳ: " + ", ".join(periods["without_data"]))

if edition and graph_ok:
    counts = {r["id"]: r["n_edition_papers"]
              for r in run_cypher("trend_net_members", project_id=project_id, venue_edition=edition)}
    table = table[table[id_column].isin(counts)]
    table = table.assign(n_edition_papers=table[id_column].map(counts))
elif edition:
    st.warning("Không lọc được theo kỳ khi không có Neo4j; bảng dưới là toàn snapshot.")
    edition = None

top = table.sort_values("rank").head(top_n)

st.subheader(f"PageRank {kind.lower()}")
st.caption("PageRank tính trên toàn snapshot (mọi kỳ, gồm cả node đứng riêng), trọng số là số bài chung. "
           "Bộ lọc kỳ, k-core và cộng đồng chỉ chọn node hiển thị; thứ hạng giữ nguyên.")
if top.empty:
    st.info("Không có node nào khớp bộ lọc.")
else:
    hidden = [id_column, "community_pagerank"]
    st.dataframe(top.drop(columns=[c for c in hidden if c in top.columns]).rename(columns=HEADERS), hide_index=True)

st.subheader("Đồ thị con")
if not graph_ok:
    st.info("Cần Neo4j đúng snapshot để vẽ đồ thị con.")
elif not top.empty:
    render_subgraph(run_cypher("trend_net_edges", project_id=project_id, ids=list(top[id_column]), venue_edition=edition))
    st.caption(f"{len(top)} node hạng đầu theo bộ lọc (nhãn {label}) và các cạnh hợp tác giữa chúng. "
               "Quan hệ hợp tác không có hướng; mũi tên chỉ là chiều lưu trong đồ thị.")

st.subheader("Cộng đồng và main core")
louvain, small, core = summary.get("louvain"), summary.get("small_components"), summary.get("kcore")
isolated = summary.get("coauthor", {}).get("isolated_authors")
if louvain and small and core:
    a, b, c, d, e = st.columns(5)
    a.metric("Cộng đồng Louvain (LCC)", louvain["communities"])
    b.metric("Modularity", f"{louvain['modularity']:.2f}")
    c.metric("Nhóm thành phần nhỏ", small["groups"])
    d.metric("k_max", core["k_max"])
    e.metric("Tác giả main core", core["main_core_size"])
    st.caption("Louvain chỉ chạy trên thành phần liên thông lớn nhất (mã L); mỗi thành phần nhỏ từ 2 người là một nhóm (mã C)"
               + (f"; mỗi tác giả không có đồng tác giả nào là một nhóm riêng (mã S, {isolated} nhóm). " if isolated is not None else ". ")
               + "Cộng đồng suy từ đồng tác giả có thể khác lab chính thức.")
if community != "Tất cả":
    query = {"community": community, **({"edition": edition} if edition else {})}
    st.page_link("pages/2b_Nhom.py", label=f"Mở trang Nhóm cho {community}", query_params=query)

left, right = st.columns(2)
with left:
    shown = edition or (editions[-1] if editions else None)
    if shown:
        st.markdown(f"**Nhóm nổi bật trong {shown}**")
        groups = ranked_groups(ranking, shown).head(20)
        groups = groups.assign(hub=groups.core_author_id.map(names))
        st.dataframe(groups[["rank", "community_id", "n_papers", "n_active_authors", "hub"]].rename(columns=HEADERS), hide_index=True)
with right:
    st.markdown("**Main core**")
    st.dataframe(kcore.loc[kcore.in_main_core == 1, ["name", "core_number", "community_id"]].rename(columns=HEADERS), hide_index=True)

st.subheader("Thế giới nhỏ")
st.caption("Mạng đồng tác giả vô hướng, toàn snapshot (không lọc theo kỳ); khoảng cách tính theo số cạnh.")
distances, network = summary.get("distances"), summary.get("coauthor")
if distances and network:
    a, b, c = st.columns(3)
    a.metric("Khoảng cách trung bình trong LCC", f"{distances['l_lcc']:.2f}")
    b.metric("Trung bình mọi cặp có đường đi", f"{distances['l_reachable']:.2f}")
    c.metric("Tỷ lệ cặp liên thông", f"{distances['reachable_share']:.1%}")
    st.write(f"{network['nodes']} tác giả, {network['edges']} cạnh, {network['components']} thành phần liên thông. "
             f"LCC: {network['lcc_nodes']} tác giả ({network['lcc_share']:.1%}), {network['lcc_edges']} cạnh, "
             f"đường kính {distances['lcc_diameter']}.")
else:
    st.info("summary.json chưa có ba số khoảng cách.")
world = summary.get("small_world")
if world:
    st.markdown(f"**So với {world['networks']} mạng tham chiếu liên thông giữ dãy bậc (trên LCC)**")
    st.dataframe(pd.DataFrame([
        {"Chỉ số": "Khoảng cách trung bình L", "LCC thật": distances["l_lcc"], "Tham chiếu (TB)": world["l_rand"]["mean"],
         "Min": world["l_rand"]["min"], "Max": world["l_rand"]["max"]},
        {"Chỉ số": "Hệ số gom cụm C", "LCC thật": world["clustering_lcc"], "Tham chiếu (TB)": world["c_rand"]["mean"],
         "Min": world["c_rand"]["min"], "Max": world["c_rand"]["max"]},
    ]), hide_index=True)
    verdict = world["conclusion"]
    st.info(verdict["text"])
    st.caption(f"Quy tắc kết luận: {verdict['rule']}. Hệ số gom cụm bị đẩy cao vì mỗi bài tạo một clique.")

st.subheader("Độ phủ và giới hạn")
coverage = summary.get("coverage", {})
if coverage:
    st.dataframe(pd.DataFrame([
        {"Kỳ": period, "Số bài": row["papers"],
         "Có tác giả định danh": f"{row.get('with_resolved_author', 0)} ({row.get('with_resolved_author', 0) / row['papers']:.1%})",
         "Có tổ chức": f"{row.get('with_affiliation', 0)} ({row.get('with_affiliation', 0) / row['papers']:.1%})"}
        for period, row in sorted(coverage.items(), key=lambda kv: edition_order(kv[0]))
    ]), hide_index=True)
    st.caption("Bài thiếu tác giả định danh không vào mạng tác giả; bài thiếu tổ chức không vào mạng tổ chức.")
else:
    st.info("summary.json chưa có số liệu độ phủ.")
cites = summary.get("cites")
if cites:
    st.caption(f"Trích dẫn trong mẫu: {cites['edges']} cạnh, {cites['share_citing_inside']:.1%} số bài có trích dẫn nội bộ; "
               "không dùng để xếp hạng.")
