"""Local end-to-end check. Runs against an isolated in-memory app on loopback."""

import os
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

root = "http://127.0.0.1:8766"


def exercise(browser, width):
    page = browser.new_page(
        viewport={"width": width, "height": 1000 if width > 620 else 844},
        reduced_motion="reduce",
    )
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    page.goto(root)

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def navigate(name):
        if width <= 1080:
            click("Open navigation")
        page.locator("nav button").filter(has_text=name).click()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
            width,
            name,
        )

    def shot(name):
        if "--capture" in sys.argv:
            page.evaluate("document.fonts.ready")
            page.screenshot(path=f"docs/{name}.png", full_page=True)

    page.wait_for_selector(".stat")
    if width == 1440:
        shot("overview")
    if width == 390:
        shot("mobile")
    click("Pause simulation")
    page.wait_for_selector('[aria-label="Resume simulation"]')
    click("Metro")
    expect(page.locator(".marker")).to_have_count(26)
    click("Water Metro")
    click("Bus")
    expect(page.get_by_text("Select a mode to show vehicles")).to_be_visible()
    click("Metro")
    click("Expand map")
    click("Zoom in")
    click("Recenter")
    click("M1-03")
    expect(page.locator(".popup")).to_contain_text("aboard")
    click("Close details")
    click("Collapse map")
    click("Investigate with assistant")
    page.wait_for_selector("article")
    hypothesis = page.locator(".hypothesis summary").first
    hypothesis.click()
    expect(page.get_by_text("Counterevidence").first).to_be_visible()
    if width == 1440:
        shot("investigation")
    if width == 390:
        shot("mobile-investigation")
    hypothesis.click()
    click("Has this happened before?")
    expect(page.locator("article")).to_have_count(2)
    history = page.get_by_label("Investigation history")
    expect(history.locator("option")).to_have_count(3)
    history.select_option(index=2)
    expect(page.locator("article")).to_have_count(3)
    expect(page.locator("article").last).to_contain_text("Saved report #")
    page.locator("article:last-of-type > details > summary").click()
    expect(page.locator("article:last-of-type > details")).to_have_attribute("open", "")
    navigate("Incidents")
    click("Acknowledge")
    click("Approve")
    page.get_by_text("acknowledged", exact=False).first.wait_for()
    page.get_by_label("Incident status").select_option("Closed")
    page.locator(".event").first.wait_for()
    navigate("Pipelines")
    page.locator("select").first.select_option("10")
    if width == 1440:
        shot("pipeline")
    navigate("Analytics")
    expect(page.locator("tbody tr")).to_have_count(60)
    results = page.get_by_role("region", name="Route results")
    page.get_by_label("History interval").focus()
    page.keyboard.press("Tab")
    expect(results).to_be_focused()
    page.keyboard.press("PageDown")
    expect(results).not_to_have_js_property("scrollTop", 0)
    if width == 390:
        page.keyboard.press("ArrowRight")
        expect(results).not_to_have_js_property("scrollLeft", 0)
    navigate("Data quality")
    click("Review recovery")
    click("Approve")
    page.get_by_text("0 pending").wait_for()
    navigate("Evaluation")
    page.get_by_text("10 / 10").wait_for()
    navigate("Settings")
    click("Standard service")
    expect(page.get_by_text("Standard service", exact=True).last).to_have_attribute(
        "aria-pressed", "true"
    )
    click("4×")
    navigate("Overview")
    page.get_by_text("All monitored signals within limits").wait_for()
    assert not errors, errors
    print("Passed", width)
    page.close()


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
        )
        for width in (1440, 390, 1024):
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.api:app",
                    "--port",
                    "8766",
                    "--log-level",
                    "warning",
                ],
                env={
                    **os.environ,
                    "TRANSIT_DB": ":memory:",
                    "TRANSIT_MODEL": "offline",
                },
            )
            try:
                for _ in range(80):
                    if proc.poll() is not None:
                        raise RuntimeError("server failed")
                    try:
                        with urlopen(root):
                            break
                    except OSError:
                        time.sleep(0.1)
                exercise(browser, width)
            finally:
                proc.terminate()
                proc.wait()
        browser.close()


if __name__ == "__main__":
    main()
