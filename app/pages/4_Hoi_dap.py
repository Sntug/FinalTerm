import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.lib import apply_theme, render_subgraph
from app.lib.data import TABLES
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
        st.caption(f"Ý định: {INTENTS[answer['intent']]} · định tuyến bằng {route} · {answer['latency_s']:.1f} giây")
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
        if answer["intent"] == "groups_for_topic" and answer["answered"] and (ROOT / TABLES["topic_leaders"]).exists():
            st.page_link("pages/2b_Nhom.py", label="Đối chiếu trên trang Nhóm",
                         query_params={"topic": found["topic_id"], "edition": found["venue_edition"],
                                       "community": found["community_id"]})
        if answer["graph"]:
            if st.toggle("Xem đường đi trên đồ thị", key=f"graph-{answer['number']}"):
                render_subgraph(answer["graph"], height=480)


apply_theme("Hỏi đáp")
st.title("Hỏi đáp trên đồ thị")
config = data.load_config()
if config["use_fixtures"] and any(not (ROOT / TABLES[name]).exists() for name in H10):
    st.warning("Chưa có đủ bảng xu hướng và bảng nhóm chính thức: phần thiếu đang lấy từ **dữ liệu mẫu**, "
               "không dùng làm kết quả.")
check = ROOT / "outputs/trend/snapshot_check.json"
if not check.exists() or not json.loads(check.read_text("utf-8")).get("locked"):
    st.caption("Đồ thị Neo4j đang là bản thử, snapshot chưa khóa.")

summary = ROOT / "outputs/trend/sna/summary.json"
if summary.exists():
    measured = json.loads(summary.read_text("utf-8"))["snapshot"]["project_id"]
    if measured != config["project_id"]:
        st.caption(f"Bảng nhóm H9 đang tính trên {measured}, truy vấn chạy trên {config['project_id']}: "
                   "trang Nhóm có thể khác cho tới khi chạy lại H9 trên snapshot chính thức.")
turns = st.session_state.setdefault("rag_turns", [])
use_slm = st.sidebar.toggle("Diễn giải bằng SLM (cần Ollama)", value=True)
if st.sidebar.button("Xóa hội thoại"):
    turns.clear()
context = turns[-1]["context"] if turns else {}
parts = [context.get("conference"),
         f"{context['edition_from']} → {context['edition_to']}" if context.get("edition_from") else None,
         f"kỳ {context['venue_edition']}" if context.get("venue_edition") else None,
         f"chủ đề {context['topic_id']}" if context.get("topic_id") else None,
         f"nhóm {context['community_id']}" if context.get("community_id") else None]
st.sidebar.markdown("**Ngữ cảnh đang xét**")
st.sidebar.write(" · ".join(part for part in parts if part) or "chưa có")

asked = None
for column, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
    if column.button(example):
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
