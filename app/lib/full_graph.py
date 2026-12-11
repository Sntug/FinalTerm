"""Render every node and edge of the verified snapshot on the landing page."""
import json
import re

import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from .subgraph import CLICK_JS
from .theme import THEME


def build_full_network(graph, height=620):
    net = Network(height=f"{height - 20}px", width="100%", directed=True,
                  cdn_resources="in_line", bgcolor="#FFFFFF")
    for nid, node in sorted(graph.nodes.items()):
        kind = node["label"]
        name = node.get("name") or nid
        url = node.get("cvf_url") or node.get("url")
        link = {"href": url} if kind == "Paper" and url else {}
        net.add_node(nid, label=str(name)[:40], title=f"{kind}: {name}\n{nid}",
                     color=THEME["label_colors"].get(kind, THEME["default_node_color"]), **link)
    for (source, kind), edges in sorted(graph.outgoing.items()):
        for edge in edges:
            collaboration = kind in ("COAUTHORED_WITH", "COLLABORATED_WITH")
            title = f"{kind} · {edge.get('weight', 1)} bài chung" if collaboration else kind
            identity = {"id": edge["edge_id"]} if edge.get("edge_id") else {}
            net.add_edge(source, edge["dst"], title=title, arrows="" if collaboration else "to",
                         color={"color": THEME["edge_color"], "opacity": 0.12}, **identity)
    # Avoid the expensive initial layout and edge labels on a dense, complete graph.
    net.set_options(json.dumps({
        "layout": {"randomSeed": 42, "improvedLayout": False},
        "nodes": {"shape": "dot", "size": 8, "font": {"size": 12},
                  "scaling": {"label": {"enabled": True, "drawThreshold": 7}}},
        "edges": {"width": 0.5, "smooth": False,
                  "arrows": {"to": {"scaleFactor": 0.35}}},
        "interaction": {"hover": True, "navigationButtons": True,
                        "hideEdgesOnDrag": True, "hideEdgesOnZoom": True},
        "physics": {"solver": "barnesHut", "barnesHut": {"gravitationalConstant": -4000},
                    "stabilization": {"iterations": 150}, "adaptiveTimestep": True},
    }))
    return net


@st.cache_data(show_spinner=False, max_entries=2)
def full_graph_html(signature, _graph, height=620):
    html = build_full_network(_graph, height).generate_html()
    # PyVis inlines vis-network but its template still adds optional Bootstrap CDN tags.
    # This view uses no Bootstrap controls; keep it usable without remote assets.
    html = re.sub(r'''<link\b[^>]*\bhref\s*=\s*["'](?:https?:)?//[^>]*>''', "", html, flags=re.I)
    html = re.sub(r'''<script\b[^>]*\bsrc\s*=\s*["'](?:https?:)?//[^>]*>.*?</script\s*>''',
                  "", html, flags=re.I | re.S)
    fit = """<script>
    (function () {
      var container = document.getElementById('mynetwork');
      function fitVisibleGraph() {
        if (container.clientWidth > 0) {
          network.redraw();
          network.fit({animation: false});
        }
      }
      network.once('stabilizationIterationsDone', function () {
        network.setOptions({physics: {enabled: false}});
        fitVisibleGraph();
      });
      new ResizeObserver(function () {
        requestAnimationFrame(fitVisibleGraph);
      }).observe(container);
    })();
    </script>"""
    return html.replace("</body>", CLICK_JS + fit + "</body>")


def render_full_graph(graph, signature, height=620):
    components.html(full_graph_html(signature, graph, height), height=height, scrolling=False)
