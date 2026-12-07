"""Read-only display projections from the verified H8 graph."""
from collections import defaultdict

import streamlit as st

from app.a import data


@st.cache_resource(show_spinner=False, max_entries=2)
def _verified_graph(signature):
    return data.load_graph()


def display_graph(snapshot):
    cfg = data.config()
    if (snapshot["snapshot_id"], snapshot["content_hash"], snapshot["project_id"]) != (
            cfg["snapshot_id"], cfg["content_sha256"], cfg["project_id"]):
        raise data.DataError("Bảng SNA và đồ thị không cùng bản dữ liệu.")
    return _verified_graph(data.signature(graph=True))


def edition_members(graph, edition):
    """Count distinct papers, preserving paper-specific affiliations."""
    papers = {pid for pid, node in graph.nodes.items()
              if node["label"] == "Paper"
              and node.get("conference", "") + str(node.get("conference_year", "")) == edition}
    counts = defaultdict(set)
    for (author, relation), edges in graph.outgoing.items():
        if relation != "AUTHORED":
            continue
        authored = {edge["dst"] for edge in edges} & papers
        if not authored:
            continue
        counts[author].update(authored)
        for edge in graph.outgoing.get((author, "AFFILIATED_WITH"), []):
            counts[edge["dst"]].update(authored & set(edge.get("paper_ids") or []))
    return {nid: len(ids) for nid, ids in counts.items() if ids}


def network_records(graph, ids, edition=None):
    """Keep all selected nodes, including nodes without an edge in this view."""
    ids = set(ids)
    records = [dict(graph.nodes[nid], id=nid) for nid in sorted(ids) if nid in graph.nodes]
    for nid in sorted(ids):
        for relation in ("COAUTHORED_WITH", "COLLABORATED_WITH"):
            for edge in graph.outgoing.get((nid, relation), []):
                if edge["dst"] not in ids:
                    continue
                papers = list(edge.get("paper_ids") or [])
                if edition:
                    papers = [pid for pid in papers if
                              graph.nodes.get(pid, {}).get("conference", "") +
                              str(graph.nodes.get(pid, {}).get("conference_year", "")) == edition]
                    if not papers:
                        continue
                records.append(dict(source=nid, target=edge["dst"], type=relation,
                                    weight=len(papers) if edition else edge.get("weight", 1)))
    return records
