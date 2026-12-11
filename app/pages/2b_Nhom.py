import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import apply_theme, load_table, render_subgraph, run_cypher
from lib import sna
from lib.sna import edition_order, evidence_texts, leader_rows, leader_view, members, ranked_groups
from lib.theme import page_intro

TOPIC_PAGE = Path(__file__).with_name("2a_Chu_de.py")
KINDS = {"Task": "Bài toán", "Method": "Phương pháp", "Dataset": "Bộ dữ liệu"}
NO_TOPIC = "(không lọc)"

apply_theme("Nhóm")
page_intro("Nhóm nghiên cứu", "Chọn một nhóm để xem thành viên, chủ đề quan tâm và bài nghiên cứu.")
rel = sna.active_release(sna.ROOT)
summary_path = sna.ROOT / rel["sna_summary"]
if not summary_path.exists():
    st.error(f"Chưa có {rel['sna_summary']} (H9). Chạy src.analysis.sna trước.")
    st.stop()
summary = json.loads(summary_path.read_text(encoding="utf-8"))
snapshot = summary["snapshot"]
if snapshot["path"] != rel["graph_dir"]:
    st.warning(f"Số liệu tạm: bảng mạng xã hội tính trên {snapshot['path']}, chưa phải snapshot chính thức.")
problem = sna.graph_problem(snapshot)
if problem:
    st.warning(problem)
graph_ok = problem is None
project_id = summary["snapshot"]["project_id"]
ranking = load_table("group_ranking")
communities = load_table("communities")
kcore = load_table("kcore")
pagerank = load_table("pagerank_author")
names = dict(zip(kcore.author_id, kcore["name"]))

asked_edition = st.query_params.get("edition")
asked_community = st.query_params.get("community")
asked_topic = st.query_params.get("topic")

editions = sorted(ranking.venue_edition.unique(), key=edition_order)
notes = []
topic_groups, found = [], None
known = set(communities.community_id)
if asked_edition and asked_edition not in editions:
    notes.append((st.warning, f"Kỳ {asked_edition} chưa có trong bảng nhóm."))
if asked_community and asked_community not in known:
    notes.append((st.warning, f"Không có cộng đồng {asked_community} trong communities.csv."))

with st.container(border=True, key="group-filters"):
    st.markdown("**Chọn nhóm nghiên cứu**")
    col_edition, col_topic, col_group = st.columns([1, 2, 2])
    edition = col_edition.selectbox("Kỳ", editions, key="edition",
                                    index=editions.index(asked_edition) if asked_edition in editions else len(editions) - 1)
    ranked = ranked_groups(ranking, edition)
    try:
        rows = leader_rows(load_table("topic_leaders"), edition)
    except FileNotFoundError:
        suffix = f" {asked_topic}" if asked_topic else ""
        notes.append((st.info, f"Chưa có dữ liệu H10b (outputs/trend/metrics/topic_leaders.csv) nên chưa trả lời được nhóm nào làm chủ đề{suffix}."))
        col_topic.selectbox("Chủ đề", [NO_TOPIC], disabled=True)
    except ValueError as exc:
        notes.append((st.error, str(exc)))
        col_topic.selectbox("Chủ đề", [NO_TOPIC], disabled=True)
    else:
        topics = sorted(rows.topic_id.unique())
        if asked_topic and asked_topic not in topics:
            notes.append((st.info, f"H10b chưa có nhóm nào cho chủ đề {asked_topic} ở {edition}."))
        topic_names = dict(zip(rows.topic_id, rows.topic_name)) if "topic_name" in rows else {}
        topic = col_topic.selectbox("Chủ đề", [NO_TOPIC] + topics, key="topic",
                                    format_func=lambda tid: topic_names.get(tid, tid),
                                    index=topics.index(asked_topic) + 1 if asked_topic in topics else 0)
        if topic != NO_TOPIC:
            found = rows[rows.topic_id == topic]
            topic_groups = list(dict.fromkeys(found.community_id))

    options = list(ranked.community_id)
    preferred = asked_community if asked_community in known else None
    if topic_groups and not preferred:
        preferred = next((c for c in topic_groups if c in known), None)
    if preferred and preferred not in options:
        options.append(preferred)
    by_id = ranked.set_index("community_id")

    def describe(cid):
        if cid not in by_id.index:
            return f"{cid} · không có bài trong {edition}"
        row = by_id.loc[cid]
        return f"{cid} · hạng {row['rank']} · {row.n_papers} bài · {names.get(row.core_author_id, '?')}"

    if options:
        community = col_group.selectbox("Nhóm hợp tác", options, format_func=describe, key="community",
                                        index=options.index(preferred) if preferred else 0)

