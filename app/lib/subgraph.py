import json
import math
import textwrap
from html import escape
from pathlib import Path

import networkx as nx
import streamlit.components.v1 as components
from pyvis.network import Network

from .theme import THEME

CLICK_JS = (
    "<script>network.on('click',function(p){if(p.nodes.length){"
    "var n=nodes.get(p.nodes[0]);if(n&&n.href){window.open(n.href,'_blank');}}});</script>"
)


def _props(obj):
    return dict(obj.items())


def _collect(value, nodes, edges):
    if isinstance(value, (list, tuple)):
        for v in value:
            _collect(v, nodes, edges)
    elif hasattr(value, "relationships") and hasattr(value, "nodes"):
        _collect(list(value.nodes), nodes, edges)
        _collect(list(value.relationships), nodes, edges)
    elif hasattr(value, "start_node") and hasattr(value, "end_node"):
        _collect([value.start_node, value.end_node], nodes, edges)
        edges.append((value.start_node.element_id, value.end_node.element_id, value.type, value.get("weight", 1)))
    elif hasattr(value, "labels") and hasattr(value, "element_id"):
        p = _props(value)
        label = next(iter(sorted(value.labels)), "")
        nodes.setdefault(value.element_id, dict(p, label=label, name=p.get("name", p.get("id", value.element_id))))
    elif isinstance(value, dict):
        if "source" in value and "target" in value:
            edges.append((value["source"], value["target"], value.get("type", ""), value.get("weight", 1)))
        elif "id" in value:
            nodes.setdefault(value["id"], dict(value, label=value.get("label", (value.get("labels") or [""])[0])))
        else:
            _collect(list(value.values()), nodes, edges)


def display_height(records, height=600):
    nodes, edges = {}, []
    _collect(records, nodes, edges)
    return max(height, min(1600, 620 + 10 * (len(nodes) - 20))) if len(nodes) > 20 else height


def display_labels(nodes):
    labels = {}
    for nid, node in nodes.items():
        name = str(node.get("name", nid))
        lines = textwrap.wrap(name, width=24, break_long_words=True, break_on_hyphens=False)
        if len(lines) > 3:
            lines = lines[:3]
            lines[-1] = lines[-1][:23].rstrip() + "…"
        labels[nid] = "\n".join(lines)
    return labels


def spaced_positions(nodes, edges, labels):
    """Keep spring neighbourhoods, reserving a separate cell for every label."""
    if not nodes:
        return {}
    graph = nx.Graph()
    graph.add_nodes_from(sorted(nodes, key=str))
    graph.add_edges_from((s, t) for s, t, _, _ in edges if s in nodes and t in nodes)
    ideal = nx.spring_layout(graph, seed=42, iterations=80)
    columns = max(1, math.ceil(math.sqrt(len(nodes) * .42)))
    rows = math.ceil(len(nodes) / columns)
    step_x = max(160, max(len(line) for label in labels.values() for line in (label.splitlines() or [""])) * 8 + 34)
    step_y = max(104, max(len(label.splitlines()) for label in labels.values()) * 18 + 52)
    cells = [(x, y) for y in range(rows) for x in range(columns)]
    xs, ys = [float(p[0]) for p in ideal.values()], [float(p[1]) for p in ideal.values()]
    min_x, min_y = min(xs), min(ys)
    span_x, span_y = max(max(xs) - min_x, .001), max(max(ys) - min_y, .001)
    result = {}
    for nid in sorted(nodes, key=lambda n: (-graph.degree(n), str(n))):
        target = ((float(ideal[nid][0]) - min_x) / span_x * (columns - 1),
                  (float(ideal[nid][1]) - min_y) / span_y * (rows - 1))
        cell = min(cells, key=lambda c: ((c[0] - target[0]) ** 2 + (c[1] - target[1]) ** 2, c))
        cells.remove(cell)
        result[nid] = ((cell[0] - (columns - 1) / 2) * step_x, (cell[1] - (rows - 1) / 2) * step_y)
    return result


