"""Shared spacious subgraph display for topic and network pages."""
from app.lib.subgraph import render_subgraph as shared_subgraph


def render_subgraph(records, height=600):
    shared_subgraph(records, height)