for show, text in notes:
    show(text)
if found is not None:
    with st.expander("Các nhóm có bài về chủ đề đã chọn"):
        st.dataframe(leader_view(found), hide_index=True, width="stretch")
        st.caption("Mỗi bài chỉ tính một lần. Tỷ trọng = bài có chủ đề / tổng bài của nhóm trong kỳ.")
if not options:
    st.info(f"Không có nhóm nào trong {edition}.")
    st.stop()
group = members(communities, kcore, pagerank, community)
hub = group[group.is_community_core == 1]
core_id = hub.author_id.iloc[0] if len(hub) else None

a, b, c, d = st.columns(4)
if community in by_id.index:
    row = by_id.loc[community]
    a.metric("Hạng trong kỳ", f"{row['rank']}/{len(ranked)}",
             help="Xếp các nhóm có bài trong kỳ theo số bài giảm dần; hòa thì xét số tác giả hoạt động, rồi mã nhóm. Ví dụ 1/256 là đứng đầu 256 nhóm có bài.")
    b.metric("Bài trong kỳ", int(row.n_papers),
             help="Số bài riêng biệt trong kỳ có ít nhất một thành viên nhóm. Ví dụ một bài có 3 thành viên nhóm vẫn chỉ tính 1 bài; số này không lọc theo chủ đề.")
    c.metric("Tác giả hoạt động trong kỳ", int(row.n_active_authors),
             help="Số thành viên có ít nhất một bài trong kỳ. Ví dụ 23/47 nghĩa là 23 người trong nhóm 47 thành viên có bài ở kỳ đang chọn.")
else:
    a.metric("Hạng trong kỳ", "Không có bài")
d.metric("Thành viên", len(group),
         help="Tổng tác giả của nhóm trên toàn mẫu 5 kỳ. Ví dụ nhóm có 47 người nhưng chỉ 23 người có bài trong CVPR2026.")
scope = {"L": "Louvain trên thành phần liên thông lớn nhất", "C": "một thành phần liên thông nhỏ",
         "S": "một tác giả không có đồng tác giả trong dữ liệu"}[community[0]]
st.success(f"Người kết nối nổi bật trong nhóm: {names.get(core_id, 'chưa xác định')}")
with st.expander("Cách xác định nhóm và người nổi bật"):
    st.write(f"Nhóm đang xem: {scope}. L là nhóm Louvain bên trong LCC; C là một cụm riêng ngoài LCC; S là tác giả đứng riêng. Số sau chữ là thứ tự theo quy mô giảm dần trong từng loại, không phải hạng theo kỳ.")
    st.write("Ví dụ: A, B, C thường viết chung; D, E thường viết chung và C có bài với D. Louvain có thể chia hai nhóm L trong cùng mạng nối được. Nếu X, Y chỉ viết với nhau và không nối tới LCC thì họ thuộc một nhóm C.")
    st.caption("L024 là nhóm L số 024; C001 là cụm C số 001. Tên người đi kèm là người có PageRank nội bộ cao nhất, không mặc định là trưởng nhóm. Hạng theo kỳ tính theo số bài, rồi số tác giả hoạt động, rồi mã nhóm.")

st.subheader(f"Thành viên và vị trí trong mạng · {len(group)} tác giả")
st.dataframe(group[["name", "is_community_core", "community_pagerank", "core_number", "rank", "n_papers"]].rename(columns={
    "name": "Tên", "is_community_core": "Hạt nhân", "community_pagerank": "PageRank nội bộ",
    "core_number": "k-core", "rank": "Hạng PageRank chung", "n_papers": "Số bài (mọi kỳ)"}),
    hide_index=True, width="stretch", column_config={"PageRank nội bộ": st.column_config.NumberColumn(format="%.4f")})
