import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.lib import apply_theme, render_subgraph
from app.lib.data import TABLES, table_path
from app.lib.release import active_release
from app.lib.theme import page_intro
from src import slm
from src.rag import data, engine

INTENTS = {"trend": "Xu hướng", "groups_for_topic": "Nhóm làm chủ đề", "group_topics": "Nhóm làm gì",
           "org": "Tổ chức / quốc gia", "out_of_scope": "Ngoài phạm vi"}
H10 = ("topic_share", "topic_change", "emerging", "venue_gap_2025", "comparability", "topic_leaders")
EXAMPLES = ("Chủ đề nào tăng mạnh nhất ở CVPR?", "Nhóm nào đang làm chủ đề đó?", "Tổ chức nào làm NeRF?")


def marked(answer):
    text = answer["text"]
    ids = re.findall(r"(?:cvf|author:openalex|institution:openalex|task|method|dataset):[\w:-]*\w", text)
    for found in sorted(set(ids), key=len, reverse=True):
        text = re.sub(rf"(?<![\w:`-]){re.escape(found)}(?![\w:`-])", f"`{found}`", text)
    return text.replace("\n", "  \n").replace("  \n- ", "\n- ")


def show(answer):
    with st.chat_message("user"):
        st.write(answer["question"])
    with st.chat_message("assistant"):
        if answer["fixture"]:
            st.badge("dữ liệu mẫu", color="orange")
        route = "luật" if answer["route_by"] == "rules" else "SLM"
        st.caption(f"{INTENTS[answer['intent']]} · {answer['latency_s']:.1f} giây")
        if answer["explanation"]:
            st.info(answer["explanation"])
        st.markdown(marked(answer))
        for note in answer["notes"]:
            if note.startswith("Đối soát lệch"):
                st.warning(note)
            else:
                st.caption(note)
        if answer["papers"]:
            with st.expander(f"Bài được trích ({len(answer['papers'])})"):
                for paper_id, paper in answer["papers"].items():
                    title, url = paper.get("title"), paper.get("cvf_url")
                    link = f" — [{title or 'mở bài'}]({url})" if url else f" — {title}" if title else ""
                    st.markdown(f"- `{paper_id}`{link}")
        if answer["sources"]:
            with st.expander("Bảng và truy vấn đã dùng"):
                for source in answer["sources"]:
                    st.markdown(f"**{source['name']}** · `{source['path']}`"
                                + (" · dữ liệu mẫu" if source["fixture"] else ""))
                    params = {key: f"{len(value)} tác giả" if key == "author_ids" and value else value
                              for key, value in source["params"].items()}
                    if params:
                        st.caption(json.dumps(params, ensure_ascii=False))
                    if source["path"].endswith(".cypher"):
                        st.code((ROOT / source["path"]).read_text("utf-8"), language="cypher")
        found = answer["context"]
        if answer["intent"] == "groups_for_topic" and answer["answered"] and table_path("topic_leaders").exists():
            st.page_link("pages/2b_Nhom.py", label="Đối chiếu trên trang Nhóm",
                         query_params={"topic": found["topic_id"], "edition": found["venue_edition"],
                                       "community": found["community_id"]})
        if answer["graph"]:
            if st.toggle("Xem đường đi trên đồ thị", key=f"graph-{answer['number']}"):
                render_subgraph(answer["graph"], height=480)


apply_theme("Hỏi đáp")
page_intro("Hỏi đáp trên đồ thị", "Chọn câu hỏi mẫu hoặc nhập điều bạn muốn tìm hiểu. Mở bài nguồn để kiểm tra câu trả lời.")
rel = active_release(ROOT)
config = data.load_config()
if config["use_fixtures"] and any(not table_path(name).exists() for name in H10):
    st.warning("Chưa có đủ bảng xu hướng và bảng nhóm chính thức: phần thiếu đang lấy từ **dữ liệu mẫu**, "
               "không dùng làm kết quả.")
check = ROOT / rel["snapshot_check"]
if not check.exists() or not json.loads(check.read_text("utf-8")).get("locked"):
    st.caption("Đồ thị Neo4j đang là bản thử, snapshot chưa khóa.")

summary = ROOT / rel["sna_summary"]
if summary.exists():
    measured = json.loads(summary.read_text("utf-8"))["snapshot"]["project_id"]
    if measured != config["project_id"]:
        st.caption(f"Bảng nhóm H9 đang tính trên {measured}, truy vấn chạy trên {config['project_id']}: "
                   "trang Nhóm có thể khác cho tới khi chạy lại H9 trên snapshot chính thức.")
with st.expander("Cách tìm câu trả lời · GraphRAG & mô hình ngôn ngữ"):
    st.write("Ứng dụng tìm số liệu và lần theo nhiều bước kết nối: nhóm → tác giả → bài báo → chủ đề. Bài nguồn và đường đi được đính kèm khi có dữ liệu truy vấn (GraphRAG / multi-hop).")
    settings = engine.slm_config(config)
    st.caption("Mô hình cấu hình: " + str(settings.get("model", "xem cấu hình SLM")) + ". Bật diễn giải trong Tùy chọn trả lời khi Ollama sẵn sàng. Số liệu được đối chiếu trước khi hiển thị.")
turns = st.session_state.setdefault("rag_turns", [])
with st.container(border=True, key="chat-options"):
    options, actions = st.columns([3, 1], vertical_alignment="bottom")
    with options.expander("Tùy chọn trả lời"):
        use_slm = st.toggle("Thêm diễn giải bằng mô hình ngôn ngữ (SLM)", value=False,
                            help="Bật khi Ollama đã sẵn sàng. Khi tắt, câu trả lời vẫn truy xuất bảng và đồ thị theo luật.")
    if actions.button("Xóa hội thoại", width="stretch"):
        turns.clear()
    context_display = st.container()
context = turns[-1]["context"] if turns else {}
parts = [context.get("conference"),
         f"{context['edition_from']} → {context['edition_to']}" if context.get("edition_from") else None,
         f"kỳ {context['venue_edition']}" if context.get("venue_edition") else None,
         f"chủ đề {context['topic_id']}" if context.get("topic_id") else None,
         f"nhóm {context['community_id']}" if context.get("community_id") else None]
with context_display:
    st.caption("Ngữ cảnh đang xét: " + (" · ".join(part for part in parts if part) or "chưa có"))

asked = None
if not turns:
    st.info("Chọn câu hỏi để bắt đầu. Sau đó bạn có thể hỏi tiếp về chủ đề vừa tìm được.")
for column, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
    if column.button(example, disabled=(example == EXAMPLES[1] and not context.get("topic_id")), width="stretch"):
        asked = example
history = st.container()
asked = st.chat_input("Hỏi bằng tiếng Việt hoặc tiếng Anh", height=96) or asked
if asked:
    with st.spinner("Đang truy xuất dữ liệu…"):
        answer = engine.ask(asked, context, slm=slm if use_slm else None, explain=use_slm)
    turns.append(answer | {"number": len(turns)})
    st.rerun()
with history:
    for turn in turns:
        show(turn)
