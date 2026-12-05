"""Capture screenshots for critic audit."""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

async def main():
    root = Path(__file__).parent.parent
    html_path = (root / "docs" / "index.html").absolute()

    async with async_playwright() as p:
        browser = await p.chromium.launch()

        # Desktop light
        page = await browser.new_page(viewport={"width": 1440, "height": 900})
        await page.goto(f"file://{html_path}")
        await page.evaluate("() => document.documentElement.setAttribute('data-theme', 'light')")
        await page.screenshot(path=str(root / "shots" / "desktop_light_hud.png"), full_page=False)
        await page.goto(f"file://{html_path}?mode=technical")
        await page.screenshot(path=str(root / "shots" / "desktop_light_tech.png"), full_page=True)
        await page.close()

        # Desktop dark
        page = await browser.new_page(viewport={"width": 1440, "height": 900})
        await page.goto(f"file://{html_path}")
        await page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
        await page.screenshot(path=str(root / "shots" / "desktop_dark_hud.png"), full_page=False)
        await page.close()

        # Mobile
        page = await browser.new_page(viewport={"width": 390, "height": 844})
        await page.goto(f"file://{html_path}")
        await page.screenshot(path=str(root / "shots" / "mobile_hud.png"), full_page=True)
        await page.close()

        await browser.close()
        print("Screenshots captured to shots/")

if __name__ == "__main__":
    asyncio.run(main())
