"""Draw docs/assets/social-card.png, the picture shown when a link to the docs is shared.

    python docs/demo/social_card.py

Uses docs/assets/dashboard.png, so run it after capture.py. Needs Playwright with Chrome.
"""
from __future__ import annotations

import base64
from pathlib import Path

from playwright.sync_api import sync_playwright

ASSETS = Path(__file__).resolve().parents[1] / "assets"
HTML = """<body style="margin:0"><div style="position:relative;width:1200px;height:630px;overflow:hidden;
  background:linear-gradient(135deg,#1f3180,#3553c9);color:#fff;font-family:system-ui,'Noto Sans',sans-serif">
  <div style="position:absolute;left:64px;top:0;width:440px;height:630px;display:flex;flex-direction:column;justify-content:center">
    <div style="font-size:54px;font-weight:700;line-height:1.12">Autonomous Research Orchestrator</div>
    <div style="font-size:27px;line-height:1.4;margin-top:26px;color:#dfe5ff">Research projects run by terminal coding agents,
      checked by a critic, a reviewer and you.</div>
  </div>
  <img src="data:image/png;base64,%s" style="position:absolute;left:560px;top:80px;width:1000px;border-radius:14px;box-shadow:0 20px 60px #0007">
</div></body>"""


def main() -> None:
    shot = base64.b64encode((ASSETS / "dashboard.png").read_bytes()).decode()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.set_content(HTML % shot)
        page.screenshot(path=ASSETS / "social-card.png")
        browser.close()


if __name__ == "__main__":
    main()
