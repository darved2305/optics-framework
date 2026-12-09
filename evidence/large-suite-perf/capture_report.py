"""Open the same failed case and verify its evidence in Google Chrome."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("screenshot", type=Path)
    args = parser.parse_args()
    report = args.report.resolve()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=False)
        page = browser.new_page(viewport={"width": 1210, "height": 940})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(report.as_uri())
        row = page.get_by_role("row").filter(
            has=page.get_by_role("rowheader", name="Case 00001", exact=True)
        )
        failure = row.get_by_role("button", name="FAIL").first
        failure.click()
        detail = page.locator("#" + failure.get_attribute("aria-controls"))
        image = detail.get_by_role("img", name="ChromeA when Case 00001 failed")
        page.wait_for_function("image => image.complete && image.naturalWidth > 0", arg=image.element_handle())
        assert detail.get_by_text("division by zero", exact=False).is_visible()  # nosec B101
        page.screenshot(path=args.screenshot)
        detail.get_by_role("link", name="Page source").click()
        assert page.get_by_text("Fixture Marker").is_visible()  # nosec B101
        assert "failure_Case%2000001_ChromeA.html" in page.url  # nosec B101
        assert not errors, errors  # nosec B101
        browser.close()
    print(f"Opened Case 00001 on ChromeA, decoded the JPEG and followed the page-source link in {report}")


if __name__ == "__main__":
    main()
