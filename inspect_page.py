"""
Inspect TopCV detail page HTML structure.
Helps identify what data is available in the raw HTML vs JavaScript-loaded.
Run: python inspect_page.py [URL]
"""

import sys
import io
import re

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from bs4 import BeautifulSoup

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("playwright not installed. Install with: pip install playwright && playwright install chromium")
    sys.exit(1)


def inspect_page(url: str):
    print(f"Inspecting: {url}")
    print("=" * 70)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            ".chrome_profile",
            headless=False,
            channel="chrome",
            viewport={"width": 1280, "height": 800},
            locale="vi-VN",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.new_page()

        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            page.wait_for_selector("span.company-name", timeout=20000)
        except Exception:
            pass

        # Wait for JS to load
        page.wait_for_timeout(5000)
        html = page.content()

        ctx.close()

    soup = BeautifulSoup(html, "html.parser")

    # ── Find all class-based divs that contain salary-related text ──
    print("\n[1] CLASSES with 'salary' or 'lương':")
    for tag in soup.find_all(True):
        cls = " ".join(tag.get("class", []))
        txt = tag.get_text()
        if cls and ("salary" in cls.lower() or "luong" in cls.lower() or "lương" in txt.lower()):
            print(f"  class={cls!r}")
            print(f"    text={txt[:200]!r}")

    # ── Find all classes with 'posted' or 'date' ──
    print("\n[2] CLASSES with 'posted', 'date', or 'ngày':")
    for tag in soup.find_all(True):
        cls = " ".join(tag.get("class", []))
        txt = tag.get_text()
        if cls and ("posted" in cls.lower() or "date" in cls.lower()):
            print(f"  class={cls!r}")
            print(f"    text={txt[:200]!r}")

    # ── Find all info boxes ──
    print("\n[3] INFO BOX classes:")
    for tag in soup.find_all(["div", "span"], class_=re.compile(r'info', re.I)):
        cls = " ".join(tag.get("class", []))
        txt = tag.get_text()[:150]
        if txt.strip():
            print(f"  class={cls!r}  text={txt!r}")

    # ── Find all meta tags (OG data) ──
    print("\n[4] META tags:")
    for meta in soup.find_all("meta"):
        name = meta.get("property") or meta.get("name") or ""
        content = meta.get("content", "")[:200]
        if name and content:
            print(f"  {name}: {content!r}")

    # ── Find script tags with JSON data ──
    print("\n[5] SCRIPT tags containing job data:")
    for script in soup.find_all("script"):
        txt = script.get_text()
        if txt and any(k in txt for k in ['"salary"', '"salary_from"', '"wage"', '"luong"', '"posted"']):
            # Extract JSON-like snippets
            snippets = re.findall(r'\{[^{}]{50,500}\}', txt)
            for s in snippets[:3]:
                if any(k in s for k in ['salary', 'wage', 'luong', 'posted']):
                    print(f"  {s[:300]}")

    # ── Find job-info section ──
    print("\n[6] JOB-INFO section:")
    for section in soup.find_all(["div", "section"], class_=re.compile(r'job.*info|info.*job', re.I)):
        class_name = " ".join(section.get("class", []))
        print(f"  class={class_name}")
        print(f"  text={section.get_text()[:300]!r}")

    # ── Find premium-job-basic section ──
    print("\n[7] PREMIUM-JOB-BASIC section:")
    for section in soup.find_all(["div", "section"], class_=re.compile(r'premium.*job|job.*basic', re.I)):
        class_name = " ".join(section.get("class", []))
        print(f"  class={class_name}")
        print(f"  text={section.get_text()[:500]!r}")

    # ── List ALL unique class names on the page ──
    print("\n[8] ALL unique class names on page:")
    classes = set()
    for tag in soup.find_all(True):
        for cls in tag.get("class", []):
            classes.add(cls)
    for c in sorted(classes):
        print(f"  {c}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("url", nargs="?", default="https://www.topcv.vn/viec-lam/python-developer/2039138.html")
    args = parser.parse_args()
    inspect_page(args.url)
