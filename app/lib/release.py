"""Active release profile resolution (default selected in config/active_release.json; override with MXH_RELEASE=v3|v4|v5)."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "config/active_release.json"

V3_FALLBACK = {
    "name": "v3",
    "a_pages": "config/a_pages_v1.json",
    "b_rag": "config/b_rag.json",
    "graph_dir": "data/processed/mxh_cv_trend/graph",
    "nlp_dir": "data/processed/mxh_cv_trend/nlp",
    "snapshot_check": "outputs/trend/snapshot_check.json",
    "sna_summary": "outputs/trend/sna/summary.json",
    "tables": {
        "communities": "outputs/trend/sna/communities.csv",
        "pagerank_author": "outputs/trend/sna/pagerank_author.csv",
        "pagerank_institution": "outputs/trend/sna/pagerank_institution.csv",
        "kcore": "outputs/trend/sna/kcore.csv",
        "group_ranking": "outputs/trend/sna/group_ranking.csv",
        "topic_share": "outputs/trend/metrics/topic_share.csv",
        "topic_change": "outputs/trend/metrics/topic_change.csv",
        "emerging": "outputs/trend/metrics/emerging.csv",
        "venue_gap_2025": "outputs/trend/metrics/venue_gap_2025.csv",
        "comparability": "outputs/trend/metrics/comparability.csv",
        "topic_leaders": "outputs/trend/metrics/topic_leaders.csv",
        "similar_topics": "outputs/trend/embed/similar_topics.csv",
        "topic_umap": "outputs/trend/embed/topic_umap.csv",
    },
}


def active_release(root=ROOT, release=None):
    """Return the active release dictionary for root, honoring MXH_RELEASE."""
    cfg_path = Path(root) / CONFIG
    if not cfg_path.is_file():
        return V3_FALLBACK
    payload = json.loads(cfg_path.read_text("utf-8"))
    key = release or os.environ.get("MXH_RELEASE") or payload["default"]
    if key not in payload["releases"]:
        raise KeyError(f"Unknown release '{key}'. Expected one of: {', '.join(sorted(payload['releases']))}")
    return payload["releases"][key]