def build_network(records, height=600):
    records = list(records)
    nodes, edges = {}, []
    _collect(records, nodes, edges)
    height = display_height(records, height)
    labels = display_labels(nodes)
    positions = spaced_positions(nodes, edges, labels)
    net = Network(height=f"{height - 20}px", width="100%", directed=True, cdn_resources="in_line", bgcolor="#FFFFFF")
    for nid, node in nodes.items():
        kind = node["label"]
        url = node.get("cvf_url") or node.get("url")
        title = "\n".join([f"{kind}: {node.get('name', nid)}"] + [f"{k}: {v}" for k, v in node.items() if k in ("id", "year", "doi", "cvf_url", "url") and v])
        kw = {"href": url} if kind == "Paper" and url else {}
        x, y = positions[nid]
        net.add_node(nid, label=labels[nid], title=escape(title), x=x, y=y, physics=False,
                     shape="dot", size=12, borderWidth=1,
                     color=THEME["label_colors"].get(kind, THEME["default_node_color"]), **kw)
    for s, t, kind, weight in dict.fromkeys(edges):
        if s in nodes and t in nodes:
            collaboration = kind in ("COAUTHORED_WITH", "COLLABORATED_WITH")
            net.add_edge(s, t, title=f"{weight} bài chung" if collaboration else kind,
                         weight=weight, weightLabel=collaboration, color=dict(color=THEME["edge_color"], opacity=.25),
                         arrows="" if collaboration else "to", width=min(2.5, 1 + float(weight) ** .5 / 3) if collaboration else 1)
    net.set_options(json.dumps({
        "layout": {"randomSeed": 42, "improvedLayout": False},
        "physics": {"enabled": False},
        "interaction": {"hover": True, "navigationButtons": True, "keyboard": True, "hideEdgesOnDrag": True},
        "nodes": {"font": {"size": 15, "face": "Arial", "strokeWidth": 4, "strokeColor": "#FFFFFF"}},
        "edges": {"smooth": False, "selectionWidth": 2}}))
    return net


VIEW_JS = """<script>
(function () {
  var container = document.getElementById('mynetwork');
  var initialHeight = container.style.height;
  CVGraphUI.installWeightLabels(network,nodes,edges,container);
  function fitVisibleGraph() {
    if (container.clientWidth > 0) {
      network.redraw(); network.fit({animation: false});
      if (network.getScale() < 0.8) network.moveTo({scale: 0.8, animation: false});
    }
  }
  var tools = document.createElement('div');
  tools.style.cssText = 'position:absolute;top:8px;right:8px;z-index:5;display:flex;gap:6px';
  function button(text, action) {
    var b = document.createElement('button'); b.textContent = text;
    b.style.cssText = 'background:white;border:1px solid #ccd4df;border-radius:6px;padding:6px 10px;cursor:pointer;font:13px Arial';
    b.onclick = action; tools.appendChild(b);
  }
  button('Vừa khung', function () {network.fit({animation:false});});
  if (document.fullscreenEnabled) button('Toàn màn hình', function () {
    if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen();
  });
  container.appendChild(tools);
  document.addEventListener('fullscreenchange', function () {
    container.style.height = document.fullscreenElement ? (window.innerHeight - 16) + 'px' : initialHeight;
    requestAnimationFrame(fitVisibleGraph);
  });
  new ResizeObserver(function () {requestAnimationFrame(fitVisibleGraph);}).observe(container);
  requestAnimationFrame(fitVisibleGraph);
})();
</script>"""


def subgraph_html(records, height=600):
    client = "<script>" + Path(__file__).with_name("graph_ui.js").read_text("utf8") + "</script>"
    return build_network(records, height).generate_html().replace("</body>", CLICK_JS + client + VIEW_JS + "</body>")


def render_subgraph(records, height=600):
    records = list(records)
    height = display_height(records, height)
    components.html(subgraph_html(records, height), height=height, scrolling=False)
