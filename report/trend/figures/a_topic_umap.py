"""Render the frozen H12 coordinates; never fit UMAP or call a model.

Run from the repository root with the existing plotting environment:
    python -B report/trend/figures/a_topic_umap.py
"""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "outputs/trend/embed"
DEST = Path(__file__).resolve().parent
manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
coordinate_file = SOURCE / "topic_umap.csv"
expected = next(f for f in manifest["files"] if f["path"] == coordinate_file.name)
actual = hashlib.sha256(coordinate_file.read_bytes()).hexdigest()
if actual != expected["sha256"]:
    raise ValueError("H12 coordinate hash mismatch")
if manifest["content_sha256"] != "95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6":
    raise ValueError("Unexpected H8 content binding")
with coordinate_file.open(encoding="utf-8", newline="") as stream:
    rows = list(csv.DictReader(stream))
if len(rows) != expected["record_count"] or len({r["topic_id"] for r in rows}) != 121:
    raise ValueError("Expected 121 distinct frozen topics")
counts = Counter(r["topic_id"].split(":", 1)[0] for r in rows)
if counts != {"task": 49, "method": 49, "dataset": 23}:
    raise ValueError("Unexpected topic types")
for row in rows:
    if not np.isfinite([float(row["x"]), float(row["y"])]).all() or int(row["n_papers"]) < 1:
        raise ValueError("Invalid coordinate or paper count")

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(8.0, 5.4), layout="constrained")
styles = [("task", "Task", "#0072B2", "o"),
          ("method", "Method", "#D55E00", "^"),
          ("dataset", "Dataset", "#009E73", "s")]
size = lambda n: 20 + 9 * np.sqrt(n)
for prefix, label, color, marker in styles:
    group = [r for r in rows if r["topic_id"].startswith(prefix + ":")]
    ax.scatter([float(r["x"]) for r in group], [float(r["y"]) for r in group],
               s=[size(int(r["n_papers"])) for r in group],
               marker=marker, c=color, alpha=0.8, linewidths=0.6, edgecolors="white",
               label=f"{label} ({len(group)})", zorder=3)
legend = ax.legend(title="Loại chủ đề", loc="upper left", framealpha=0.95)
ax.add_artist(legend)
sizes = [1, 10, 50]
handles = [ax.scatter([], [], s=size(n), facecolors="#777777", alpha=0.8, edgecolors="white") for n in sizes]
ax.legend(handles, [str(n) for n in sizes], title="Số bài / chủ đề", loc="lower right", framealpha=0.95)
ax.set(xlabel="UMAP 1 (tọa độ chiếu)", ylabel="UMAP 2 (tọa độ chiếu)")
ax.set_title("121 chủ đề trên H8 — tọa độ H12 đã khóa", loc="left", fontsize=13, pad=14)
ax.grid(color="#D8DDE3", linewidth=0.6, alpha=0.7, zorder=0)
ax.spines[["top", "right"]].set_visible(False)
ax.margins(0.12)
for suffix in ("pdf", "png"):
    options = {"metadata": {"CreationDate": None, "ModDate": None}} if suffix == "pdf" else {}
    fig.savefig(DEST / f"a_topic_umap.{suffix}", dpi=200, **options)
plt.close(fig)
print(json.dumps({"coordinate_sha256": actual, "points": len(rows), "types": dict(counts),
                  "coordinate_refit": False, "model_calls": 0}, ensure_ascii=False))
