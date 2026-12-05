import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.text
import matplotlib.ticker
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "report" / "trend" / "figures"
SNA = ROOT / "outputs" / "trend" / "sna"

BLUE, ORANGE, GREEN, VERM, GREY, SKY = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#666666", "#56B4E9"
INK = "#222222"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#888888",
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.grid": True,
    "grid.color": "#e3e3e3",
    "grid.linewidth": 0.6,
    "axes.axisbelow": True,
    "savefig.dpi": 200,
    "figure.dpi": 100,
})


def vn(x, d=0):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def vg(v, _=None):
    return f"{v:g}".replace(".", ",")


def vfmt(ax, axis="x"):
    (ax.xaxis if axis == "x" else ax.yaxis).set_major_formatter(matplotlib.ticker.FuncFormatter(vg))


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def csv_rows(p):
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.08, metadata={"CreationDate": None, "ModDate": None, "Creator": None, "Producer": None})
    fig.savefig(OUT / f"{name}.png", dpi=200, bbox_inches="tight", pad_inches=0.08, metadata={"Software": None})
    plt.close(fig)


def box(ax, x, y, w, h, text, fc, tc="white", fs=8.5, bold=True):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.12",
                                fc=fc, ec="none", zorder=3))
    ax.text(x, y, text, ha="center", va="center", color=tc, fontsize=fs,
            fontweight="bold" if bold else "normal", zorder=4, linespacing=1.25)


def arrow(ax, p, q, rad=0.0, color=GREY, lw=1.3, style="-|>"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=10, lw=lw, color=color,
                                 connectionstyle=f"arc3,rad={rad}", zorder=2, shrinkA=0, shrinkB=0))


def fig_schema():
    from matplotlib.patches import Patch
    rc = jload(ROOT / "outputs/trend/snapshot_check.json")["conditions"]["recount"]["neo4j"]
    nl, et = rc["counts_by_label"], rc["counts_by_type"]
    fig, ax = plt.subplots(figsize=(8, 5.8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7)
    ax.axis("off")
    ax.grid(False)
    W, H = 1.8, 0.8
    pos = {
        "Author": (1.2, 5.0), "Paper": (5.0, 5.0), "VenueEdition": (8.8, 5.0),
        "Institution": (1.2, 2.2), "Country": (1.2, 0.6),
        "Task": (3.7, 2.4), "Method": (5.9, 2.4), "Dataset": (8.8, 2.4),
    }
    for k, (x, y) in pos.items():
        box(ax, x, y, W, H, f"{k}\n{vn(nl[k])} nút", GREEN if k in {"Task", "Method", "Dataset"} else BLUE)
    col = {"metadata": BLUE, "derived": ORANGE, "nlp": GREEN}

    def line(p, q, kind, rad=0.0, style="-|>"):
        arrow(ax, p, q, rad=rad, color=col[kind], lw=1.7, style=style)

    def lab(x, y, t, ha="center", va="center"):
        ax.text(x, y, f"{t}  {vn(et[t])}", ha=ha, va=va, fontsize=7.6, color=INK)

    line((2.1, 5.0), (4.1, 5.0), "metadata")
    lab(3.1, 5.28, "AUTHORED")
    line((5.9, 5.0), (7.9, 5.0), "metadata")
    lab(6.9, 5.28, "PUBLISHED_IN")
    line((1.2, 4.6), (1.2, 2.6), "metadata")
    lab(1.35, 3.1, "AFFILIATED_WITH", ha="left")
    line((1.2, 1.8), (1.2, 1.0), "metadata")
    lab(1.35, 1.2, "BASED_IN", ha="left")
    line((4.4, 4.6), (3.9, 2.8), "nlp")
    lab(3.95, 3.9, "STUDIES_TASK", ha="right")
    line((5.0, 4.6), (5.8, 2.8), "nlp")
    lab(5.7, 3.2, "USES_METHOD", ha="left")
    line((5.6, 4.6), (8.5, 2.8), "nlp")
    lab(7.05, 3.98, "EVALUATED_ON", ha="left")
    line((4.6, 5.4), (5.4, 5.4), "metadata", rad=-1.7)
    lab(5.0, 6.3, "CITES")
    line((0.8, 5.4), (1.6, 5.4), "derived", rad=-1.7, style="<|-|>")
    lab(1.2, 6.3, "COAUTHORED_WITH")
    line((2.1, 2.45), (2.1, 1.95), "derived", rad=-1.9, style="<|-|>")
    lab(2.3, 1.72, "COLLABORATED_WITH", ha="left")
    ax.set_ylim(0, 6.9)
    ax.legend(handles=[Patch(color=BLUE, label="Nguồn gốc metadata (nút và cạnh)"),
                       Patch(color=ORANGE, label="Nguồn gốc suy diễn (cạnh vô hướng, hai đầu mũi tên)"),
                       Patch(color=GREEN, label="Nguồn gốc NLP (nút và cạnh)")],
              title="Màu = nguồn gốc dữ liệu", title_fontsize=8, loc="lower right", frameon=False, fontsize=8, bbox_to_anchor=(1.0, 0.0))
    ax.text(5.0, 6.85, f"{vn(rc['node_count'])} nút, {vn(rc['edge_count'])} cạnh (số cạnh ghi sau tên quan hệ)",
            ha="center", va="top", fontsize=9, color=INK, fontweight="bold")
    save(fig, "fig_schema")


def fig_distance(s):
    h = {int(k): v for k, v in s["distances"]["histogram_lcc"].items()}
    ks = sorted(h)
    tot = sum(h.values())
    L = s["distances"]["l_lcc"]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.bar(ks, [h[k] / 1000 for k in ks], color=BLUE, width=0.78)
    ax.axvline(L, color=VERM, lw=1.8, ls="--")
    ax.text(L + 3.2, max(h.values()) / 1000 * 0.8, f"L = {vn(L, 2)} bước", color=VERM, fontsize=10, va="center", ha="left", fontweight="bold")
    ax.annotate("", xy=(L + 0.1, max(h.values()) / 1000 * 0.8), xytext=(L + 3.1, max(h.values()) / 1000 * 0.8), arrowprops=dict(arrowstyle="-|>", color=VERM, lw=1.2))
    ax.set_xlabel("Khoảng cách ngắn nhất giữa hai tác giả (số bước)")
    ax.set_ylabel("Số cặp tác giả (nghìn)")
    ax.set_xticks(ks)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: vn(v)))
    ax.set_title(f"Phân bố khoảng cách trong thành phần liên thông lớn nhất ({vn(tot)} cặp, đường kính {s['distances']['lcc_diameter']})", fontsize=9)
    save(fig, "fig_distance")


