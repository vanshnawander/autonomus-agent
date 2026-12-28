"""Retake every screenshot and the GIF in docs/assets from the demo server. The diagrams come from diagrams.py.

    python docs/demo/serve.py &      # start it fresh: the recording answers its approval
    python docs/demo/capture.py

Needs Playwright with Chrome, ffmpeg, and a Claude Code login (the assistant
writes one explanation and answers one question). Run it after a visible change to the dashboard.
"""
from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from playwright.async_api import Page, async_playwright

BASE = "http://127.0.0.1:8790/#"
RUN = "long-document-attention"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
SHOTS = {
    "dashboard": "/",
    "project": f"/projects/{RUN}",
    "approvals": "/approvals",
    "library": f"/library?run={RUN}",
    "reports": f"/reports?run={RUN}&report=outputs/literature/report.tex",
    # A paper opens on its overview figure, cut from the PDF page where its caption is.
    "overview": f"/library?run={RUN}&list=papers&paper=1706.03762",
}
CURSOR = """() => { const c = document.createElement('div'); c.id = 'demo-cursor';
  c.style.cssText = 'position:fixed;left:640px;top:420px;width:20px;height:20px;margin:-10px;border-radius:50%;background:#3553c955;border:2px solid #3553c9;z-index:99;pointer-events:none';
  document.body.append(c); }"""


async def still(browser, name: str, path: str) -> None:
    page = await browser.new_page(viewport={"width": 1440, "height": 900})
    await page.goto(BASE + path)
    await page.wait_for_timeout(3500)
    await page.screenshot(path=ASSETS / f"{name}.png")
    await page.close()


async def wizard(browser) -> None:
    """The agent step of the new-project form, where each CLI is chosen."""
    page = await browser.new_page(viewport={"width": 1440, "height": 900})
    await page.goto(BASE + "/")
    await page.wait_for_timeout(2500)
    await page.get_by_role("button", name="New project").click()
    await page.wait_for_timeout(600)
    await page.get_by_label("Research topic").fill("What limits attention on long documents?")
    await page.get_by_role("button", name="Continue").click()
    await page.get_by_role("button", name="Continue").click()
    await page.wait_for_timeout(1000)
    await page.screenshot(path=ASSETS / "agent-clis.png")
    await page.close()


class Film:
    """Frames with their own duration; steadier and sharper than a video."""

    def __init__(self, page: Page, folder: Path) -> None:
        self.page, self.folder, self.frames = page, folder, []

    async def snap(self, seconds: float) -> None:
        path = self.folder / f"{len(self.frames):03}.png"
        await self.page.screenshot(path=path)
        self.frames.append((path, seconds))

    async def click(self, target, wait: int = 500, hold: float = 1.4) -> None:
        target = target.first
        await target.scroll_into_view_if_needed()
        box = await target.bounding_box()
        await self.page.evaluate("([x, y]) => { const c = document.getElementById('demo-cursor'); c.style.left = x + 'px'; c.style.top = y + 'px'; }",
                                 [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        await self.snap(0.6)
        await target.click()
        await self.page.wait_for_timeout(wait)
        await self.snap(hold)

    async def drag(self, target, distance: int) -> None:
        box = await target.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        await self.page.mouse.move(x, y)
        await self.page.mouse.down()
        for step in range(1, 6):
            at = x + distance * step / 5
            await self.page.mouse.move(at, y)
            await self.page.evaluate("([x, y]) => { const c = document.getElementById('demo-cursor'); c.style.left = x + 'px'; c.style.top = y + 'px'; }", [at, y])
            await self.snap(0.2)
        await self.page.mouse.up()
        await self.snap(1.0)

    def save(self, target: Path) -> None:
        listing = self.folder / "frames.txt"
        lines = [f"file '{path}'\nduration {seconds}" for path, seconds in self.frames]
        listing.write_text("\n".join([*lines, f"file '{self.frames[-1][0]}'"]))
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-vf",
            "fps=5,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
            str(target)], check=True)


async def film(browser) -> None:
    page = await browser.new_page(viewport={"width": 1280, "height": 800})
    button = lambda name, **options: page.get_by_role("button", name=name, **options)  # noqa: E731
    await page.goto(BASE + "/")
    await page.wait_for_timeout(2500)
    await page.evaluate(CURSOR)
    # Real full screen shows only the frame, which would hide the cursor.
    await page.evaluate("() => { Element.prototype.requestFullscreen = () => Promise.reject(new Error('off for the recording')); }")
    with tempfile.TemporaryDirectory() as folder:
        roll = Film(page, Path(folder))
        await roll.snap(1.8)
        await roll.click(button("Approve", exact=True), 2500, 1.5)
        await roll.click(page.get_by_role("link", name="Library", exact=True), 1500, 2.2)
        await roll.click(button("Start reading"), 1200, 2.0)
        await roll.click(button("Explained", exact=True), 700, 0.8)
        await roll.click(button("Explain this paper"), 300, 0.4)
        for _ in range(110):
            await page.wait_for_timeout(500)
            if await button("Write again").count():
                break
        await page.wait_for_timeout(600)
        cursor = "v => document.getElementById('demo-cursor').style.visibility = v"
        await page.evaluate(cursor, "hidden")
        await page.evaluate("document.querySelector('.explained .math-block')?.scrollIntoView({ block: 'center' })")
        await page.wait_for_timeout(300)
        await page.screenshot(path=ASSETS / "explained.png")
        await page.evaluate("document.querySelector('.text-view').scrollTo(0, 0)")
        await page.evaluate(cursor, "visible")
        for step in range(1, 5):
            await page.evaluate("y => document.querySelector('.text-view').scrollTo(0, y)", step * 330)
            await page.wait_for_timeout(200)
            await roll.snap(0.9)
        await roll.click(button("Focus", exact=True), 700, 1.2)
        await roll.click(button("Side by side"), 2500, 1.2)
        await roll.drag(page.locator(".splitter-paper"), -170)
        await roll.click(button("Ask assistant"), 600, 0.8)
        question = page.get_by_label("Your question")
        text = "In two sentences: why is exact attention faster here?"
        for end in range(9, len(text) + 9, 9):
            await question.fill(text[:end])
            await roll.snap(0.2)
        await question.press("Enter")
        for _ in range(60):
            await page.wait_for_timeout(300)
            await roll.snap(0.2)
            if not await button("Stop", exact=True).count():
                break
        await page.wait_for_timeout(400)
        await roll.snap(2.5)
        links = page.locator(".assistant-log .link-button")
        if await links.count():
            await roll.click(links.last, 2500, 3.0)
        await page.evaluate("document.getElementById('demo-cursor').remove()")
        await page.screenshot(path=ASSETS / "focus.png")
        roll.save(ASSETS / "demo.gif")


async def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome")
        # The film approves the waiting request, so the stills come first.
        await asyncio.gather(*(still(browser, name, path) for name, path in SHOTS.items()))
        await wizard(browser)
        await film(browser)
        await browser.close()
    for path in sorted(ASSETS.iterdir()):
        print(f"{path.name}: {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    asyncio.run(main())
