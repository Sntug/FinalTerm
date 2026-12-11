import streamlit as st
from html import escape
from pathlib import Path

LABEL_COLORS = {
    "Paper": "#4C78A8",
    "Author": "#F58518",
    "Institution": "#54A24B",
    "Country": "#B279A2",
    "VenueEdition": "#E45756",
    "Task": "#72B7B2",
    "Method": "#EECA3B",
    "Dataset": "#9D755D",
}

THEME = {
    "title": "CV Trend Radar",
    "icon": "📡",
    "primary": "#4C78A8",
    "up": "#54A24B",
    "down": "#E45756",
    "neutral": "#9AA0A6",
    "label_colors": LABEL_COLORS,
    "default_node_color": "#BAB0AC",
    "edge_color": "#8A8F98",
}


def apply_theme(title=None, section=None):
    st.set_page_config(page_title=title or THEME["title"], page_icon=THEME["icon"], layout="wide")
    section = section or ("chat" if title and "Hỏi" in title else "network" if title and ("mạng" in title or "Nhóm" in title) else "topic" if title and "chủ đề" in title.lower() else "trend")
    accent, pale = {"trend": ("#235ab5", "#edf4ff"), "network": ("#a7470a", "#fff3e5"),
                    "topic": ("#087253", "#e9f8f1"), "chat": ("#7241b3", "#f4edff")}[section]
    st.markdown(f"<style>:root{{--section-color:{accent};--section-pale:{pale};}}</style>", unsafe_allow_html=True)
    css = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    title_text = (title or "").lower()
    current = (0 if not title else 5 if "hỏi" in title_text else 4 if "nhóm" in title_text
               else 2 if "mạng" in title_text else 3 if "chủ đề" in title_text else 1)
    st.markdown(f"<style>.st-key-radar-nav-{current} a {{background:linear-gradient(110deg,#3568e8,#6651cc)!important;"
                "color:#fff!important;border-color:#7fa6ff88!important;box-shadow:0 4px 14px #070f2e35;}"
                f".st-key-radar-nav-{current} a p {{font-weight:750!important;}}</style>", unsafe_allow_html=True)
    with st.sidebar:
        st.markdown('<div class="radar-brand"><div class="radar-brand-icon">📡</div>'
                    '<div class="radar-brand-name">CV Trend Radar</div>'
                    '<div class="radar-brand-subtitle">Khám phá mạng nghiên cứu</div></div>'
                    '<div class="nav-label">KHÔNG GIAN KHÁM PHÁ</div>', unsafe_allow_html=True)
        for index, (path, label, icon) in enumerate((
            ("Home.py", "Bắt đầu", ":material/dashboard:"),
            ("pages/1_Xu_huong.py", "Xu hướng nghiên cứu", ":material/trending_up:"),
            ("pages/3_Mang_luoi.py", "Tác giả & kết nối", ":material/hub:"),
            ("pages/2a_Chu_de.py", "Khám phá chủ đề", ":material/search:"),
            ("pages/2b_Nhom.py", "Nhóm nghiên cứu", ":material/groups:"),
            ("pages/4_Hoi_dap.py", "Hỏi đáp", ":material/forum:"),
        )):
            with st.container(key=f"radar-nav-{index}"):
                st.page_link(path, label=label, icon=icon)
        st.markdown('<div class="radar-sidebar-note">CVPR · ICCV<br>Chủ đề · Con người · Kết nối</div>', unsafe_allow_html=True)


def page_intro(title, description):
    with st.container(key="page-hero"):
        st.markdown('<div class="page-kicker">KHÁM PHÁ NGHIÊN CỨU · CVPR / ICCV</div>', unsafe_allow_html=True)
        st.title(title)
        if description:
            st.write(description)


def finding(title, text):
    st.markdown(f'<div class="radar-finding"><strong>{escape(title)}</strong><div>{escape(text)}</div></div>', unsafe_allow_html=True)


def bar_chart(frame, name, value, title, color=None, suffix=""):
    """Display a saved ranking without recalculating its scores."""
    import plotly.graph_objects as go
    rows = frame.iloc[::-1]
    figure = go.Figure(go.Bar(
        x=rows[value], y=rows[name], orientation="h", marker_color=color or THEME["primary"],
        hovertemplate="%{y}<br>%{x:,.4g}" + suffix + "<extra></extra>"))
    figure.update_layout(title=title, height=max(300, 30 * len(rows) + 90), font=dict(size=13),
                         xaxis_title=title, yaxis_title=None, margin=dict(l=0, r=20, t=45, b=30))
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})