def fig_small_world(s):
    sw = s["small_world"]
    runs = sw["runs"]
    l = [r["l"] for r in runs]
    c = [r["c"] for r in runs]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 3.5))
    for ax, vals, real, ttl, fmt in ((a1, l, s["distances"]["l_lcc"], "Độ dài đường đi trung bình L", 2),
                                     (a2, c, sw["clustering_lcc"], "Hệ số phân cụm C", 3)):
        ax.scatter([0.0] * len(vals), vals, s=18, color=GREY, alpha=0.55, zorder=3, label="20 mạng tham chiếu (20 điểm gần trùng nhau)")
        m = sum(vals) / len(vals)
        ax.hlines(m, -0.18, 0.18, color=INK, lw=2, zorder=4)
        ax.scatter([1.0], [real], s=70, color=VERM, zorder=5, label="LCC thực")
        ax.text(1.0, real, f"  {vn(real, fmt)}", va="center", ha="left", color=VERM, fontsize=9, fontweight="bold")
        ax.text(0.0, m, f"  tb {vn(m, fmt + 1)}", va="bottom", ha="left", color=INK, fontsize=8)
        ax.set_ylim(0, max(max(vals), real) * 1.15)
        ax.set_xlim(-0.5, 1.9)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Tham chiếu", "LCC thực"])
        vfmt(ax, "y")
        ax.set_title(ttl, fontsize=9)
        ax.grid(axis="x", visible=False)
    a1.legend(loc="center left", frameon=False, fontsize=8, bbox_to_anchor=(0.0, 0.55))
    fig.suptitle(f"LCC so với 20 mạng ngẫu nhiên giữ nguyên bậc (σ = {vn(sw['sigma'], 1)}, L/L_rand = {vn(sw['path_ratio'], 2)})", fontsize=9)
    fig.tight_layout()
    save(fig, "fig_small_world")


def fig_pagerank():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 4.2))
    for ax, f, col, ttl in ((a1, "pagerank_author.csv", BLUE, "10 tác giả có PageRank cao nhất"),
                            (a2, "pagerank_institution.csv", GREEN, "10 tổ chức có PageRank cao nhất")):
        rows = sorted(csv_rows(SNA / f), key=lambda r: int(r["rank"]))[:10]
        names = [r["name"] for r in rows][::-1]
        v = [float(r["pagerank"]) * 1000 for r in rows][::-1]
        ax.barh(range(10), v, color=col, height=0.7)
        ax.set_yticks(range(10))
        ax.set_yticklabels([n if len(n) < 48 else n[:46] + "…" for n in names], fontsize=8)
        for i, x in enumerate(v):
            ax.text(x, i, " " + vn(x, 2), va="center", fontsize=7.5, color=INK)
        ax.set_xlim(0, max(v) * 1.18)
        ax.set_title(ttl, fontsize=9)
        vfmt(ax, "x")
        ax.set_xlabel("PageRank (nhân 1.000)")
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
    save(fig, "fig_pagerank")


