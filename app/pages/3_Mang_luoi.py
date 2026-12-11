"""Explore saved SNA results and a snapshot-verified collaboration graph."""
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import load_table
from lib.sna import edition_order, ranked_groups, small_world_assessment, snapshot_header
from app.a.graph_view import render_subgraph
from app.lib.network_view import display_graph, edition_members, network_records
from app.lib.theme import apply_theme, page_intro, bar_chart, finding

HEADERS = {"name": "Tên", "country_code": "Quốc gia", "pagerank": "PageRank", "rank": "Hạng toàn mạng",
           "degree": "Số đối tác", "strength": "Tổng trọng số", "n_papers": "Số bài (mọi kỳ)",
           "n_edition_papers": "Số bài trong kỳ", "core_number": "k-core", "in_main_core": "Thuộc lõi k cao nhất",
           "community_id": "Cộng đồng", "is_community_core": "Hạt nhân nhóm",
           "n_active_authors": "Tác giả hoạt động", "hub": "Hạt nhân"}

apply_theme("Phân tích mạng xã hội")
page_intro("Phân tích mạng xã hội",
           "Tìm tác giả nổi bật, các nhóm hợp tác và khoảng cách giữa mọi người.")
summary, _ = snapshot_header(check_graph=False)
try:
    communities = load_table("communities")
    kcore = load_table("kcore")
    author_pagerank = load_table("pagerank_author")
    ranking = load_table("group_ranking")
except (OSError, ValueError):
    st.error("Thiếu bảng phân tích mạng. Cần đủ gói SNA cùng bản dữ liệu để xem kết quả.")
    st.stop()

network = summary["coauthor"]
distances = summary["distances"]
louvain, core = summary["louvain"], summary["kcore"]
names = dict(zip(kcore.author_id, kcore["name"]))
sizes = communities.community_id.value_counts()
hubs = dict(zip(kcore.community_id[kcore.is_community_core == 1], kcore["name"][kcore.is_community_core == 1]))
editions = sorted(summary.get("periods", {}).get("with_data", []), key=edition_order)
graph = None
try:
    with st.spinner("Đang kiểm tra dữ liệu đồ thị…"):
        graph = display_graph(summary["snapshot"])
except (OSError, ValueError, KeyError):
    st.warning("Chưa có đồ thị đúng bản dữ liệu để hiển thị. Các bảng SNA đã lưu vẫn xem được; bộ lọc kỳ tạm tắt.")

a, b, c, d = st.columns(4)
a.metric("Tác giả · toàn mạng", f"{network['nodes']:,}")
b.metric("Cặp đồng tác giả · toàn mạng", f"{network['edges']:,}")
c.metric("Nhóm trong cụm lớn nhất", louvain["communities"], help="Louvain chỉ chạy trên thành phần liên thông lớn nhất.")
d.metric("Tác giả trong cụm lớn nhất / tổng (LCC)", f"{network['lcc_nodes']:,}/{network['nodes']:,}")
st.caption("Số liệu toàn mẫu · Bộ lọc chỉ đổi danh sách và hình kết nối ở tab đầu tiên.")

rank_tab, groups_tab, distance_tab = st.tabs(
    ["Ai nổi bật?", "Nhóm hợp tác", "Khoảng cách kết nối"])
