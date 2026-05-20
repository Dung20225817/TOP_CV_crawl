import argparse
import json
import sys
import io
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# Fix encoding cho terminal Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

def setup_file(filename, is_append):
    mod = "a+" if is_append else "w"
    bra = ']' if is_append else '['
    with open(filename, mod, encoding="utf-8") as f:
        f.writelines(bra)

def write_file(filename, data, deli):
    with open(filename, "a+", encoding="utf-8") as f:
        f.writelines(deli)
        json.dump(data, f, indent=2, ensure_ascii=False)

def fetch_list_page(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    # Cloudflare challenge có thể mất vài giây — chờ selector hoặc tối đa 20s
    try:
        page.wait_for_selector("h3.title", timeout=20000)
    except Exception:
        page.wait_for_timeout(5000)
    return page.content()

def fetch_detail_page(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    try:
        page.wait_for_selector("span.company-name", timeout=20000)
    except Exception:
        page.wait_for_timeout(5000)
    return page.content()


def parse_detail(html, link):
    """Phân tích HTML chi tiết bài đăng, hỗ trợ cả 3 loại trang TopCV."""
    soup = BeautifulSoup(html, "html.parser")

    company_tag = soup.find("span", class_="company-name")
    if company_tag is None:
        return None
    company_name = company_tag.get_text(strip=True)

    is_brand = "/brand/" in link

    # --- Lấy tiêu đề ---
    if is_brand:
        # Loại 1: trang brand FPT-style
        title_tag = soup.find("h2", class_="premium-job-basic-information__content--title")
        if title_tag is None:
            # Loại 2: trang brand VPBank-style (box-header > h2.title hoặc h1)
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

    # --- Lấy nội dung ---
    if is_brand:
        # Loại 1: FPT premium-job-description__box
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
            # Loại 2: VPBank box-info style
            for box in soup.find_all("div", class_="box-info"):
                h2 = box.find("h2", class_="title")
                if not h2:
                    continue
                key = h2.get_text(strip=True)
                h2_copy = h2.__copy__()
                h2.extract()
                val = box.get_text(separator=" ", strip=True)
                h2.insert_before(h2_copy)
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

def get_list_link(start, end):
    return [
        f"https://www.topcv.vn/tim-viec-lam-it-phan-mem-c10026?salary=0&exp=0&company_field=0&sort=up_top&page={i}"
        for i in range(start, end + 1)
    ]

def get_links_company(page, list_link):
    seen = set()
    links = []
    for url in list_link:
        html = fetch_list_page(page, url)
        soup = BeautifulSoup(html, "html.parser")
        for h3 in soup.find_all('h3', class_='title'):
            a = h3.find('a', href=True)
            if a:
                href = a['href'].split('?')[0]
                if href not in seen:
                    seen.add(href)
                    links.append(href)
    return links

def crawl_contents(page, filename, links_company):
    setup_file(filename, False)
    deli = ""

    for link in links_company:
        try:
            html = fetch_detail_page(page, link)
        except Exception as e:
            print(f"[SKIP] {link} — {e}")
            continue

        data = parse_detail(html, link)
        if data is None:
            continue

        write_file(filename, data, deli)
        deli = ",\n"
        print(f"[OK] {data['ten_cong_ty']} | {data['ten_vi_tri']}")

    setup_file(filename, True)

if __name__ == "__main__":
    print("Parsing Args")
    parser = argparse.ArgumentParser()
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()

    print(f"Start crawling from {args.start} to {args.end}")
    links = get_list_link(int(args.start), int(args.end))

    # Dùng persistent context để Cloudflare tin tưởng session (lưu cookie)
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

        links_company = get_links_company(page, links)
        print(f"Found {len(links_company)} job listings")

        filename = f"recruit_{args.start}_{args.end}.json"
        crawl_contents(page, filename, links_company)
        ctx.close()

    print(f"Done! Saved to {filename}")
