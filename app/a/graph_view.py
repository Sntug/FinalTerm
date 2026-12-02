"""Keep the shared PyVis graph fitted when its initially hidden tab opens."""
import streamlit.components.v1 as components
from app.lib.subgraph import subgraph_html

FIT = """<script>
(function () {
  var container = document.getElementById('mynetwork');
  function fitVisibleGraph() {
    if (container && container.clientWidth > 0 && typeof network !== 'undefined') {
      network.redraw(); network.fit({animation:false});
    }
  }
  new ResizeObserver(function () { requestAnimationFrame(fitVisibleGraph); }).observe(container);
  network.once('stabilizationIterationsDone', fitVisibleGraph);
  window.addEventListener('resize', fitVisibleGraph);
})();
</script>"""


def render_subgraph(records, height=440):
    html = subgraph_html(records, height).replace("</body>", FIT + "</body>")
    components.html(html, height=height, scrolling=False)
