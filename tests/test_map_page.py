"""Browser tests for the page of draw_map(). Marked slow: each test opens Chromium.

The tests need Playwright and its Chromium:
    pip install playwright
    playwright install chromium
Without them, the tests skip. Headless Chromium draws WebGL in software. That is enough to test
that the page works. Do not use it to time the page: benchmarks/map/run_benchmark.py uses the GPU.
"""

import html
import random

import pytest

from theoryminer import causal_map, draw_map
from theoryminer.causal_map import _page_html

sync_api = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.slow

LAYOUT_WAIT_MS = 2500      # the layout moves the nodes within this time
# A sample of node positions: the test compares two samples to see that the layout runs.
POSITIONS = "() => { const a = []; graph.forEachNode((n, x) => { if (a.length < 40) a.push(x.x + x.y); }); return a; }"


def synthetic_map(n_nodes=200, n_relations=800):
    """Return a causal map with n_nodes groups of two spans and random relations between them."""
    rng = random.Random(1)
    names = {}
    spans = []
    for g in range(n_nodes):
        members = [f"construct {g} a", f"construct {g} b"]
        names[g] = {"central": members[0], "members": members, "name": f"construct {g}"}
        spans.extend(members)
    relations = []
    for i in range(n_relations):
        relations.append({"rel_id": f"r{i}", "sent_id": f"s{i}", "doc_id": f"p{i % 40}", "page": 1,
                          "cause": rng.choice(spans), "effect": rng.choice(spans),
                          "sentence": f"Sentence {i}.", "doi": "", "title": ""})
    return causal_map(relations, names, min_sentences=1)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        except sync_api.Error as error:
            pytest.skip(f"Playwright has no Chromium: {error}")
        yield chromium
        chromium.close()


def open_page(browser, path, init_script=None):
    """Open a page file. Return the page and the list that collects its JavaScript errors."""
    page = browser.new_page(viewport={"width": 1300, "height": 800}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    if init_script:
        page.add_init_script(init_script)
    page.goto(path.as_uri())
    return page, errors


def layout_moves(frame):
    """Return True when the layout moves the nodes."""
    before = frame.evaluate(POSITIONS)
    frame.wait_for_timeout(LAYOUT_WAIT_MS)
    after = frame.evaluate(POSITIONS)
    return before != after


def test_the_sigma_page_opens_filters_and_lays_out(browser, tmp_path):
    path = tmp_path / "map.html"
    draw_map(synthetic_map(), save=str(path))
    page, errors = open_page(browser, path)
    page.wait_for_function("typeof renderer !== 'undefined'")
    assert "of 200 nodes" in page.inner_text("#count")
    assert layout_moves(page)
    page.fill("#search", "construct 7")
    page.wait_for_function("document.getElementById('count').textContent.includes('matches')")
    assert errors == []


def test_the_sigma_page_saves_an_svg_picture(browser, tmp_path):
    path = tmp_path / "map.html"
    draw_map(synthetic_map(), save=str(path))
    page, errors = open_page(browser, path)
    page.wait_for_function("typeof renderer !== 'undefined'")
    page.select_option("#format", "svg")
    with page.expect_download() as download:
        page.click("#save")
    picture = tmp_path / "picture.svg"
    download.value.save_as(picture)
    text = picture.read_text(encoding="utf-8")
    assert text.startswith("<svg")
    assert text.count("<circle") >= 100
    assert errors == []


def test_the_layout_runs_without_a_web_worker(browser, tmp_path):
    # Some notebook frames block web workers. Then the layout runs on the page in short steps.
    path = tmp_path / "map.html"
    draw_map(synthetic_map(), save=str(path))
    page, errors = open_page(browser, path, init_script="window.Worker = undefined;")
    page.wait_for_function("typeof renderer !== 'undefined'")
    assert layout_moves(page)
    assert page.evaluate("useWorker") is False
    assert errors == []


def test_the_page_works_in_a_notebook_frame(browser, tmp_path):
    # The same <iframe srcdoc="..."> that draw_map() writes into a notebook cell.
    page_html = _page_html(synthetic_map(), None, "frame test")
    path = tmp_path / "frame.html"
    path.write_text(f'<div><iframe srcdoc="{html.escape(page_html, quote=True)}" style="width:100%;height:700px">'
                    "</iframe></div>", encoding="utf-8")
    page, errors = open_page(browser, path)
    page.wait_for_function("document.querySelector('iframe').contentDocument.readyState === 'complete'")
    frame = page.frames[1]
    frame.wait_for_function("typeof renderer !== 'undefined'")
    assert layout_moves(frame)
    assert errors == []


def test_the_cytoscape_page_opens(browser, tmp_path):
    path = tmp_path / "map.html"
    draw_map(synthetic_map(n_nodes=60, n_relations=150), save=str(path), engine="cytoscape")
    page, errors = open_page(browser, path)
    page.wait_for_function("typeof cy !== 'undefined' && document.getElementById('count').textContent !== ''")
    assert "of 60 nodes" in page.inner_text("#count")
    assert errors == []
