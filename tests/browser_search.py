"""Offline board UI test. Optional dependencies: playwright and playwright install webkit.

Run with python3 tests/browser_search.py. The public board and all requests are mocked.
"""

from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1] / "leaderboard" / "web"
URL = "https://board.test/wrapped/"
MOCK = """
(() => {
  const id = n => n.toString(16).padStart(32, '0');
  const ada = {id:id(128), name:'Ada', x:'ada_dev'};
  const rank = Number(sessionStorage.getItem('fixtureRank') || 128);
  const score = (year, rank) => ({
    id:id(rank), rank, name:'Builder '+rank, tokens:100001-rank, through:year+'-01-01',
    anonymous:false, mine:false
  });
  let offset = 0;
  function batch(year) {
    return Array.from({length:50}, () => score(year, ++offset));
  }
  window.WrappedCloud = {
    board: async year => { offset = 0; return batch(year); },
    more: async year => batch(year),
    hasMore: () => offset < 100000,
    total: async () => 100000,
    id: row => row?.id,
    details: async () => null,
    lookup: async (year, key) => {
      if (key === id(923)) return score(year, 923);
      if (key === ada.id && !sessionStorage.getItem('withdrawn')) return {...score(year,rank), ...ada};
      return null;
    },
    find: async (year, query) => {
      const prefix = query.toLowerCase();
      if (prefix === 'slow') return new Promise(resolve => { window.finishOld = () => resolve([]); });
      return ['ada','@ada_dev'].some(s => s.startsWith(prefix)) ? [ada] : [];
    }
  };
})();
"""


def serve(route):
    url = urlsplit(route.request.url)
    if url.netloc == "board.test":
        if url.path == "/wrapped/":
            page = (WEB / "index.html").read_text(encoding="utf-8")
            route.fulfill(content_type="text/html; charset=utf-8",
                          body=page.replace('<html lang="en">', '<html lang="en" data-hosted>'))
            return
        for asset in ("style.css", "app.js", "card.js", "usage.js"):
            if url.path == "/wrapped/" + asset:
                route.fulfill(path=WEB / asset)
                return
    route.abort()


def check(page):
    errors = []
    page.set_default_timeout(5000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.route("**/*", serve)
    page.add_init_script(MOCK)
    page.goto(URL)
    rows = page.locator("#results tbody tr")
    query = page.locator("#query")
    option = page.locator("#matches [role=option]")
    saved = page.locator("#saved")
    pin = page.locator("#pin")
    expect(rows).to_have_count(50)
    expect(page.locator("#more")).to_be_enabled()
    page.locator("#more").evaluate("button => button.click()")
    expect(rows).to_have_count(100)
    expect(rows.nth(50).locator("td").first).to_have_text("51")

    # An older search that finishes late cannot erase the current suggestions.
    query.fill("slow")
    page.wait_for_function("typeof window.finishOld === 'function'")
    query.fill("Ada")
    expect(option).to_contain_text("Ada")
    page.evaluate("finishOld()")
    query.press("Enter")
    expect(rows).to_have_count(1)
    expect(rows.locator("td").first).to_have_text("128")
    page.locator("#back").click()
    query.fill("@ada_dev")
    option.click()
    rows.locator(".card-button").click()
    expect(page.locator("#card-title")).to_contain_text("#128")
    page.locator("#share .close").click()

    # A shared link selects a row but cannot mark it as mine or grant deletion.
    year = page.evaluate("new Date().getUTCFullYear()")
    page.goto(f"{URL}?year={year}&id={128:032x}")
    expect(pin).to_contain_text("Remember")
    expect(rows).to_have_count(1)
    expect(rows.locator("td").first).to_have_text("128")
    expect(page.locator("#manage")).to_be_hidden()
    page.locator("#clear").click()
    expect(rows).to_have_count(50)
    expect(saved).to_be_hidden()

    query.fill("Ada")
    option.click()
    pin.click()
    expect(saved).to_contain_text("128")
    for rank, delta in [(104, "Up 24"), (145, "Down 41")]:
        page.evaluate("n => sessionStorage.setItem('fixtureRank', n)", rank)
        page.reload()
        expect(saved).to_contain_text(f"#{rank}")
        expect(saved.locator("span")).to_have_attribute("aria-label", re.compile(delta))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    # Opening someone else's public link leaves the saved shortcut intact.
    page.goto(f"{URL}?year={year}&id={923:032x}")
    expect(rows.locator("td").first).to_have_text("923")
    expect(pin).to_contain_text("Replace")
    page.locator("#back").click()
    expect(saved).to_contain_text("#145")
    saved.click()
    expect(rows.locator("td").first).to_have_text("145")
    expect(page.locator("#manage")).to_be_hidden()
    expect(pin).to_contain_text("Forget")
    pin.click()
    page.reload()
    expect(rows).to_have_count(50)
    expect(saved).to_be_hidden()

    # Withdrawing a public record also clears the shortcut, including after reload.
    query.fill("Ada")
    option.click()
    pin.click()
    page.evaluate("sessionStorage.setItem('withdrawn', 'true')")
    saved.click()
    expect(page.locator("#message")).to_contain_text("no longer")
    page.locator("#clear").click()
    expect(saved).to_be_hidden()
    page.evaluate("sessionStorage.removeItem('withdrawn')")
    page.reload()
    expect(rows).to_have_count(50)
    expect(saved).to_be_hidden()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.webkit.launch(headless=True)
        for width in (320, 402, 1180):
            with browser.new_context(viewport={"width": width, "height": 870},
                                     is_mobile=width < 500, has_touch=width < 500) as context:
                check(context.new_page())
                print(f"WebKit {width}px passed")
        browser.close()
