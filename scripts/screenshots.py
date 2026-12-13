"""Rebuild the GitHub gallery from a local FicusPulse demo."""

import os
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

DEMO = "http://127.0.0.1:8411"
OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"


def capture(page: Page):
    def navigate(view):
        page.locator("nav").get_by_text(view, exact=True).click()
        page.evaluate("window.scrollTo(0, 0)")

    def resize(width, height):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(350)

    def save(name, **options):
        page.mouse.move(0, 0)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(1000)  # ECharts animates inside a canvas.
        page.screenshot(path=OUTPUT / f"{name}.png", animations="disabled", **options)
        print(name, page.viewport_size)

    session = page.request.get(DEMO + "/api/v1/session", max_redirects=0)
    if not session.ok or session.json().get("demo") is not True:
        raise SystemExit("Start the local demo with python manage.py demo first.")
    page.goto(DEMO)
    page.locator(".analytics canvas").first.wait_for()
    page.evaluate("document.fonts.ready")
    resize(1440, page.evaluate("document.documentElement.scrollHeight"))
    save("overview")

    navigate("Monitors")
    page.locator(".rowName").filter(has_text="Checkout").first.click()
    row = page.locator(".tableBox tbody tr").nth(2)
    row.wait_for()
    resize(1440, round(row.evaluate("e => e.getBoundingClientRect().bottom")))
    save("monitor")

    resize(1440, 900)
    navigate("Agents")
    page.locator("main canvas").first.wait_for()
    save("agents")

    navigate("Incidents")
    for item in page.locator("details summary").all():
        item.click()
    resize(1280, 720)
    save("incidents")

    resize(1440, 1550)
    navigate("Dashboards")
    page.get_by_text("Edit layout", exact=True).click()
    for widget in ("Heatmap", "Slowest pages"):
        page.get_by_label("Add widget").select_option(widget)
    page.wait_for_timeout(450)
    grip = page.locator(".grip").filter(has_text="Slowest pages").bounding_box()
    tile = page.locator(".widget").filter(has_text="Heatmap").bounding_box()
    x, y = grip["x"] + 12, grip["y"] + 6
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + tile["width"] + 16, y - tile["height"] - 16, steps=25)
    page.mouse.up()
    for widget in ("Heatmap", "Slowest pages"):
        handle = (
            page.locator(".widget")
            .filter(has_text=widget)
            .locator(".react-resizable-handle-se")
            .bounding_box()
        )
        x, y = handle["x"] + 14, handle["y"] + 14
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x, y + 116, steps=10)
        page.mouse.up()
        page.wait_for_timeout(300)
    page.get_by_text("Save", exact=True).click()
    page.get_by_text("Edit layout", exact=True).wait_for()
    with page.expect_response("**/overview?hours=168*"):
        page.get_by_label("Period", exact=True).select_option("168")
    resize(1440, 1160)
    page.locator(".heatrow").nth(2).locator("button").nth(12).click()
    save("dashboard")

    with page.expect_response("**/overview?hours=24*"):
        page.get_by_label("Period", exact=True).select_option("24")
    resize(1280, 1080)
    navigate("Pages")
    page.get_by_text("/products/:id", exact=True).click()
    page.get_by_label("Visitor route").select_option("/products/42")
    page.get_by_label("Metric", exact=True).select_option("LCP")
    page.locator(".dialog canvas").first.wait_for()
    page.wait_for_timeout(400)
    box = page.locator(".dialog").bounding_box()
    save(
        "visitors",
        clip=dict(
            x=box["x"] - 36, y=box["y"] - 36, width=box["width"] + 72, height=box["height"] + 72
        ),
    )
    page.get_by_label("Close", exact=True).click()

    navigate("Overview")
    page.locator(".analytics canvas").first.wait_for()
    resize(390, 844)
    save("mobile", full_page=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=1.5,
            locale="en-US",
            timezone_id="UTC",
        )
        page.set_default_timeout(6000)
        capture(page)
        browser.close()