with rank_tab:
    with st.container(border=True, key="network-filters"):
        st.markdown("**Lọc xếp hạng & kết nối**")
        fields = st.columns(3)
        kind = fields[0].radio("Mạng", ["Tác giả", "Tổ chức"], horizontal=True)
        choice = fields[1].selectbox("Kỳ", ["Tất cả"] + editions, disabled=graph is None)
        edition = None if choice == "Tất cả" or graph is None else choice
        if kind == "Tác giả":
            id_column = "author_id"
            table = author_pagerank.merge(kcore.drop(columns="name"), on="author_id", how="left")
            max_core = int(kcore.core_number.max()) if len(kcore) else 0
            lcc_only = st.checkbox("Chỉ xem cụm lớn nhất (LCC)", key="network_lcc_only")
            if lcc_only:
                table = table[table.community_id.str.startswith("L")]
            in_edition = ranked_groups(ranking, edition).community_id if edition else sizes.index
            group_options = ["Tất cả"] + [cid for cid in in_edition if not lcc_only or cid.startswith("L")]
            if st.session_state.get("network_group", "Tất cả") not in group_options:
                st.session_state["network_group"] = "Tất cả"
            community = fields[2].selectbox("Nhóm hợp tác", group_options, key="network_group",
                format_func=lambda cid: cid if cid == "Tất cả" else f"{cid} · {sizes[cid]} tác giả · {hubs.get(cid, '?')}")
            if community != "Tất cả":
                table = table[table.community_id == community]
        else:
            id_column, community = "institution_id", "Tất cả"
            table = load_table("pagerank_institution")
        search = st.text_input("Tìm tác giả / tổ chức", placeholder="Nhập tên cần tìm", key="network_search")
        with st.expander("Tùy chọn hiển thị & lõi kết nối"):
            options = st.columns(2)
            top_n = options[0].slider("Số tác giả / tổ chức", 5, 100, 20)
            if kind == "Tác giả":
                min_core = options[1].slider("Số kết nối tối thiểu trong lõi (k-core)", 0, max(1, max_core), 0, key="min_core",
                                              help="Giữ tác giả thuộc lõi k: mỗi người có ít nhất k kết nối trong lõi.")
                table = table[table.core_number >= min_core]
        if edition:
            counts = edition_members(graph, edition)
            table = table[table[id_column].isin(counts)]
            table = table.assign(n_edition_papers=table[id_column].map(counts))
        if search.strip():
            table = table[table["name"].str.contains(search.strip(), case=False, regex=False, na=False)]
        top = table.sort_values("rank").head(top_n)

    st.subheader("Ai có vị trí nổi bật trong mạng?")
    st.caption(f"Đang xem: {kind} · {edition or 'Tất cả kỳ'} · {len(top)}/{len(table)} kết quả khớp bộ lọc.")
    if top.empty:
        st.info("Không có kết quả khớp. Thử xóa bộ lọc để xem lại danh sách.")
        def reset_network_filters():
            st.session_state["network_search"] = ""
            st.session_state["network_group"] = "Tất cả"
            st.session_state["min_core"] = 0
            st.session_state["network_lcc_only"] = False
        st.button("Xóa bộ lọc tên, nhóm và lõi", on_click=reset_network_filters)
    else:
        finding(str(top.iloc[0]["name"]) + " đứng đầu danh sách đang xem",
                "Xem hình bên dưới để biết những kết nối giữa các tác giả hoặc tổ chức.")
        bar_chart(top.head(10), "name", "pagerank", "Vị trí trong mạng · 10 kết quả đầu")
        st.caption("Vị trí trong mạng hợp tác của mẫu; không đánh giá chất lượng công trình.")
        st.markdown("#### Kết nối giữa các kết quả đang xem")
        if graph is not None:
            records = network_records(graph, top[id_column], edition)
            render_subgraph(records, height=620)
            edge_count = sum("source" in row for row in records)
            st.caption(f"{len(top)} nút · {edge_count} cạnh trong đồ thị con. "
                       "Kéo để xem rộng hơn, cuộn để phóng to. Số trên cạnh là số bài chung; khi dày ưu tiên số lớn. Phóng to để xem thêm, rê chuột để xem tên đầy đủ.")
        else:
            st.info("Đồ thị đang chờ dữ liệu cùng snapshot; xem bảng xếp hạng bên dưới.")
        with st.expander("Bảng xếp hạng chi tiết & tải dữ liệu"):
            group_columns = ["in_main_core", "community_id", "is_community_core"]
            hidden = [id_column, "community_pagerank", *group_columns]
            st.dataframe(top.drop(columns=[c for c in hidden if c in top]).rename(columns=HEADERS),
                         hide_index=True, width="stretch", column_config={
                             "PageRank": st.column_config.NumberColumn(format="%.6f")})
            st.download_button("Tải toàn bộ kết quả khớp bộ lọc", table.sort_values("rank").drop(columns=group_columns, errors="ignore").to_csv(index=False).encode("utf-8-sig"),
                               file_name="network_ranking.csv", mime="text/csv")
        if community != "Tất cả":
            st.page_link("pages/2b_Nhom.py", label=f"Khám phá nhóm {community}",
                         query_params={"community": community, **({"edition": edition} if edition else {})})

    with st.expander("Cách xếp hạng · PageRank"):
        st.write("PageRank tính vị trí từ mạng hợp tác, có trọng số là số bài chung. Điểm và hạng tính trên toàn mẫu; bộ lọc chỉ chọn người hiển thị.")

