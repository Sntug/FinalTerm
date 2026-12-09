"""Sampling-rate sensitivity analysis (equal-rate subsampling + Horvitz-Thompson weighting)."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
from math import sqrt
from pathlib import Path
import random

from src.collect.common import REPO_ROOT, json_bytes

SELECTIONS = (
    ("ICCV 2023", "venue:ICCV:2023:main", "config/b_iccv2023_trend_350_selection.json"),
    ("CVPR 2024", "venue:CVPR:2024:main", "config/a_cvpr2024_350_selection.json"),
    ("CVPR 2025", "venue:CVPR:2025:main", "config/a_cvpr2025_350_selection.json"),
    ("ICCV 2025", "venue:ICCV:2025:main", "config/b_iccv2025_350_selection.json"),
    ("CVPR 2026", "venue:CVPR:2026:main", "config/a_cvpr2026_350_selection.json"),
)


def _mean_std(values: list[float]) -> tuple[float, float]:
    n = len(values)
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / n
    return round(mean, 2), round(sqrt(var), 2)


def _edition_metrics_for_subset(
    paper_ids: set[str],
    paper_authors: dict[str, set[str]],
    paper_insts: dict[str, set[str]],
    internal_cites: list[tuple[str, str]],
) -> dict:
    author_paper_counts = Counter()
    coauthor_pairs = set()
    collab_pairs = set()
    for pid in paper_ids:
        auths = sorted(paper_authors.get(pid, set()))
        for a in auths:
            author_paper_counts[a] += 1
        for i in range(len(auths)):
            for j in range(i + 1, len(auths)):
                coauthor_pairs.add((auths[i], auths[j]))
        insts = sorted(paper_insts.get(pid, set()))
        for i in range(len(insts)):
            for j in range(i + 1, len(insts)):
                collab_pairs.add((insts[i], insts[j]))

    cites_within = sum(1 for src, dst in internal_cites if src in paper_ids and dst in paper_ids)
    n_authors = len(author_paper_counts)
    multi = sum(1 for c in author_paper_counts.values() if c >= 2)
    repeat_author_pairs = sum(c * (c - 1) // 2 for c in author_paper_counts.values() if c >= 2)
    deg_sum = defaultdict(int)
    for a, b in coauthor_pairs:
        deg_sum[a] += 1
        deg_sum[b] += 1
    mean_deg = sum(deg_sum.values()) / n_authors if n_authors else 0.0
    return {
        "authors": n_authors,
        "multi_paper_authors": multi,
        "multi_paper_author_rate_pct": round(100 * multi / n_authors, 2) if n_authors else 0.0,
        "repeat_author_pairs": repeat_author_pairs,
        "coauthor_edges": len(coauthor_pairs),
        "collab_edges": len(collab_pairs),
        "internal_cites_within": cites_within,
        "mean_author_degree": round(mean_deg, 2),
    }


def analyze_graph(root: Path, graph_dir: Path, *, draws: int = 50, seed: int = 20261209) -> list[dict]:
    with (graph_dir / "edges.csv").open(encoding="utf-8-sig") as f:
        edges = list(csv.DictReader(f))

    venue_papers = defaultdict(set)
    paper_authors = defaultdict(set)
    paper_insts = defaultdict(set)
    cites_edges = []

    author_papers_map = defaultdict(set)
    for e in edges:
        t = e["type"]
        if t == "PUBLISHED_IN":
            venue_papers[e["dst"]].add(e["src"])
        elif t == "AUTHORED":
            paper_authors[e["dst"]].add(e["src"])
            author_papers_map[e["src"]].add(e["dst"])
        elif t == "CITES":
            cites_edges.append((e["src"], e["dst"]))

    # Map paper -> verified institutions strictly per paper (using AFFILIATED_WITH.paper_ids and COLLABORATED_WITH.paper_ids)
    for e in edges:
        if e["type"] == "AFFILIATED_WITH":
            author_id = e["src"]
            inst_id = e["dst"]
            for pid in json.loads(e.get("paper_ids") or "[]"):
                if author_id in paper_authors.get(pid, set()):
                    paper_insts[pid].add(inst_id)
        elif e["type"] == "COLLABORATED_WITH":
            for pid in json.loads(e.get("paper_ids") or "[]"):
                paper_insts[pid].add(e["src"])
                paper_insts[pid].add(e["dst"])

    populations = {}
    for label, venue_id, sel_rel in SELECTIONS:
        sel = json.loads((root / sel_rel).read_text(encoding="utf-8"))
        populations[venue_id] = (label, sel["candidate_count"])
    p_min = min(len(venue_papers[vid]) / cand for vid, (_, cand) in populations.items())

    rng = random.Random(seed)
    rows = []
    for label, venue_id, _ in SELECTIONS:
        pop_n = populations[venue_id][1]
        pids = sorted(venue_papers[venue_id])
        n_sample = len(pids)
        p_e = n_sample / pop_n
        obs = _edition_metrics_for_subset(set(pids), paper_authors, paper_insts, cites_edges)

        k_sub = min(n_sample, round(pop_n * p_min))
        sub_metrics = []
        if k_sub == n_sample:
            sub_metrics = [obs]
        else:
            for _ in range(draws):
                sub_pids = set(rng.sample(pids, k_sub))
                sub_metrics.append(_edition_metrics_for_subset(sub_pids, paper_authors, paper_insts, cites_edges))

        co_m, co_sd = _mean_std([m["coauthor_edges"] for m in sub_metrics])
        col_m, col_sd = _mean_std([m["collab_edges"] for m in sub_metrics])
        mp_m, mp_sd = _mean_std([m["multi_paper_author_rate_pct"] for m in sub_metrics])
        cit_m, cit_sd = _mean_std([m["internal_cites_within"] for m in sub_metrics])
        deg_m, deg_sd = _mean_std([m["mean_author_degree"] for m in sub_metrics])

        rows.append({
            "edition": label,
            "venue_id": venue_id,
            "population_N": pop_n,
            "sampled_n": n_sample,
            "sampling_rate_p": round(p_e, 4),
            "pairwise_p2": round(p_e ** 2, 5),
            "relative_p2_vs_min": round((p_e ** 2) / (p_min ** 2), 2),
            "papers_with_author": sum(1 for pid in pids if paper_authors.get(pid)),
            "obs_authors": obs["authors"],
            "obs_multi_paper_rate_pct": obs["multi_paper_author_rate_pct"],
            "obs_coauthor_edges": obs["coauthor_edges"],
            "obs_collab_edges": obs["collab_edges"],
            "obs_internal_cites_within": obs["internal_cites_within"],
            "obs_mean_author_degree": obs["mean_author_degree"],
            "subsample_k": k_sub,
            "subsample_p_min": round(p_min, 4),
            "sub_multi_paper_rate_mean": mp_m,
            "sub_multi_paper_rate_sd": mp_sd,
            "sub_coauthor_edges_mean": co_m,
            "sub_coauthor_edges_sd": co_sd,
            "sub_collab_edges_mean": col_m,
            "sub_collab_edges_sd": col_sd,
            "sub_internal_cites_mean": cit_m,
            "sub_internal_cites_sd": cit_sd,
            "sub_mean_author_degree": deg_m,
            "ht_authors_est": round(obs["authors"] / p_e, 1),
            "ht_repeat_author_pairs_est": round(obs["repeat_author_pairs"] / (p_e ** 2), 1),
            "ht_internal_cites_within_est": round(obs["internal_cites_within"] / (p_e ** 2), 1),
        })
    return rows


def run(root: Path = REPO_ROOT):
    root = Path(root).resolve()
    v5_rows = analyze_graph(root, root / "data/processed/mxh_cv_trend_v5/graph")
    v4_rows = analyze_graph(root, root / "data/processed/mxh_cv_trend_v4/graph")

    out_dir = root / "outputs/trend/v5/sna"
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"p_min": v5_rows[0]["subsample_p_min"], "draws": 50, "seed": 20261209, "v5": v5_rows, "v4": v4_rows}
    (out_dir / "sampling_sensitivity.json").write_bytes(json_bytes(payload))

    stream = io.StringIO(newline="")
    fields = list(v5_rows[0].keys())
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in v5_rows:
        writer.writerow(row)
    (out_dir / "sampling_sensitivity.csv").write_bytes(stream.getvalue().encode("utf-8-sig"))
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    res = run(REPO_ROOT)
    print(json.dumps(res["v5"], indent=2))


if __name__ == "__main__":
    main()