st.caption("PageRank nội bộ đo vị trí trong nhóm; hạng PageRank chung so với toàn mạng. k-core biểu thị mức kết nối trong lõi.")

st.subheader(f"Chủ đề của nhóm trong {edition}")
if not graph_ok:
    st.info("Chưa kết nối được dữ liệu trực tiếp (Neo4j). Bạn vẫn có thể xem chủ đề và tổ chức từ bản lưu.")
    st.page_link("pages/2a_Chu_de.py", label="Khám phá chủ đề từ bản lưu", icon=":material/search:")
    st.stop()
limit = st.slider("Số chủ đề mỗi loại", 3, 20, 8)
result = run_cypher("trend_q1b", project_id=project_id, author_ids=list(group.author_id), core_author_id=core_id,
                    venue_edition=edition, limit=limit)
if asked_topic and not any(r["topic_id"] == asked_topic for r in result):
    requested = run_cypher("trend_q1b", project_id=project_id, author_ids=list(group.author_id), core_author_id=core_id,
                           venue_edition=edition, limit=1000)
    requested = [r for r in requested if r["topic_id"] == asked_topic]
    if requested:
        result += requested
        st.caption("Hiển thị thêm chủ đề trong liên kết để giữ ngữ cảnh xem bằng chứng.")
if not result:
    st.info("Không có bài của nhóm trong kỳ đã chọn. Hãy chọn kỳ khác.")
    st.stop()
totals = result[0]
st.caption(f"Nhóm có {totals['n_group_papers']} bài ({totals['n_group_text_papers']} bài đủ văn bản) "
           f"trên {totals['n_total_papers']} bài của {edition}. 1 bài có thể thuộc nhiều chủ đề.")
found_topics = {r["topic_id"]: r for r in result if r["topic_id"]}
if not found_topics:
    st.info("Không có Task/Method/Dataset nào được trích từ bài của nhóm trong kỳ này.")
    st.stop()
st.dataframe(pd.DataFrame([
    {"Loại": KINDS[r["topic_type"]], "Chủ đề": r["topic_name"], "ID": r["topic_id"],
     "Bài / bài đủ văn bản": f"{r['n_topic_papers']}/{r['n_group_text_papers']}",
     "Tỷ trọng": f"{r['n_topic_papers'] / r['n_group_text_papers']:.1%}" if r['n_group_text_papers'] else "N/A"}
    for r in found_topics.values()
]), hide_index=True)

selected = st.selectbox("Xem bằng chứng cho chủ đề", list(found_topics),
                        index=list(found_topics).index(asked_topic) if asked_topic in found_topics else 0,
                        format_func=lambda t: f"{KINDS[found_topics[t]['topic_type']]}: {found_topics[t]['topic_name']}")
papers = found_topics[selected]["source_papers"]
evidence = evidence_texts(summary["snapshot"]["path"])
st.dataframe(pd.DataFrame([
    {"Tiêu đề": p["title"],
     "Câu bằng chứng": " | ".join(evidence[e] for e in p["evidence_ids"] or [] if e in evidence),
     "CVF": p["cvf_url"], "Kỳ": p["venue_edition"], "Paper ID": p["paper_id"],
     "Evidence ID": ", ".join(p["evidence_ids"] or [])}
    for p in papers
]), hide_index=True, column_config={
    "Tiêu đề": st.column_config.TextColumn(width="medium"), "Câu bằng chứng": st.column_config.TextColumn(width="large"),
    "CVF": st.column_config.LinkColumn(display_text="mở bài", width="small")})

render_subgraph(run_cypher("trend_group_paths", project_id=project_id, author_ids=list(group.author_id),
                           topic_id=selected, paper_ids=[p["paper_id"] for p in papers]))
st.caption("Đường đi thật trong đồ thị: tác giả của nhóm → bài báo → chủ đề. Bấm node bài báo để mở trang CVF.")
if TOPIC_PAGE.exists():
    st.page_link("pages/2a_Chu_de.py", label="Mở trang Chủ đề cho chủ đề này",
                 query_params={"topic_id": selected, "venue_edition": edition})
