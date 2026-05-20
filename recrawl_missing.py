"""
Script crawl lại các bản ghi bị thiếu thông tin (brand page) trong các file JSON đã có,
sau đó cập nhật (patch) trực tiếp vào từng file.

Cách dùng:
    python recrawl_missing.py
"""

import json
import glob
import sys
import io
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def parse_detail(html, link):
    """Phân tích HTML chi tiết bài đăng, hỗ trợ cả 3 loại trang TopCV."""
    soup = BeautifulSoup(html, "html.parser")

    company_tag = soup.find("span", class_="company-name")
    if company_tag is None:
        return None
    company_name = company_tag.get_text(strip=True)

    is_brand = "/brand/" in link

    if is_brand:
        title_tag = soup.find("h2", class_="premium-job-basic-information__content--title")
        if title_tag is None:
            box_header = soup.find("div", class_="box-header")
            if box_header:
                title_tag = box_header.find(["h1", "h2"])
    else:
        title_tag = soup.find("h1", class_="job-detail__info--title")

    job_title = title_tag.get_text(strip=True) if title_tag else ""

    data = {
        "url": link,
        "ten_vi_tri": job_title,
        "ten_cong_ty": company_name,
    }

    if is_brand:
        boxes = soup.find_all("div", class_="premium-job-description__box")
        if boxes:
            for box in boxes:
                h2 = box.find("h2", class_="premium-job-description__box--title")
                content_div = box.find("div", class_="premium-job-description__box--content")
                if h2 and content_div:
                    key = h2.get_text(strip=True)
                    val = content_div.get_text(separator=" ", strip=True)
                    data[key] = val
        else:
            for box in soup.find_all("div", class_="box-info"):
                h2 = box.find("h2", class_="title")
                if not h2:
                    continue
                key = h2.get_text(strip=True)
                h2.extract()
                val = box.get_text(separator=" ", strip=True)
                if val:
                    data[key] = val
    else:
        job_desc = soup.find("div", class_="job-description")
        if job_desc:
            for item in job_desc.find_all("div", class_="job-description__item"):
                h3 = item.find("h3")
                content_div = item.find("div", class_="job-description__item--content")
                if h3 and content_div:
                    key = h3.get_text(strip=True)
                    val = content_div.get_text(separator=" ", strip=True)
                    data[key] = val

    return data


def is_incomplete(rec):
    return not rec.get("ten_vi_tri") or len(rec.keys()) <= 3


def fetch_page(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    try:
        page.wait_for_selector("span.company-name", timeout=20000)
    except Exception:
        page.wait_for_timeout(5000)
    return page.content()


def main():
    files = sorted(glob.glob("recruit_*.json"))

    url_to_files = {}
    for fname in files:
        with open(fname, encoding="utf-8") as f:
            data = json.load(f)
        for i, rec in enumerate(data):
            if is_incomplete(rec):
                url = rec["url"]
                url_to_files.setdefault(url, []).append((fname, i))

    unique_urls = list(url_to_files.keys())
    print(f"Tìm thấy {len(unique_urls)} URL duy nhất cần crawl lại")

    if not unique_urls:
        print("Không có bản ghi nào cần cập nhật.")
        return

    file_data = {}
    for fname in files:
        with open(fname, encoding="utf-8") as f:
            file_data[fname] = json.load(f)

    user_data_dir = ".chrome_profile"
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            channel="chrome",
            viewport={"width": 1280, "height": 800},
            locale="vi-VN",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.new_page()

        for url in unique_urls:
            try:
                html = fetch_page(page, url)
                new_data = parse_detail(html, url)
            except Exception as e:
                print(f"[SKIP] {url} — {e}")
                continue

            if new_data is None:
                print(f"[FAIL] Không lấy được company_name: {url}")
                continue

            for fname, idx in url_to_files[url]:
                file_data[fname][idx] = new_data

            title = new_data.get("ten_vi_tri", "")
            company = new_data.get("ten_cong_ty", "")
            fields = len(new_data) - 3
            print(f"[OK] {company} | {title} | +{fields} trường")

        ctx.close()

    for fname in files:
        with open(fname, "w", encoding="utf-8") as f:
            json.dump(file_data[fname], f, indent=2, ensure_ascii=False)

    print(f"\nĐã cập nhật {len(files)} file JSON.")


if __name__ == "__main__":
    main()