def fig_communities(s):
    sz = s["louvain"]["sizes"]
    fig, ax = plt.subplots(figsize=(6.8, 3.6))
    ax.bar(range(1, len(sz) + 1), sz, color=BLUE, width=0.78)
    ax.set_xlabel("Cộng đồng (xếp từ lớn đến nhỏ)")
    ax.set_ylabel("Số tác giả")
    ax.set_xticks([1, 5, 10, 15, 20, 25, 30, 37])
    ax.set_title(f"{s['louvain']['communities']} cộng đồng Louvain trong LCC (modularity {vn(s['louvain']['modularity'], 3)}, tổng {vn(sum(sz))} tác giả)", fontsize=9)
    ax.text(1, sz[0] + 2, f"{sz[0]}", ha="center", fontsize=8)
    ax.text(len(sz), sz[-1] + 2, f"{sz[-1]}", ha="center", fontsize=8)
    save(fig, "fig_communities")


def fig_coverage(s):
    cv = s["coverage"]
    per = s["periods"]["configured"]
    series = (("Số bài", "papers", GREY), ("Có tác giả khớp", "with_resolved_author", BLUE), ("Có tổ chức", "with_affiliation", ORANGE))
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    w = 0.26
    for j, (lab, key, col) in enumerate(series):
        xs = [i + (j - 1) * w for i in range(len(per))]
        vals = [cv[p][key] for p in per]
        ax.bar(xs, vals, width=w - 0.02, color=col, label=lab)
        for x, v in zip(xs, vals):
            ax.text(x, v + 4, str(v), ha="center", fontsize=7)
    ax.set_xticks(range(len(per)))
    ax.set_xticklabels(per)
    ax.set_ylabel("Số bài")
    ax.set_ylim(0, 420)
    ax.legend(ncol=3, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.02))
    save(fig, "fig_coverage")


def fig_runtime():
    from matplotlib.patches import Patch
    r = jload(SNA / "runtime_h8.json")
    sna_names = {
        "small_world": "Mạng tham chiếu (small world)",
        "load_snapshot": "Đọc snapshot",
        "distances": "Khoảng cách mọi cặp trong LCC",
        "core_authors": "Tác giả lõi của từng cộng đồng",
        "ordered_graph": "Dựng đồ thị có thứ tự",
        "communities": "Cộng đồng Louvain",
        "ranked_table": "Bảng xếp hạng PageRank",
    }
    emb_names = {
        "fastrp": "FastRP, 8 seed",
        "project_2d": "Chiếu UMAP 2D",
        "read_graph": "Đọc đồ thị (embedding)",
        "nearest": "Chủ đề gần nhau",
    }
    items = []
    for k, v in r["sna"]["steps"].items():
        if v["seconds"] >= 0.05:
            items.append(("SNA: " + sna_names[k], v["seconds"], BLUE))
    for k, v in r["embed"]["steps"].items():
        if v["seconds"] >= 0.05:
            items.append(("Embedding: " + emb_names[k], v["seconds"], GREEN))
    for q in ("Q1", "Q3"):
        items.append((f"{q} (ca chậm nhất)", max(v["median_s"] for v in r["q1_q3"][q]["cases"].values()), VERM))
    items.append(("Q1b (ca chậm nhất)", max(v["median_s"] for v in r["q1b"].values()), ORANGE))
    items.sort(key=lambda t: t[1])
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    ax.barh(range(len(items)), [i[1] for i in items], color=[i[2] for i in items], height=0.7)
    ax.set_xscale("log")
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([i[0] for i in items], fontsize=8)
    for y, i in enumerate(items):
        ax.text(i[1] * 1.12, y, vn(i[1], 3) + " s", va="center", fontsize=7.5, color=INK)
    ax.set_xlim(right=max(i[1] for i in items) * 6)
    ax.set_xlabel("Thời gian (giây, trục log). SNA và embedding: các bước từ 0,05 s trở lên.\nQ1, Q3, Q1b: trung vị 5 lần đo, lấy ca có trung vị lớn nhất của loại đó.", fontsize=8)
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=BLUE, label="Các bước SNA"), Patch(color=GREEN, label="Embedding (FastRP, UMAP)"),
                       Patch(color=VERM, label="Truy vấn Q1, Q3"), Patch(color=ORANGE, label="Truy vấn Q1b")],
              frameon=False, fontsize=7.5, loc="lower right")
    save(fig, "fig_runtime")


