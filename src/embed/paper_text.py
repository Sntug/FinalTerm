import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import numpy as np
import scipy
import sklearn
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config/b_topic_coverage_embed_v5.json"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _require_id_set(path: Path | None, label: str) -> tuple[set[str], str]:
    if path is None or not path.is_file():
        raise ValueError(f"Missing required {label} guard file: {path}")
    raw = path.read_bytes()
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "paper_id" not in reader.fieldnames:
            raise ValueError(f"Missing paper_id column in {label} guard file: {path}")
        ids = {r["paper_id"] for r in reader if r.get("paper_id")}
    if not ids:
        raise ValueError(f"Empty {label} guard file: {path}")
    return ids, _sha256_bytes(raw.replace(b"\r\n", b"\n"))


def _csv_bytes(rows: list[dict], fieldnames: list[str]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def load_config(path: Path = CONFIG) -> dict:
    """Load and validate C1 text-discovery config."""
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    guards = cfg.get("guards", {})
    if not guards.get("forbid_fastrp") or not guards.get("forbid_umap_trend_claims"):
        raise ValueError("Config must explicitly forbid FastRP content reuse and UMAP trend claims")
    return cfg


def _load_allowed_ids(allowed_ids_path: Path) -> tuple[list[str], str]:
    raw = allowed_ids_path.read_bytes()
    rows = _read_csv_rows(allowed_ids_path)
    ids = [r["paper_id"] for r in rows if r.get("paper_id")]
    if not ids:
        raise ValueError("Allowlist is empty")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate paper_id in allowlist")
    return sorted(ids), _sha256_bytes(raw.replace(b"\r\n", b"\n"))


def _check_leakage_guards(
    allowed_set: set[str],
    holdout_ids_path: Path | None,
    exclusions_path: Path | None,
    historical_gold_path: Path | None,
) -> dict[str, int | str]:
    holdout_ids, holdout_sha = _require_id_set(holdout_ids_path, "holdout")
    if allowed_set & holdout_ids:
        raise ValueError("Allowlist contains holdout paper IDs")

    exclusion_ids, exclusions_sha = _require_id_set(exclusions_path, "exclusion")
    if allowed_set & exclusion_ids:
        raise ValueError("Allowlist contains exposure exclusion paper IDs")

    gold_ids, gold_sha = _require_id_set(historical_gold_path, "historical gold")
    if allowed_set & gold_ids:
        raise ValueError("Allowlist contains historical gold paper IDs")

    return {
        "holdout_checked_count": len(holdout_ids),
        "holdout_ids_sha256": holdout_sha,
        "exclusions_checked_count": len(exclusion_ids),
        "exclusions_sha256": exclusions_sha,
        "historical_gold_checked_count": len(gold_ids),
        "historical_gold_sha256": gold_sha,
    }


def _load_texts_from_jsonl(texts_jsonl_path: Path, allowed_ids: list[str]) -> dict[str, dict[str, str]]:
    allowed_set = set(allowed_ids)
    by_paper: dict[str, dict[str, str]] = {}
    with texts_jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            pid = row["paper_id"]
            if pid not in allowed_set:
                continue
            field = row["field_name"]
            text = row["normalized_text"]
            if _sha256_bytes(text.encode("utf-8")) != row["normalized_text_sha256"]:
                raise ValueError(f"Text hash mismatch for {pid} ({field})")
            by_paper.setdefault(pid, {})[field] = text
    for pid in allowed_ids:
        fields = by_paper.get(pid, {})
        if "title" not in fields or "abstract" not in fields:
            raise ValueError(f"Missing title/abstract text for {pid}")
    return by_paper


def _manifest_file_path(root: Path, manifest: dict, suffix: str) -> Path:
    for entry in manifest.get("files", []):
        if entry["path"].endswith("/" + suffix) or entry["path"] == suffix:
            return root / entry["path"]
    raise ValueError(f"Missing {suffix} in H5 snapshot_manifest.json")


def _load_texts_from_h5(root: Path, graph_config_path: Path, allowed_ids: list[str]) -> dict[str, dict[str, str]]:
    allowed_set = set(allowed_ids)
    graph_cfg = json.loads(graph_config_path.read_text(encoding="utf-8"))
    by_paper: dict[str, dict[str, str]] = {}
    for edition in graph_cfg["editions"]:
        manifest = json.loads((root / edition["h5_dir"] / "snapshot_manifest.json").read_text(encoding="utf-8"))
        papers_path = _manifest_file_path(root, manifest, "papers.jsonl")
        texts_path = _manifest_file_path(root, manifest, "text_versions.jsonl")
        tv_map = {}
        with texts_path.open("r", encoding="utf-8") as tf:
            for line in tf:
                if line.strip():
                    rec = json.loads(line)
                    tv_map[rec["text_version_id"]] = rec
        with papers_path.open("r", encoding="utf-8") as pf:
            for line in pf:
                if not line.strip():
                    continue
                paper = json.loads(line)
                pid = paper["paper_id"]
                if pid not in allowed_set:
                    continue
                for field in ("title", "abstract"):
                    tv = tv_map[paper[f"{field}_text_version_id"]]
                    text = paper[field]
                    if tv["normalized_text"] != text or _sha256_bytes(text.encode("utf-8")) != tv["normalized_text_sha256"]:
                        raise ValueError(f"Text hash mismatch for {pid} ({field})")
                    by_paper.setdefault(pid, {})[field] = text
    for pid in allowed_ids:
        fields = by_paper.get(pid, {})
        if "title" not in fields or "abstract" not in fields:
            raise ValueError(f"Missing title/abstract text for {pid}")
    return by_paper


def _embed_documents(docs: list[str], model_cfg: dict, seed: int) -> tuple[np.ndarray, int, int]:
    vectorizer = TfidfVectorizer(
        ngram_range=tuple(model_cfg["ngram_range"]),
        min_df=model_cfg["min_df"] if len(docs) >= model_cfg["min_df"] else 1,
        max_features=model_cfg["max_features"],
        stop_words="english",
    )
    tfidf = vectorizer.fit_transform(docs)
    n_samples, n_features = tfidf.shape
    max_svd = min(n_samples - 1, n_features - 1)
    if max_svd >= 1:
        effective_svd = min(model_cfg["svd_components"], max_svd)
        reduced = TruncatedSVD(n_components=effective_svd, random_state=seed).fit_transform(tfidf)
        vectors = normalize(reduced, norm="l2")
    else:
        effective_svd = 0
        vectors = normalize(tfidf.toarray(), norm="l2")
    return vectors, n_features, effective_svd


def run_discovery(
    *,
    config_path: Path = CONFIG,
    allowed_ids_path: Path,
    output_dir: Path,
    holdout_ids_path: Path,
    exclusions_path: Path,
    historical_gold_path: Path | None = None,
    texts_jsonl_path: Path | None = None,
    root: Path = ROOT,
) -> dict:
    """Run deterministic local text embedding, clustering, and neighbor discovery on allowlisted papers."""
    cfg_path = Path(config_path)
    cfg = load_config(cfg_path)
    model_cfg = cfg["model"]
    seed = int(cfg["seed"])

    allowed_ids, allowed_sha = _load_allowed_ids(Path(allowed_ids_path))
    gold_path = Path(historical_gold_path) if historical_gold_path is not None else (root / cfg["historical_gold_path"])
    guard_counts = _check_leakage_guards(
        set(allowed_ids),
        Path(holdout_ids_path) if holdout_ids_path is not None else None,
        Path(exclusions_path) if exclusions_path is not None else None,
        gold_path,
    )

    if texts_jsonl_path is not None:
        texts_by_paper = _load_texts_from_jsonl(Path(texts_jsonl_path), allowed_ids)
        text_source = "texts_jsonl"
    else:
        texts_by_paper = _load_texts_from_h5(root, root / cfg["graph_config"], allowed_ids)
        text_source = "h5_manifests"

    docs = [f"{texts_by_paper[pid]['title']}\n{texts_by_paper[pid]['abstract']}" for pid in allowed_ids]
    vectors, tfidf_features, effective_svd = _embed_documents(docs, model_cfg, seed)

    n_clusters = min(int(model_cfg["n_clusters"]), len(allowed_ids))
    labels = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10).fit_predict(vectors)
    sizes = Counter(int(lbl) for lbl in labels)
    cluster_rows = [
        {"paper_id": pid, "cluster_id": int(lbl), "cluster_size": sizes[int(lbl)]}
        for pid, lbl in zip(allowed_ids, labels)
    ]

    cosine = np.clip(vectors @ vectors.T, -1.0, 1.0).round(6)
    min_cos = float(model_cfg["min_cosine"])
    top_k = int(model_cfg["top_k"])
    neighbor_rows = []
    for i, pid in enumerate(allowed_ids):
        ranked = sorted(
            (j for j in range(len(allowed_ids)) if j != i and cosine[i, j] >= min_cos),
            key=lambda j: (-cosine[i, j], allowed_ids[j]),
        )
        for rank, j in enumerate(ranked[:top_k], 1):
            neighbor_rows.append(
                {
                    "paper_id": pid,
                    "neighbor_paper_id": allowed_ids[j],
                    "rank": rank,
                    "cosine": f"{cosine[i, j]:.6f}",
                }
            )

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    clusters_bytes = _csv_bytes(cluster_rows, ["paper_id", "cluster_id", "cluster_size"])
    neighbors_bytes = _csv_bytes(neighbor_rows, ["paper_id", "neighbor_paper_id", "rank", "cosine"])
    (out / "clusters.csv").write_bytes(clusters_bytes)
    (out / "neighbors.csv").write_bytes(neighbors_bytes)

    import sys

    manifest = {
        "version": cfg["version"],
        "seed": seed,
        "text_source": text_source,
        "fastrp_used": False,
        "umap_used": False,
        "holdout_excluded_verified": True,
        "allowed_paper_count": len(allowed_ids),
        "allowed_ids_sha256": allowed_sha,
        "config_sha256": _sha256_bytes(cfg_path.read_bytes().replace(b"\r\n", b"\n")),
        "guards": guard_counts,
        "model": {
            "kind": model_cfg["kind"],
            "tfidf_features": tfidf_features,
            "svd_components_configured": model_cfg["svd_components"],
            "svd_components_effective": effective_svd,
            "n_clusters": n_clusters,
            "top_k": top_k,
            "min_cosine": min_cos,
            "weights_sha256": model_cfg["weights_sha256"],
            "fallback_reason": model_cfg["fallback_reason"],
        },
        "runtime": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "files": {
            "clusters.csv": {"sha256": _sha256_bytes(clusters_bytes), "record_count": len(cluster_rows)},
            "neighbors.csv": {"sha256": _sha256_bytes(neighbors_bytes), "record_count": len(neighbor_rows)},
        },
        "limitations": [
            "Discovery clusters and neighbors only guide reading order; they never create official graph edges.",
            "No UMAP coordinates are emitted or used for emerging-topic conclusions.",
        ],
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (out / "manifest.json").write_bytes(manifest_bytes)
    return manifest


def main():
    parser = argparse.ArgumentParser(description="Deterministic local paper text discovery (C1)")
    parser.add_argument("--config", default=str(CONFIG))
    parser.add_argument("--allowed-ids", required=True)
    parser.add_argument("--holdout-ids", required=True)
    parser.add_argument("--exclusions", required=True)
    parser.add_argument("--historical-gold", default=None)
    parser.add_argument("--texts-jsonl", default=None)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    manifest = run_discovery(
        config_path=Path(args.config),
        allowed_ids_path=Path(args.allowed_ids),
        output_dir=Path(args.output_dir),
        holdout_ids_path=Path(args.holdout_ids),
        exclusions_path=Path(args.exclusions),
        historical_gold_path=Path(args.historical_gold) if args.historical_gold else None,
        texts_jsonl_path=Path(args.texts_jsonl) if args.texts_jsonl else None,
    )
    print(json.dumps({"allowed_paper_count": manifest["allowed_paper_count"], "files": manifest["files"]}, indent=2))


if __name__ == "__main__":
    main()
