"""Time the map page of draw_map() on synthetic networks of growing size.

Run from the repository root:
    python benchmarks/map/run_benchmark.py outputs/benchmarks/map

The script needs Playwright and its Chromium (pip install playwright; playwright install chromium).
It asks Chromium for the real GPU (Vulkan). The first line prints the WebGL renderer: "SwiftShader"
means software drawing, and then the sigma numbers are 5 to 15 times too slow.

For each size it prints: the time until the page can be used, the median time of one frame during a
1-second zoom, and the time of one search filter. 17 ms per frame is 60 frames per second.
The Cytoscape page runs at 1,000 nodes only: larger maps take minutes to open there.
"""

import os
import random
import sys
import time

from playwright.sync_api import sync_playwright

from theoryminer import causal_map, draw_map

OUT = sys.argv[1]
SIZES = [(1000, 6000), (5000, 30000), (10000, 80000)]   # (nodes, relations)
CYTOSCAPE_MAX_NODES = 1000                               # the Cytoscape page above this size takes minutes
GPU_ARGS = ["--no-sandbox", "--use-angle=vulkan", "--enable-features=Vulkan", "--ignore-gpu-blocklist"]

# The frame times of a 1-second zoom, measured in the page. Returns the median and the slowest 5%.
FRAMES = """async (engine) => {
  const times = [];
  let last = performance.now();
  const start = last;
  if (engine === "sigma") renderer.getCamera().animate({ ratio: 0.3 }, { duration: 1000 });
  else cy.animate({ zoom: cy.zoom() * 3 }, { duration: 1000 });
  await new Promise(done => {
    function tick(now) {
      times.push(now - last);
      last = now;
      if (now - start < 1100) requestAnimationFrame(tick); else done();
    }
    requestAnimationFrame(tick);
  });
  times.sort((a, b) => a - b);
  return [times[Math.floor(times.length / 2)], times[Math.floor(times.length * 0.95)]];
}"""
SEARCH = """() => {
  searchBox.value = "construct 12";
  const start = performance.now();
  applyFilters();
  const ms = performance.now() - start;
  searchBox.value = "";
  applyFilters();
  return ms;
}"""
RENDERER = """() => {
  const gl = document.createElement("canvas").getContext("webgl2");
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
}"""


def synthetic(n_nodes, n_relations, seed=1):
    """Return (relations, names) with n_nodes groups of 3 spans and n_relations relations."""
    rng = random.Random(seed)
    names = {}
    spans = []
    for g in range(n_nodes):
        members = [f"construct {g} variant {k}" for k in range(3)]
        names[g] = {"central": members[0], "members": members, "name": f"construct {g}"}
        spans.extend(members)
    relations = []
    for i in range(n_relations):
        # a skewed choice: a few hub constructs, many rare ones, as in real corpora
        cause = spans[int(len(spans) * rng.random() ** 2)]
        effect = spans[int(len(spans) * rng.random() ** 2)]
        relations.append({"rel_id": f"r{i}", "sent_id": f"s{i}", "doc_id": f"p{i % 500}", "page": 1,
                          "cause": cause, "effect": effect, "doi": "", "title": "",
                          "sentence": f"Sentence {i}: {cause} leads to {effect}."})
    return relations, names


def time_page(browser, path, engine):
    """Open one page. Return (seconds until usable, median frame ms, slowest 5% frame ms, search ms)."""
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    start = time.time()
    page.goto("file://" + os.path.abspath(path), timeout=900_000)
    if engine == "sigma":
        page.wait_for_function("typeof renderer !== 'undefined'", timeout=900_000)
    else:
        page.wait_for_function("typeof cy !== 'undefined'", timeout=900_000)
    opened = time.time() - start
    if engine == "sigma":
        page.wait_for_timeout(1500)
        page.click("#layout")                 # stop the layout, so it does not share the frames
    frames = page.evaluate(FRAMES, engine)
    search = page.evaluate(SEARCH)
    page.close()
    return opened, frames[0], frames[1], search


def main():
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, channel="chromium", args=GPU_ARGS)
        probe = browser.new_page()
        print("WebGL renderer:", probe.evaluate(RENDERER))
        probe.close()
        for n_nodes, n_relations in SIZES:
            relations, names = synthetic(n_nodes, n_relations)
            cmap = causal_map(relations, names, min_sentences=1)
            for engine in ["sigma", "cytoscape"]:
                if engine == "cytoscape" and n_nodes > CYTOSCAPE_MAX_NODES:
                    continue
                path = os.path.join(OUT, f"map_{n_nodes}_{engine}.html")
                draw_map(cmap, save=path, engine=engine)
                opened, median, slowest, search = time_page(browser, path, engine)
                size = os.path.getsize(path) / 1e6
                print(f"{n_nodes:>6} nodes, {engine:9s}: page {size:5.1f} MB | usable after {opened:5.1f} s | "
                      f"zoom frame {median:4.0f} ms (slowest 5%: {slowest:4.0f} ms) | search {search:5.0f} ms", flush=True)
        browser.close()


main()
