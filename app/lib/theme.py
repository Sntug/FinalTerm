import streamlit as st
from html import escape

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
    st.markdown("""<style>
    .block-container {max-width:1440px;padding-top:2.5rem;padding-bottom:3rem;}
    h1 {letter-spacing:-.035em;font-weight:750;color:var(--section-color);}
    [data-testid="stAppViewContainer"] {background:linear-gradient(150deg,var(--section-pale),#fff 38%);}
    [data-testid="stSidebar"] {background:#f4f6fc;}
    .page-kicker {color:var(--section-color);font-size:.78rem;font-weight:750;letter-spacing:.1em;margin-bottom:.5rem;}
    [data-testid="stMetric"] {border-top:4px solid var(--section-color) !important;}
    [data-testid="stTabs"] [aria-selected="true"] {color:var(--section-color);background:var(--section-pale);border-radius:8px 8px 0 0;}
    .st-key-start-trend,.st-key-start-network,.st-key-start-chat {padding:20px;border-radius:18px;min-height:205px;}
    .st-key-start-trend {background:#eaf2ff;border-top:5px solid #235ab5;}
    .st-key-start-network {background:#fff1df;border-top:5px solid #a7470a;}
    .st-key-start-chat {background:#f2eaff;border-top:5px solid #7241b3;}
    .st-key-start-trend a,.st-key-start-network a,.st-key-start-chat a {font-weight:700;}
    [data-testid="stSidebar"] [data-testid="stPageLink"]:nth-of-type(2) a {color:#235ab5;}
    h2,h3 {letter-spacing:-.02em;}
    [data-testid="stSidebarNav"] {display:none;}
    [data-testid="stSidebar"] {border-right:1px solid #dce5ef;}
    [data-testid="stMetric"] {background:var(--secondary-background-color,#f1f5f9);
        border:1px solid #dce5ef;border-radius:14px;padding:16px;height:100%;}
    [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;font-size:1.9rem;}
    [data-testid="stMetricLabel"] {white-space:normal;}
    [data-testid="stMetricLabel"] .stMarkdownEllipsis,
    [data-testid="stMetricLabel"] p {white-space:normal;overflow:visible;text-overflow:clip;}
    [data-testid="stVerticalBlockBorderWrapper"] {border-radius:14px;}
    [data-testid="stSidebar"] [data-testid="stPageLink"] a {padding:.55rem .75rem;border-radius:9px;}
    [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {background:rgba(76,120,168,.12);}
    [data-testid="stTabs"] button {font-weight:600;}
    button:focus-visible,a:focus-visible {outline:3px solid #4c78a8;outline-offset:3px;}
    @media(max-width:640px) {
        .block-container {padding:1.4rem 1rem 3rem;}
        h1 {font-size:1.9rem !important;}
        [data-testid="stMetricValue"] {font-size:1.4rem;}
        [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(4)) > [data-testid="stColumn"] {
            min-width:calc(50% - .5rem) !important;width:calc(50% - .5rem) !important;
            flex:1 1 calc(50% - .5rem) !important;
        }
    }
    </style>""", unsafe_allow_html=True)
    with st.sidebar:
        st.markdown("### 📡 CV Trend Radar")
        st.caption("KHÁM PHÁ MẠNG NGHIÊN CỨU")
        for path, label, icon in (
            ("Home.py", "Bắt đầu", ":material/dashboard:"),
            ("pages/1_Xu_huong.py", "Xu hướng nghiên cứu", ":material/trending_up:"),
            ("pages/3_Mang_luoi.py", "Tác giả & kết nối", ":material/hub:"),
            ("pages/2a_Chu_de.py", "Khám phá chủ đề", ":material/search:"),
            ("pages/2b_Nhom.py", "Nhóm nghiên cứu", ":material/groups:"),
            ("pages/4_Hoi_dap.py", "Hỏi đáp", ":material/forum:"),
        ):
            st.page_link(path, label=label, icon=icon)
        st.divider()
        st.caption("Trên điện thoại: mở menu góc trên trái để chuyển trang. Bộ lọc nằm ngay trong nội dung từng trang.")


def page_intro(title, description):
    st.markdown('<div class="page-kicker">KHÁM PHÁ NGHIÊN CỨU · CVPR / ICCV</div>', unsafe_allow_html=True)
    st.title(title)
    st.write(description)


def finding(title, text):
    st.markdown(f'<div style="background:var(--section-pale);border-left:5px solid var(--section-color);'
                f'padding:16px 20px;border-radius:12px;margin:12px 0 20px;color:#172b45">'
                f'<strong>{escape(title)}</strong><div>{escape(text)}</div></div>', unsafe_allow_html=True)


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
