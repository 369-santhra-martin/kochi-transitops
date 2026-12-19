"""Browser verification against an actual emulator/Beam/Spark database on loopback."""

import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run():
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium")
        )
        page = b.new_page(viewport=dict(width=1440, height=1040))
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        root = os.getenv("TRANSIT_TEST_URL", "http://127.0.0.1:8770")
        from urllib.parse import urlsplit

        assert urlsplit(root).hostname in ("localhost", "127.0.0.1")
        page.goto(root)
        page.wait_for_selector(".stat")
        api = page.request.get(root + "/api/state").json()
        assert (
            api["mode"] == "integrated"
            and api["balance"]["matched"]
            and api["spark_windows"]
        )
        expect(page.locator(".marker")).to_have_count(len(api["vehicles"]))
        if not api["worker"]:
            expect(page.locator(".worker")).to_contain_text("Worker idle")

        def nav(label):
            if page.viewport_size["width"] <= 1080:
                page.get_by_label("Open navigation").click()
            page.locator("nav button").filter(has_text=label).first.click()

        def capture(label):
            if "--capture" in sys.argv:
                page.evaluate("document.fonts.ready")
                page.screenshot(path="docs/" + label + ".png", full_page=True)

        marker = page.get_by_role("button", name="W1-01", exact=True)
        marker.focus()
        page.keyboard.press("Space")
        page.get_by_text("Route details").click()
        expect(page.locator(".popup")).to_contain_text("reporting")
        capture("route")
        page.keyboard.press("Escape")
        expect(page.locator(".popup")).to_have_count(0)
        nav("Pipelines")
        page.locator(".nodes button").filter(has_text="Beam").click()
        expect(page.locator(".stageinfo")).to_contain_text(
            str(api["run"]["rejects"]) + " schema rejects"
        )
        expect(page.locator("tbody tr").first).to_contain_text("Spark")
        capture("integrated")
        page.get_by_label("History route").select_option("M1")
        page.get_by_label("History interval").select_option("15")
        expect(page.locator("tbody tr")).to_have_count(3)
        page.locator(".plot").focus()
        page.keyboard.press("ArrowLeft")
        expect(page.locator(".tip")).to_be_visible()
        if "--axe" in sys.argv:
            page.evaluate(
                Path(
                    os.environ.get(
                        "AXE_JS", "work/axe/node_modules/axe-core/axe.min.js"
                    )
                ).read_text()
                + "\n; true"
            )
            for width in (1440, 390, 1024):
                page.set_viewport_size({"width": width, "height": 900})
                for label in (
                    "Overview",
                    "Pipelines",
                    "Analytics",
                    "Assistant",
                    "Incidents",
                    "Data quality",
                    "Evaluation",
                    "Settings",
                ):
                    nav(label)
                    if label == "Assistant":
                        page.get_by_role("button", name="Compare hypotheses").click()
                        page.locator(".hypothesis summary").first.click()
                    assert page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    ), (width, label)
                    violations = page.evaluate(
                        """async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(x=>[x.id,x.nodes.length,x.nodes[0].target])"""
                    )
                    print(width, label, violations, flush=True)
                    errors.extend(violations)
        assert not errors, errors
        print("Integrated console passed", api["balance"])
        b.close()


if __name__ == "__main__":
    run()