with groups_tab:
    st.subheader("Những cộng đồng nào cùng nghiên cứu?")
    st.write("Nhóm hợp tác được nhận diện từ các bài viết chung. Người nổi bật trong nhóm là người có vị trí kết nối cao nhất trong nhóm đó.")
    with st.expander("Phương pháp phân tích · Louvain, hạt nhân & k-core"):
        st.write(f"Louvain chia {network['lcc_nodes']:,} tác giả trong LCC thành {louvain['communities']} cộng đồng: ưu tiên những người có nhiều bài chung trong nhóm hơn mức kỳ vọng ngẫu nhiên. Trọng số cạnh là số bài chung; thuật toán chuyển/gộp nhóm để tăng modularity. Số nhóm là kết quả tìm được, không đặt trước.")
        st.write("Mục đích là tìm các nhóm có kết nối cộng tác tập trung để xem quy mô và người kết nối nổi bật. Các cộng đồng vẫn có thể nối với nhau; cộng đồng không đồng nghĩa cụm rời nhau, nhãn chủ đề hay lab chính thức.")
        st.caption("Hạt nhân là người có PageRank nội bộ cao nhất. Lõi k-core giữ những người có ít nhất k đối tác ngay trong lõi; đây là cách đo khác với cộng đồng Louvain.")
    a, b, c = st.columns(3)
    a.metric("Mức phân chia nhóm · LCC", f"{louvain['modularity']:.3f}", help="Modularity trên LCC: kết nối trong nhóm nhiều hơn kỳ vọng ngẫu nhiên bao nhiêu; không phải độ chính xác.")
    b.metric("Bậc lõi cao nhất (k)", core["k_max"], help="k lớn nhất sao cho mỗi người trong lõi vẫn có ít nhất k đối tác ngay trong lõi; khác LCC.")
    c.metric("Tác giả trong lõi k cao nhất", f"{core['main_core_size']}/{network['nodes']}")
    with st.expander("Phạm vi nhóm và cách đọc mã"):
        st.write("Toàn mẫu, không theo bộ lọc tab đầu. Nhóm L: cộng đồng Louvain trong cụm lớn nhất; C: cụm nhỏ từ 2 người; S: tác giả đứng riêng. Các nhóm suy từ bài chung có thể khác phòng nghiên cứu chính thức.")
        st.caption(f"Ngoài cụm lớn nhất: {summary['small_components']['groups']} nhóm nhỏ và {network['isolated_authors']} tác giả đứng riêng.")
    left, right = st.columns(2)
    with left:
        largest = sizes.head(12).rename_axis("Nhóm").reset_index(name="Số tác giả")
        bar_chart(largest, "Nhóm", "Số tác giả", "Quy mô 12 nhóm lớn nhất", color="#54A24B", suffix=" tác giả")
    with right:
        st.markdown("#### Những người thuộc lõi kết nối chặt chẽ")
        st.dataframe(kcore.loc[kcore.in_main_core == 1, ["name", "core_number", "community_id"]].rename(columns=HEADERS),
                     hide_index=True, width="stretch")
        st.caption("Hạt nhân cộng đồng và lõi k-core là hai khái niệm khác nhau; một người có thể thuộc cả hai.")
    if editions:
        group_edition = st.selectbox("Kỳ xem nhóm nổi bật", editions, index=len(editions)-1)
        groups = ranked_groups(ranking, group_edition).head(20)
        groups = groups.assign(hub=groups.core_author_id.map(names))
        st.dataframe(groups[["rank", "community_id", "n_papers", "n_active_authors", "hub"]]
                     .rename(columns={**HEADERS, "rank": "Hạng trong kỳ"}), hide_index=True, width="stretch")

