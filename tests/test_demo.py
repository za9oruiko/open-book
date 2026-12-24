"""The static demo in a real browser, built the way it is published."""

import functools
import http.server
import json
import subprocess
import threading
from pathlib import Path

import pytest
from conftest import CUT_WORDS, WIDE_TEXT

ROOT = Path(__file__).parent.parent
PAPER = json.loads((ROOT / "site/paper.json").read_text())


@pytest.fixture(scope="module")
def address():
    subprocess.run(["sh", "site/build.sh"], cwd=ROOT, check=True)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT / "out/site")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture
def demo(browser, address):
    view = browser.new_page(viewport={"width": 1280, "height": 900})
    problems = []
    view.on("pageerror", lambda error: problems.append(str(error)))
    view.on("console", lambda said: problems.append(said.text) if said.type == "error" else None)
    view.goto(address)
    view.locator("#paper > li").first.wait_for()
    yield view
    view.close()
    assert problems == []


def test_the_paper_is_complete_and_counted_correctly(demo):
    right = sum(answer["choice"] == answer["right"] for answer in PAPER["answers"])
    assert len(PAPER["answers"]) == demo.locator("#paper > li").count() == 30
    assert f"{right} of 30" in demo.locator("#score").inner_text()


def test_wrong_answers_can_be_listed(demo):
    wrong = sum(answer["choice"] != answer["right"] for answer in PAPER["answers"])
    demo.get_by_role("button", name="Wrong").click()
    assert demo.locator("#paper > li:visible").count() == wrong
    demo.get_by_role("button", name="All").click()
    assert demo.locator("#paper > li:visible").count() == 30


def test_questions_with_a_picture_say_so(demo):
    shown = sum("abgebildet" in answer["text"] for answer in PAPER["answers"])
    assert demo.get_by_text("This question shows a picture").count() == shown > 0


def test_every_proof_links_to_the_official_file(demo):
    links = demo.locator(".proof a").evaluate_all("links => links.map(link => link.href)")
    assert links and all("ccr-zkr.org" in link and "#page=" in link for link in links)


def test_it_fits_on_a_phone(demo):
    demo.set_viewport_size({"width": 320, "height": 700})
    demo.locator("#paper details").evaluate_all("all => all.forEach(one => one.open = true)")
    demo.evaluate(WIDE_TEXT)
    assert demo.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert demo.evaluate(CUT_WORDS) == []
