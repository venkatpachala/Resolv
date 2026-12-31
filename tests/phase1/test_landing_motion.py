"""The landing page's motion files: same in both copies, served by the app, and shipped by the Vercel build."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "docs/product-design/v3/screens/landing"
STATIC = ROOT / "resolv/web/static"
MOTION = {"motion.css": "css", "motion.js": "js", "gsap.min.js": "js", "ScrollTrigger.min.js": "js"}


def _text(path):
    return path.read_text(encoding="utf-8")


def _assets(page):
    return re.findall(r'<(?:link rel="stylesheet" href|script defer src)="([^"]+)"', page)


def test_both_copies_of_the_page_are_the_same_apart_from_file_paths():
    def plain(page):
        return re.sub(r'(href|src)="[^"]*/([\w.]+\.(?:css|js|woff2|webp))"', r'\1="\2"', page)

    assert plain(_text(DESIGN / "index.html")) == plain(_text(STATIC / "landing.html"))
    for name, folder in {**MOTION, "landing.css": "css"}.items():
        assert _text(DESIGN / name) == _text(STATIC / folder / name), name


def test_the_app_serves_every_motion_file(client):
    assets = _assets(client.get("/").text)
    assert {a.rsplit("/", 1)[1] for a in assets} >= set(MOTION)
    for asset in assets:
        assert client.get(asset).status_code == 200, asset


def test_the_vercel_build_copies_every_file_the_page_loads():
    build = _text(DESIGN / "build.sh")
    for asset in _assets(_text(DESIGN / "index.html")):
        assert asset in build.split(), asset


def test_all_motion_is_off_when_the_visitor_asks_for_less():
    css = re.sub(r"/\*.*?\*/", "", _text(DESIGN / "motion.css"), flags=re.S).strip()
    assert css.startswith("@media (prefers-reduced-motion: no-preference) {") and css.count("@media (prefers") == 1
    depth = 0
    for i, ch in enumerate(css):  # the one block wraps the whole file
        depth += (ch == "{") - (ch == "}")
        assert depth > 0 or i in range(css.index("{")) or i == len(css) - 1
    assert 'matchMedia("(prefers-reduced-motion: reduce)").matches) return;' in _text(DESIGN / "motion.js")


def test_the_chat_story_stays_off_and_silent_unless_the_script_turns_it_on(client):
    page = client.get("/").text
    assert '<div class="story" aria-hidden="true">' in page  # the two cards above it carry the same words
    assert ".story { display: none; }" in _text(DESIGN / "landing.css")
    for words in ("Order help, verified", "Photos for damaged items"):
        assert page.index(words) < page.index('class="story"'), words


def test_the_policy_sheet_shows_its_used_lines_without_any_script(client):
    page = client.get("/").text
    assert page.count('<li class="is-used">') == 3
    assert ".policy .is-used::before {" in _text(DESIGN / "landing.css")


def test_the_guardrail_stepper_repeats_the_four_cards_and_stays_off_without_script(client):
    page = client.get("/").text
    cards, stepper = page.split('<div class="gr" aria-hidden="true">')
    cards = cards.split('<ul class="guards">')[1]
    titles = re.findall(r"<b>([^<]+)</b>", cards)
    assert len(titles) == 4
    for title in titles:
        assert stepper.count(f"<b>{title}</b>") == 2, title  # once on the rail, once on its card
    assert ".gr { display: none; }" in _text(DESIGN / "landing.css")


def test_the_vercel_build_ships_the_fonts():
    build = _text(DESIGN / "build.sh")
    assert "cp ../../foundations/fonts/* public/fonts/" in build
    ours, design = STATIC / "css/fonts", ROOT / "docs/product-design/v3/foundations/fonts"
    assert {f.name for f in ours.iterdir()} == {f.name for f in design.iterdir()} != set()


def test_the_photos_are_small_shipped_and_in_both_copies(client):
    page = client.get("/").text
    names = {f.name for f in (STATIC / "img").iterdir()}
    assert names == {f.name for f in (DESIGN / "img").iterdir()} == set(re.findall(r"/img/(\w+\.webp)", page))
    for name in names:
        photo = client.get(f"/_resolv/static/img/{name}")
        assert photo.status_code == 200 and photo.content == (DESIGN / "img" / name).read_bytes(), name
        assert len(photo.content) < 60_000, name
    assert "cp img/* public/img/" in _text(DESIGN / "build.sh")
    assert "not real customers" in page  # the people are AI-made, and the page says so


def test_vercel_accepts_the_build_command():
    command = json.loads(_text(DESIGN / "vercel.json"))["buildCommand"]
    assert command == "sh build.sh" and len(command) <= 256  # Vercel refuses longer ones