def fig_umap():
    from matplotlib.lines import Line2D
    from matplotlib.transforms import Bbox
    with open(ROOT / "data/processed/mxh_cv_trend/graph/nodes.csv", encoding="utf-8-sig", newline="") as f:
        names = {r["id"]: r["name"] for r in csv.DictReader(f)}
    rows = csv_rows(ROOT / "outputs/trend/embed/topic_umap.csv")
    kinds = {"task": ("Nhiệm vụ", BLUE, "o"), "method": ("Phương pháp", VERM, "s"), "dataset": ("Bộ dữ liệu", GREEN, "^")}
    fig, ax = plt.subplots(figsize=(7.6, 6.6))
    ax.grid(False)
    xs = [float(r["x"]) for r in rows]
    ys = [float(r["y"]) for r in rows]
    ax.set_xlim(min(xs) - 0.5, max(xs) + 0.7)
    ax.set_ylim(min(ys) - 0.4, max(ys) + 0.4)
    for k, (lab, col, mk) in kinds.items():
        rs = [r for r in rows if r["topic_id"].startswith(k + ":")]
        ax.scatter([float(r["x"]) for r in rs], [float(r["y"]) for r in rs], s=[14 + 9 * int(r["n_papers"]) for r in rs],
                   c=col, marker=mk, alpha=0.7, edgecolors="white", linewidths=0.6)
    vfmt(ax, "x")
    vfmt(ax, "y")
    ax.set_xlabel("UMAP 1")
    ax.set_ylabel("UMAP 2")
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    k = fig.dpi / 72
    pts = []
    for r in rows:
        px, py = ax.transData.transform((float(r["x"]), float(r["y"])))
        rad = (14 + 9 * int(r["n_papers"])) ** 0.5 / 2 * k * 1.15
        pts.append((r["topic_id"], px, py, rad))
    axbb = ax.get_window_extent(rend)
    placed = []
    top = sorted(rows, key=lambda r: -int(r["n_papers"]))[:15]
    for r in top:
        tid = r["topic_id"]
        _, px, py, rad = next(p for p in pts if p[0] == tid)
        text = names.get(tid, tid.split(":", 1)[1])
        done = False
        for extra in (3, 7, 12, 18, 26, 36, 48, 62):
            d = (rad + extra) / k
            for dx, dy, ha, va in ((1, 0, "left", "center"), (-1, 0, "right", "center"), (0, 1, "center", "bottom"),
                                   (0, -1, "center", "top"), (0.7, 0.7, "left", "bottom"), (-0.7, 0.7, "right", "bottom"),
                                   (0.7, -0.7, "left", "top"), (-0.7, -0.7, "right", "top"),
                                   (1, 0.45, "left", "bottom"), (-1, 0.45, "right", "bottom"), (1, -0.45, "left", "top"), (-1, -0.45, "right", "top")):
                t = ax.annotate(text, (float(r["x"]), float(r["y"])), xytext=(dx * d, dy * d), textcoords="offset points",
                                fontsize=7.5, ha=ha, va=va, color=INK, zorder=6,
                                arrowprops=dict(arrowstyle="-", color="#777777", lw=0.5, shrinkA=0, shrinkB=0))
                t.update_positions(rend)
                bb = matplotlib.text.Text.get_window_extent(t, rend).expanded(1.04, 1.15)
                inside = axbb.x0 < bb.x0 and bb.x1 < axbb.x1 and axbb.y0 < bb.y0 and bb.y1 < axbb.y1
                hit = any(bb.overlaps(o) for o in placed) or any(
                    pid != tid and Bbox.from_extents(qx - qr, qy - qr, qx + qr, qy + qr).overlaps(bb) for pid, qx, qy, qr in pts)
                if inside and not hit:
                    placed.append(bb)
                    done = True
                    break
                t.remove()
            if done:
                break
        if not done:
            t = ax.annotate(text, (float(r["x"]), float(r["y"])), xytext=(0, rad / k + 3), textcoords="offset points",
                            fontsize=7.5, ha="center", va="bottom", color=INK, zorder=6,
                            arrowprops=dict(arrowstyle="-", color="#777777", lw=0.5, shrinkA=0, shrinkB=0))
            t.update_positions(rend)
            placed.append(matplotlib.text.Text.get_window_extent(t, rend))
    handles = [Line2D([], [], marker=mk, ls="", color=col, alpha=0.8, markersize=7,
                      label=f"{lab} ({sum(1 for r in rows if r['topic_id'].startswith(kd + ':'))})")
               for kd, (lab, col, mk) in kinds.items()]
    ax.legend(handles=handles, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3,
              title="Loại chủ đề (cỡ chấm theo số bài)", title_fontsize=8)
    ax.set_title(f"{len(rows)} chủ đề trên mặt phẳng UMAP của FastRP; nhãn cho 15 chủ đề nhiều bài nhất", fontsize=9)
    save(fig, "fig_umap")


