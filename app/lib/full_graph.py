"""Complete snapshot with a fixed community layout and reusable browser view."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import escape
import io
import json
import math
from pathlib import Path
import re
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network
from .data import ROOT
from .release import active_release
from .subgraph import CLICK_JS
from .theme import THEME
LAYOUT_VERSION = 'community-cloud-1'
CLIENT = Path(__file__).with_name('graph_ui.js')


def author_groups(graph):
    """Read H9 membership bound to this H8, or fall back to coauthor components."""
    snapshot_id = getattr(graph, 'snapshot_id', None)
    if snapshot_id:
        folder = (ROOT / active_release(ROOT)['tables']['communities']).parent
        try:
            meta = json.loads((folder / 'manifest.json').read_text('utf8'))
            raw = (folder / 'communities.csv').read_bytes()
            entry = next(e for e in meta['files'] if Path(e['path']).name == 'communities.csv')
            if meta['snapshot_id'] == snapshot_id and sha256(raw).hexdigest() == entry['sha256']:
                rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
                return {r['author_id']: r['community_id'] for r in rows if r['author_id'] in graph.nodes}
        except (OSError, ValueError, KeyError, StopIteration):
            pass
    authors = {nid for nid, node in graph.nodes.items() if node['label'] == 'Author'}
    adjacent = defaultdict(set)
    for (source, kind), edges in graph.outgoing.items():
        if kind == 'COAUTHORED_WITH' and source in authors:
            for edge in edges:
                if edge['dst'] in authors:
                    adjacent[source].add(edge['dst']); adjacent[edge['dst']].add(source)
    groups, remaining = {}, set(authors)
    while remaining:
        first = min(remaining); stack = [first]; remaining.remove(first)
        while stack:
            nid = stack.pop(); groups[nid] = first
            for other in sorted(adjacent[nid] & remaining):
                remaining.remove(other); stack.append(other)
    return groups


def overview_positions(graph):
    groups = author_groups(graph)
    paper_groups = defaultdict(Counter)
    for (source, kind), edges in graph.outgoing.items():
        if kind == 'AUTHORED' and source in groups:
            for edge in edges:
                if edge['dst'] in graph.nodes:
                    paper_groups[edge['dst']][groups[source]] += 1
    buckets = defaultdict(list)
    for nid, node in sorted(graph.nodes.items()):
        if node['label'] == 'Author':
            key = 'community:' + str(groups[nid])
        elif node['label'] == 'Paper' and paper_groups[nid]:
            key = 'community:' + str(min(paper_groups[nid], key=lambda k: (-paper_groups[nid][k], str(k))))
        else:
            key = 'kind:' + node['label']
        buckets[key].append(nid)
    packed = sorted(buckets.items(), key=lambda item: (-len(item[1]), item[0]))
    radii = {key: max(22, 13 * math.sqrt(len(ids))) for key, ids in packed}
    target_width = math.sqrt(sum((2 * r + 28) ** 2 for r in radii.values()) * 1.6)
    x = y = row_height = 0; positions = {}
    angle = math.pi * (3 - math.sqrt(5))
    for key, ids in packed:
        radius = radii[key]; diameter = radius * 2 + 28
        if x and x + diameter > target_width:
            x = 0; y += row_height; row_height = 0
        for i, nid in enumerate(ids):
            r = 13 * math.sqrt(i + .5)
            positions[nid] = (x + radius + r * math.cos(i * angle), y + radius + r * math.sin(i * angle))
        x += diameter; row_height = max(row_height, diameter)
    return positions


def build_full_network(graph, height=720):
    net = Network(height=f'{height - 20}px', width='100%', directed=True, cdn_resources='in_line', bgcolor='#FFFFFF')
    positions = overview_positions(graph)
    for nid, node in sorted(graph.nodes.items()):
        kind = node['label']; name = node.get('name') or nid
        url = node.get('cvf_url') or node.get('url')
        link = {'href': url} if kind == 'Paper' and url else {}
        x, y = positions[nid]
        net.nodes.append(dict(id=nid, label=str(name)[:45], searchName=str(name), title=escape(f'{kind}: {name}\n{nid}'),
                              x=x, y=y, color=THEME['label_colors'].get(kind, THEME['default_node_color']), **link))
    # H8 was already validated; batch renderer records avoid PyVis's repeated list scans.
    net.node_ids = [node['id'] for node in net.nodes]
    net.node_map = {node['id']: node for node in net.nodes}
    for (source, kind), edges in sorted(graph.outgoing.items()):
        for edge in edges:
            collaboration = kind in ('COAUTHORED_WITH', 'COLLABORATED_WITH')
            title = f"{kind} · {edge.get('weight', 1)} bài chung" if collaboration else kind
            identity = {'id': edge['edge_id']} if edge.get('edge_id') else {}
            net.edges.append(dict(**{'from': source, 'to': edge['dst']}, title=title, hidden=True,
                                  arrows='' if collaboration else 'to', **identity))
    net.set_options(json.dumps({
        'layout': {'improvedLayout': False}, 'physics': {'enabled': False},
        'nodes': {'shape': 'dot', 'size': 7, 'font': {'size': 14},
                  'scaling': {'label': {'enabled': True, 'drawThreshold': 8}}},
        'edges': {'width': .6, 'smooth': False, 'color': {'color': THEME['edge_color'], 'opacity': .12}, 'arrows': {'to': {'scaleFactor': .35}}},
        'interaction': {'hover': True, 'navigationButtons': True, 'hideEdgesOnDrag': True, 'hideEdgesOnZoom': True}}))
    return net


@st.cache_data(show_spinner=False, max_entries=2)
def full_graph_html(signature, _graph, height=720, client_version=0):
    html = build_full_network(_graph, height).generate_html()
    html = re.sub(r"""<link\b[^>]*\bhref\s*=\s*["'](?:https?:)?//[^>]*>""", '', html, flags=re.I)
    html = re.sub(r"""<script\b[^>]*\bsrc\s*=\s*["'](?:https?:)?//[^>]*>.*?</script\s*>""", '', html, flags=re.I | re.S)
    key = json.dumps('cvtrend:overview:' + LAYOUT_VERSION + ':' + str(signature)).replace('<', '\\u003c')
    client = '<script>' + CLIENT.read_text('utf8') + '</script>'
    setup = '<script>CVGraphUI.installFullGraphView(network,nodes,edges,document.getElementById("mynetwork"),' + key + ');</script>'
    return html.replace('</body>', CLICK_JS + client + setup + '</body>')


def render_full_graph(graph, signature, height=720):
    components.html(full_graph_html(signature, graph, height, (CLIENT.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)), height=height, scrolling=False)
