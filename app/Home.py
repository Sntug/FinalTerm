"""An analysis-first landing page using published, snapshot-bound results."""
import json
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.a.ui import load_page
from app.a import data
from app.lib.data import ROOT
from app.lib.full_graph import render_full_graph
from app.lib.network_view import display_graph
from app.lib.release import active_release
from app.lib.theme import THEME, apply_theme, page_intro

apply_theme()
page_intro("Khám phá nghiên cứu Computer Vision",
           "Tìm chủ đề được quan tâm, khám phá nhóm tác giả và xem bài nghiên cứu gốc.")
bundle, _, _ = load_page()
summary = bundle["summary"]
editions = summary["editions"]
total = sum(row["selected_count"] for row in editions.values())
sna = None
try:
    candidate = json.loads((ROOT / active_release(ROOT)["sna_summary"]).read_text("utf-8"))
    snap = candidate["snapshot"]
    if (snap["snapshot_id"], snap["content_hash"], snap["project_id"]) == (
            bundle["config"]["snapshot_id"], bundle["config"]["content_sha256"], bundle["config"]["project_id"]):
        sna = candidate
except (OSError, ValueError, KeyError):
    pass

st.subheader("Toàn bộ graph nghiên cứu")
try:
    with st.spinner("Đang tải toàn bộ graph…"):
        graph = display_graph(dict(snapshot_id=bundle["config"]["snapshot_id"],
                                   content_hash=bundle["config"]["content_sha256"],
                                   project_id=bundle["config"]["project_id"]))
        node_count = len(graph.nodes)
        edge_count = sum(map(len, graph.outgoing.values()))
        st.caption(f"{node_count:,}/{node_count:,} nút · {edge_count:,}/{edge_count:,} cạnh · Tất cả {len(editions)} kỳ hội nghị")
        labels = {"Paper": "Bài nghiên cứu", "Author": "Tác giả", "Institution": "Tổ chức",
                  "Country": "Quốc gia", "VenueEdition": "Kỳ hội nghị", "Task": "Bài toán",
                  "Method": "Phương pháp", "Dataset": "Bộ dữ liệu"}
        st.markdown(" &nbsp; ".join(
            f'<span style="white-space:nowrap"><span style="color:{THEME["label_colors"][kind]}">●</span> {label}</span>'
            for kind, label in labels.items()), unsafe_allow_html=True)
        render_full_graph(graph, data.signature(graph=True))
    st.caption("Kéo để di chuyển, cuộn để phóng to/thu nhỏ, rê chuột để xem tên và loại kết nối. "
               "Bấm nút bài nghiên cứu để mở bài gốc. Dùng nút vừa khung để xem lại toàn bộ graph.")
except (OSError, ValueError, KeyError):
    st.warning("Chưa thể hiển thị graph đúng bản dữ liệu. Kiểm tra gói H8 đã khóa; các số liệu tổng quan bên dưới vẫn xem được.")

st.subheader("Dữ liệu bạn đang khám phá")
st.caption("350 bài mỗi kỳ · " + " · ".join(editions))
a, b, c, d = st.columns(4)
a.metric("Bài nghiên cứu trong mẫu", f"{total:,}", help="Số bài được chọn, không phải toàn bộ bài của các hội nghị.")
b.metric("Kỳ hội nghị", len(editions))
c.metric("Tác giả trong mạng", f"{sna['coauthor']['nodes']:,}" if sna else "Chưa có")
d.metric("Kết nối đồng tác giả", f"{sna['coauthor']['edges']:,}" if sna else "Chưa có",
         help="Số cặp tác giả duy nhất có bài chung; không phải tổng số bài hay tổng trọng số.")

if sna:
    network, distances = sna["coauthor"], sna["distances"]
    st.info(f"Trong mẫu này, {distances['reachable_share']:.1%} cặp tác giả có đường kết nối. "
            "Các nhóm hợp tác còn tách biệt; chưa đủ bằng chứng để kết luận mạng có tính chất thế giới nhỏ.")

with st.expander("Cách đọc số liệu và phạm vi kết luận"):
    quality_path = active_release(ROOT).get("quality_summary")
    if quality_path:
        quality = json.loads((ROOT / quality_path).read_text("utf-8"))
        if quality.get("snapshot_id") == bundle["config"]["snapshot_id"]:
            st.caption(f"Kiểm tra nhãn có hỗ trợ trên {quality['papers']} bài: "
                       f"{quality['correct']}/{quality['total_predicted']} quan hệ khớp "
                       f"({quality['precision_conservative']:.1%}, tính cả ca chưa rõ vào mẫu số). "
                       "Kết quả này chưa chứng minh độ chính xác trên toàn bộ dữ liệu.")
    st.write("**Tỷ trọng chủ đề = số bài có chủ đề / số bài đủ điều kiện của kỳ.** Một bài có thể có nhiều chủ đề; tổng tỷ trọng không nhất thiết bằng 100%.")
    st.write("**PageRank** đo vị trí trong mạng hợp tác của mẫu này; không phải chất lượng công trình hoặc mức nổi tiếng toàn ngành.")
    st.write("Chủ đề được trích từ tiêu đề và abstract. Thiếu thông tin tác giả, tổ chức hoặc chủ đề có thể làm giảm độ phủ phân tích.")
    st.caption("Nguồn: bảng xu hướng đã kiểm hash và kết quả SNA đã lưu có cùng snapshot. Trang tổng quan không cần kết nối Neo4j.")
    st.code(bundle["config"]["snapshot_id"], language=None)