def fig_architecture():
    fig, ax = plt.subplots(figsize=(10, 6.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8)
    ax.axis("off")
    ax.grid(False)
    W, H = 1.75, 1.1
    y1, y2, y3, y4 = 7.0, 4.7, 2.7, 0.8
    top = [
        (1.0, "Nguồn dữ liệu\nCVF, OpenAlex,\narXiv", GREY, W),
        (3.1, "Làm sạch\nvà chuẩn hóa", BLUE, W),
        (5.2, "NER và RE\ntừ điển + luật\n+ Qwen3 4B", GREEN, W),
        (7.8, "Snapshot H8\ncontract v2\n(CSV, khóa hash)", BLUE, 2.3),
    ]
    for x, t, c, w in top:
        box(ax, x, y1, w, H, t, c, fs=8.5)
    for i in range(3):
        a, b = top[i], top[i + 1]
        arrow(ax, (a[0] + a[3] / 2 + 0.04, y1), (b[0] - b[3] / 2 - 0.04, y1), lw=1.8)
    bus = 5.85
    ax.plot([1.0, 7.8], [bus, bus], color=GREY, lw=1.8, zorder=2, solid_capstyle="butt")
    ax.plot([7.8, 7.8], [y1 - H / 2 - 0.04, bus], color=GREY, lw=1.8, zorder=2, solid_capstyle="butt")
    row2 = [
        (1.0, "SNA\nNetworkX, SciPy", ORANGE),
        (3.1, "FastRP\nvà UMAP", ORANGE),
        (5.2, "Chỉ số\nxu hướng", ORANGE),
    ]
    for x, t, c in row2:
        box(ax, x, y2, W, H, t, c, tc="black", fs=8.5)
        arrow(ax, (x, bus), (x, y2 + H / 2 + 0.04), lw=1.8)
    box(ax, 7.8, y2, 2.3, H, "Neo4j H8\n(nạp từ snapshot)", BLUE, fs=8.5)
    arrow(ax, (7.8, bus), (7.8, y2 + H / 2 + 0.04), lw=1.8)
    box(ax, 3.1, y3, 5.6, 0.9, "Bảng kết quả CSV (outputs/trend)", GREY, fs=8.5)
    for x, *_ in row2:
        arrow(ax, (x, y2 - H / 2 - 0.04), (x, y3 + 0.45 + 0.04), lw=1.8)
    box(ax, 7.8, y3, 2.3, 0.9, "GraphRAG\n(truy vấn Cypher)", VERM, fs=8.5)
    arrow(ax, (7.8, y2 - H / 2 - 0.04), (7.8, y3 + 0.45 + 0.04), lw=1.8)
    arrow(ax, (5.9 + 0.04, y3), (6.65 - 0.04, y3), lw=1.8)
    box(ax, 5.0, y4, 9.2, 0.9, "Ứng dụng Streamlit (5 trang)", VERM, fs=10)
    arrow(ax, (3.1, y3 - 0.45 - 0.04), (3.1, y4 + 0.45 + 0.04), lw=1.8)
    arrow(ax, (7.8, y3 - 0.45 - 0.04), (7.8, y4 + 0.45 + 0.04), lw=1.8)
    ax.plot([8.95, 9.45, 9.45], [y2, y2, y4 + 0.7], color=GREY, lw=1.8, zorder=2, solid_capstyle="butt")
    arrow(ax, (9.45, y4 + 0.7), (9.45, y4 + 0.45 + 0.04), lw=1.8)
    ax.text(9.52, 2.7, "truy vấn\nCypher", fontsize=7.5, color=INK, va="center", ha="left")
    ax.text(0.15, 6.2, "SNA, FastRP và chỉ số xu hướng đọc file snapshot, không đọc Neo4j", fontsize=7.5, color=INK, va="center")
    save(fig, "fig_architecture")


def main():
    s = jload(SNA / "summary.json")
    fig_schema()
    fig_distance(s)
    fig_small_world(s)
    fig_pagerank()
    fig_communities(s)
    fig_coverage(s)
    fig_runtime()
    fig_umap()
    fig_architecture()


if __name__ == "__main__":
    main()