with distance_tab:
    st.subheader("Các tác giả cách nhau bao nhiêu bước?")
    st.caption("Một bước = hai người cùng viết bài. Tính trên toàn mẫu; trung bình chỉ gồm các cặp có đường nối.")
    a, b, c = st.columns(3)
    a.metric("Số bước trung bình · cụm lớn nhất (LCC)", f"{distances['l_lcc']:.2f}",
             help="Trung bình đường đi ngắn nhất của mọi cặp tác giả trong cụm liên thông lớn nhất. A–B–C là 2 bước.")
    b.metric("Trung bình mọi cặp có đường đi", f"{distances['l_reachable']:.2f}",
             help="Cộng số bước ngắn nhất trên các cặp có đường đi ở mọi thành phần rồi chia số cặp đó; bỏ các cặp không có đường đi.")
    c.metric("Tỷ lệ cặp có đường đi", f"{distances['reachable_share']:.1%}",
             help="Số cặp có đường đi / tổng số cặp tác giả khác nhau; không đếm hai lần A–B và B–A.")
    st.caption(f"{distances['reachable_pairs']:,}/{distances['total_pairs']:,} cặp có đường đi · "
               f"{network['components']:,} thành phần liên thông · đường kính LCC: {distances['lcc_diameter']} bước.")
    world = summary.get("small_world")
    if world:
        assessment = small_world_assessment(summary)
        if assessment["lcc"] is True:
            st.success(f"LCC · đạt tiêu chí small-world σ > 1: σ = {assessment['sigma']:.2f}. "
                       f"Kết luận áp dụng cho {network['lcc_nodes']:,}/{network['nodes']:,} tác giả trong cụm lớn nhất.")
        elif assessment["lcc"] is False:
            st.info(f"LCC · chưa đạt tiêu chí small-world σ > 1: σ = {assessment['sigma']:.2f}.")
        else:
            st.info("LCC · chưa đủ số liệu σ hợp lệ để đánh giá small-world.")
        if network["components"] > 1:
            st.info(f"Toàn mạng · chưa kết luận small-world: có {network['components']:,} thành phần liên thông rời nhau. "
                    "σ đang đo trên LCC; khoảng cách trung bình cho mọi cặp toàn mạng không hữu hạn vì có cặp không có đường đi.")
        elif assessment["whole_network"] is True:
            st.success("Toàn mạng · đạt tiêu chí small-world σ > 1 vì toàn mạng liên thông và trùng với LCC.")
        elif assessment["whole_network"] is False:
            st.info("Toàn mạng · chưa đạt tiêu chí small-world σ > 1; toàn mạng trùng với LCC.")
        else:
            st.info("Toàn mạng · chưa đủ số liệu để đánh giá small-world.")
    histogram = distances.get("histogram_reachable", {})
    if histogram:
        x = sorted(map(int, histogram))
        figure = go.Figure(go.Bar(x=x, y=[histogram[str(k)] for k in x], marker_color="#4C78A8",
                                  hovertemplate="%{x} bước · %{y:,} cặp<extra></extra>"))
        figure.update_layout(title="Phân bố khoảng cách giữa các cặp có đường đi",
                             xaxis_title="Khoảng cách ngắn nhất (số bước)", yaxis_title="Số cặp tác giả", height=340)
        st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
    if world:
        with st.expander(f"Đối chiếu với {world['networks']} mạng tham chiếu & quy tắc kết luận"):
            st.dataframe(pd.DataFrame([
                {"Chỉ số": "Khoảng cách L", "LCC thật": distances["l_lcc"], "Tham chiếu (TB)": world["l_rand"]["mean"],
                 "Tham chiếu nhỏ nhất": world["l_rand"]["min"], "Tham chiếu lớn nhất": world["l_rand"]["max"]},
                {"Chỉ số": "Hệ số gom cụm C", "LCC thật": world["clustering_lcc"], "Tham chiếu (TB)": world["c_rand"]["mean"],
                 "Tham chiếu nhỏ nhất": world["c_rand"]["min"], "Tham chiếu lớn nhất": world["c_rand"]["max"]},
            ]), hide_index=True, width="stretch")
            st.latex(r"\sigma = \frac{C/C_{rand}}{L/L_{rand}}")
            st.write("Tiêu chí hiện hành: σ > 1 trên LCC. C đo mức bạn đồng tác giả của một người cũng cộng tác với nhau; L là số bước ngắn nhất trung bình. C_rand và L_rand lấy trung bình từ các mạng tham chiếu.")
            st.caption(f"σ = {assessment['sigma']:.2f}; L/L_rand = {world['path_ratio']:.2f} (số liệu mô tả, không dùng làm ngưỡng bổ sung)." if assessment['sigma'] is not None else "σ chưa xác định.")
            st.caption("Chỉ kết luận cho LCC; khi toàn mạng liên thông và trùng với LCC mới mở rộng kết luận cho toàn mạng.")
            st.markdown("Định nghĩa tham khảo: [hệ số small-world σ · NetworkX](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.smallworld.sigma.html).")
            st.caption("Mạng tham chiếu liên thông giữ dãy bậc, chỉ so trên LCC. Hệ số gom cụm bị đẩy cao vì mỗi bài tạo một clique (mọi đồng tác giả nối nhau).")
