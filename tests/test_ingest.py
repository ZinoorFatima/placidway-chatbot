from app.ingest.build import build_kb
from app.ingest.chunk import chunk_page
from app.ingest.extract import extract_page
from app.ingest.fetch import FetchError, FetchResult, decode_html
from app.ingest.robots import RobotsRules

PLACIDWAY_STYLE_ROBOTS = """
User-agent: *
User-agent: GPTBot
Allow: /
Disallow: /rfi/
Disallow: /ajax/
Disallow: /editor_images/*.mp3
"""

PACKAGE_HTML = """
<html><head><title>Alternative Adrenal Cancer Treatment in Tijuana</title></head><body>
<header>Menu Plastic Surgery Dentistry</header>
<div class="row package-dt-main-row">
  <main>
    <div class="request-vido-popup-main"><select><option>Pacific/Midway</option></select></div>
    <h2>Cost of Adrenal Cancer Treatment</h2>
    <table>
      <tr><th>Program Type</th><th>Duration</th><th>Total Cost (USD)</th><th>Actions</th></tr>
      <tr><td>Out-Patient Program</td><td>3 Weeks</td><td>$18,995</td><td><button>Chat</button></td></tr>
      <tr><td></td><td></td><td>$18995</td><td></td></tr>
    </table>
    <h3>Included in the In-Patient Program ($30,000 USD)</h3>
    <ul><li><strong>Full Room and Board:</strong> Private accommodations and three meals daily.</li></ul>
    <p>Prices range between =$priceRange?> in Tijuana. The patient\x92s plan is personal.</p>
  </main>
  <div class="col-md-4"><ul><li>Price Range: $18995 - $18995</li></ul></div>
</div>
<footer>Copyright</footer>
</body></html>
"""


def test_robots_uses_longest_match_not_file_order():
    rules = RobotsRules(PLACIDWAY_STYLE_ROBOTS)
    agent = "PlacidWayKnowledgeBot/1.0"
    assert rules.can_fetch(agent, "/package/7902/Alternative-Adrenal")
    assert rules.can_fetch(agent, "/price-list/5/ITC")
    # urllib.robotparser would allow these because "Allow: /" comes first.
    assert not rules.can_fetch(agent, "/rfi/5/ITC")
    assert not rules.can_fetch(agent, "/editor_images/a/b.mp3")


def test_decode_repairs_stray_cp1252_bytes():
    assert decode_html("patient\x92s caf\xc3\xa9".encode("latin-1")) == "patient’s café"


def test_extract_keeps_content_and_drops_chrome():
    html = decode_html(PACKAGE_HTML.encode("latin-1"))
    page = extract_page(html, "https://example.test/p", "treatment_package")
    text = page.text
    assert "Program Type: Out-Patient Program | Duration: 3 Weeks | Total Cost (USD): $18,995" in text
    assert "Actions" not in text and "Chat" not in text  # action column dropped
    assert "Pacific/Midway" not in text  # popup removed
    assert "Plastic Surgery" not in text and "Copyright" not in text  # header/footer removed
    assert "$priceRange" not in text  # template artifact removed
    assert "• Full Room and Board: Private accommodations" in text  # label joined to value
    assert "patient’s" in text
    # A price row with no procedure name is dropped rather than misattributed.
    assert "Total Cost (USD): $18995" not in text
    headings = [s.heading for s in page.sections]
    assert "Included in the In-Patient Program ($30,000 USD)" in headings
    assert "Clinic facts (sidebar)" in headings


def test_chunks_carry_page_and_section_context():
    html = decode_html(PACKAGE_HTML.encode("latin-1"))
    chunks = chunk_page(extract_page(html, "https://example.test/p", "treatment_package"), 3)
    assert chunks and all(c.url == "https://example.test/p" for c in chunks)
    assert all(c.page_title == "Alternative Adrenal Cancer Treatment in Tijuana" for c in chunks)
    assert any("$18,995" in c.text and "Cost of Adrenal" in c.heading for c in chunks)


class FakeFetcher:
    def __init__(self, pages: dict[str, str], failing: set[str] = frozenset()):
        self.pages, self.failing = pages, failing

    def fetch(self, url):
        if url in self.failing:
            raise FetchError("HTTP 503")
        return FetchResult(url, 200, self.pages.get(url, PACKAGE_HTML), "2026-11-13T00:00:00+00:00")


def test_refresh_keeps_previous_content_when_a_page_fails():
    first, report = build_kb(None, FakeFetcher({}))
    assert report["any_change"] and not report["failed"]
    failing_url = first["sources"][0]["url"]
    second, report2 = build_kb(first, FakeFetcher({}, failing={failing_url}))
    assert report2["failed"][0]["url"] == failing_url
    assert any(s["url"] == failing_url for s in second["sources"])  # still there


def test_noop_refresh_reports_no_change():
    first, _ = build_kb(None, FakeFetcher({}))
    second, report = build_kb(first, FakeFetcher({}))
    assert not report["any_change"]
    assert second["version"] == first["version"]
