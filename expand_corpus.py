"""
Expand the job corpus to ≥ 2,000 JDs by scraping additional TopCV categories.

Categories to scrape:
  1. AI/ML Engineer (c10026 is the existing IT Software category)
  2. DevOps / Cloud (new category)
  3. Mobile Development (new category)
  4. QA / Testing (new category)
  5. Data Engineer (new category)

Usage:
    python expand_corpus.py                    # scrape all categories
    python expand_corpus.py --categories devops  # scrape only devops
    python expand_corpus.py --resume            # resume from checkpoint
"""

import json
import re
import sys
import io
import time
import random
import hashlib
import argparse
from datetime import datetime

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ──────────────────────────────────────────────
# Category configuration
# ──────────────────────────────────────────────

CATEGORIES = {
    "ai_ml": {
        "name": "AI/ML Engineer",
        "url": "https://www.topcv.vn/tim-viec-lam-ai-machine-learning-c10031",
        "page_param": "page",
    },
    "devops": {
        "name": "DevOps/SRE",
        "url": "https://www.topcv.vn/tim-viec-lam-devops-sre-c10027",
        "page_param": "page",
    },
    "mobile": {
        "name": "Mobile Developer",
        "url": "https://www.topcv.vn/tim-viec-lam-mobile-c10018",
        "page_param": "page",
    },
    "qa": {
        "name": "QA/Testing",
        "url": "https://www.topcv.vn/tim-viec-lam-qa-c10424",
        "page_param": "page",
    },
    "data": {
        "name": "Data Engineer",
        "url": "https://www.topcv.vn/tim-viec-lam-data-engineer-c10016",
        "page_param": "page",
    },
}

# How many pages to scrape per category (TopCV typically has 10-20 pages)
MAX_PAGES_PER_CATEGORY = 20

# Also try the original IT Software category with more pages
# (current all_jobs came from c10026 with limited pages)
EXPAND_IT_SOFTWARE = {
    "name": "IT Software (expanded)",
    "url": "https://www.topcv.vn/tim-viec-lam-it-phan-mem-c10026",
    "page_param": "page",
    "start_page": 5,  # skip first 4 pages already crawled
    "max_pages": 15,   # scrape pages 5-20
}


def load_checkpoint():
    try:
        with open("expansion_checkpoint.json", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"done_urls": [], "job_details": {}, "pages_per_category": {}}


def save_checkpoint(data):
    with open("expansion_checkpoint.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def load_existing_urls():
    """Load URLs already in all_jobs.json."""
    try:
        with open("all_jobs.json", encoding="utf-8") as f:
            data = json.load(f)
        return {rec.get("url") for rec in data if rec.get("url")}
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def dedup_key(rec):
    """Create dedup key for a record."""
    company = (rec.get("ten_cong_ty") or "").strip().lower()
    title = (rec.get("ten_vi_tri") or "").strip().lower()
    desc = (rec.get("Mô tả công việc") or "")[:200].strip().lower()
    raw = f"{company}|{title}|{desc}".encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:16]


def fetch_list_page(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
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
    page.wait_for_timeout(2000)
    return page.content()


def extract_from_jsonld(html, url):
    """Extract from JSON-LD schema (same as crawl_jsonld.py)."""
    from bs4 import BeautifulSoup as BS
    soup = BS(html, "html.parser")

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                return _parse_jobposting(data, url)
        except Exception:
            continue
    return None


def _parse_jobposting(data, url):
    import re as re_module
    out = {"url": url}

    def norm(t):
        if not t:
            return None
        s = str(t).strip()
        return re_module.sub(r'\s+', ' ', s) or None

    # datePosted
    m = re_module.search(r'(\d{4})-(\d{2})-(\d{2})', data.get("datePosted", ""))
    out["posted_date"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None

    out["ten_vi_tri"] = norm(data.get("title"))
    out["employment_type"] = data.get("employmentType")

    # Salary
    bs = data.get("baseSalary", {})
    if isinstance(bs, str):
        bs = {}
    val_obj = bs.get("value", {})
    if isinstance(val_obj, dict):
        p25 = val_obj.get("minValue") or val_obj.get("value")
        p75 = val_obj.get("maxValue") or val_obj.get("value")
        unit = (val_obj.get("unitText") or "").upper()
        if p25:
            v = float(p25)
            if "YEAR" in unit:
                v /= 12
            out["salary_p25"] = int(v)
        if p75:
            v = float(p75)
            if "YEAR" in unit:
                v /= 12
            out["salary_p75"] = int(v)

    # Experience
    exp = data.get("experienceRequirements", {})
    if isinstance(exp, dict):
        months = exp.get("monthsOfExperience")
        if months:
            out["years_experience"] = round(int(months) / 12, 1)

    # Skills
    skills_str = data.get("skills", "")
    if skills_str:
        out["skills_required"] = [s.strip() for s in skills_str.split(",") if s.strip()] or None

    # Company
    org = data.get("hiringOrganization", {})
    if isinstance(org, dict):
        out["ten_cong_ty"] = norm(org.get("name"))
        out["company_logo_url"] = org.get("logo")

    # Location
    loc = data.get("jobLocation", {})
    if isinstance(loc, dict):
        addr = loc.get("address", {})
        if isinstance(addr, dict):
            out["city"] = norm(addr.get("addressLocality"))
            out["region"] = norm(addr.get("addressRegion"))

    out["industry"] = norm(data.get("industry"))

    # Description
    from bs4 import BeautifulSoup as BS
    desc_html = data.get("description", "")
    if desc_html:
        out["Mô tả công việc"] = norm(BS(desc_html, "html.parser").get_text(separator=" ", strip=True))

    benefits_html = data.get("jobBenefits", "")
    if benefits_html:
        out["Quyền lợi được hưởng"] = norm(BS(benefits_html, "html.parser").get_text(separator=" ", strip=True))

    # Job level inference
    title_lower = (out.get("ten_vi_tri") or "").lower()
    occ_cat = data.get("occupationalCategory", "") or ""
    text = f"{title_lower} {occ_cat}".lower()
    if re_module.search(r'\bintern\b|\bthực tập\b', text):
        out["job_level"] = "Intern"
    elif re_module.search(r'\bfresher\b', text):
        out["job_level"] = "Fresher"
    elif re_module.search(r'\bjunior\b|\bjr\.?\b', text):
        out["job_level"] = "Junior"
    elif re_module.search(r'\bsenior\b|\bsr\.?\b', text):
        out["job_level"] = "Senior"
    elif re_module.search(r'\blead\b|\btrưởng nhóm\b', text):
        out["job_level"] = "Lead"
    elif re_module.search(r'\b(manager|giám đốc)\b', text):
        out["job_level"] = "Manager"

    return out


def scrape_category(page, cat_id, cat_cfg, existing_urls, checkpoint, args):
    """Scrape one category."""
    name = cat_cfg["name"]
    base_url = cat_cfg["url"]
    page_param = cat_cfg.get("page_param", "page")
    start_page = cat_cfg.get("start_page", 1)
    max_pages = cat_cfg.get("max_pages", MAX_PAGES_PER_CATEGORY)

    if args.limit_pages:
        max_pages = min(max_pages, start_page + args.limit_pages - 1)

    done_urls = set(checkpoint.get("done_urls", []))
    job_details = checkpoint.get("job_details", {})

    new_urls_found = 0
    new_jobs_crawled = 0

    for page_num in range(start_page, max_pages + 1):
        list_url = f"{base_url}?{page_param}={page_num}" if page_num > 1 else base_url
        print(f"  [{name}] Page {page_num}/{max_pages}: {list_url}")

        try:
            html = fetch_list_page(page, list_url)
        except Exception as e:
            print(f"    ERROR fetching list: {e}")
            time.sleep(5)
            continue

        soup = BeautifulSoup(html, "html.parser")
        job_links = []
        for h3 in soup.find_all("h3", class_="title"):
            a = h3.find("a", href=True)
            if a:
                href = a["href"].split("?")[0]
                job_links.append(href)

        if not job_links:
            print(f"    No more jobs found — stopping at page {page_num}")
            break

        print(f"    Found {len(job_links)} job links")

        for link in job_links:
            if link in done_urls or link in existing_urls:
                continue

            try:
                html = fetch_detail_page(page, link)
                data = extract_from_jsonld(html, link)
                if data:
                    job_details[link] = data
                    done_urls.add(link)
                    new_jobs_crawled += 1
                    new_urls_found += 1

                    # Quick log
                    title = data.get("ten_vi_tri") or data.get("title") or "?"
                    company = data.get("ten_cong_ty") or "?"
                    print(f"    + {title[:40]} @ {company[:25]}")
                else:
                    # Still add URL even if no JSON-LD
                    done_urls.add(link)
                    job_details[link] = {"url": link, "error": "no_jsonld"}

                time.sleep(random.uniform(1.5, 3.5))

            except Exception as e:
                print(f"    ERROR: {link} — {e}")
                done_urls.add(link)
                job_details[link] = {"url": link, "error": str(e)}
                time.sleep(2)

        # Checkpoint every page
        checkpoint["done_urls"] = list(done_urls)
        checkpoint["job_details"] = job_details
        checkpoint["pages_per_category"] = checkpoint.get("pages_per_category", {})
        checkpoint["pages_per_category"][cat_id] = page_num
        save_checkpoint(checkpoint)

        total_so_far = len(job_details)
        print(f"    >> Total new jobs: {new_urls_found} | Total corpus: {total_so_far + 531}")
        time.sleep(random.uniform(1, 2))

    return new_jobs_crawled, done_urls, job_details


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--categories", nargs="+",
                        choices=list(CATEGORIES.keys()) + ["all"],
                        default=["all"],
                        help="Categories to scrape")
    parser.add_argument("--limit-pages", type=int, default=0,
                        help="Limit pages per category (0 = all)")
    parser.add_argument("--resume", action="store_true",
                        help="Resume from checkpoint")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # Load existing URLs (already in corpus)
    existing_urls = load_existing_urls()
    print(f"Existing corpus: {len(existing_urls)} URLs")

    # Load checkpoint
    checkpoint = {}
    if args.resume:
        checkpoint = load_checkpoint()
        print(f"Resuming: {len(checkpoint.get('done_urls', []))} URLs already processed")

    # Determine categories
    cats_to_scrape = []
    if "all" in args.categories:
        cats_to_scrape = list(CATEGORIES.items())
        cats_to_scrape.append(("it_software_expanded", EXPAND_IT_SOFTWARE))
    else:
        cats_to_scrape = [(k, v) for k, v in CATEGORIES.items() if k in args.categories]

    if args.dry_run:
        print("Dry run — would scrape:")
        for cat_id, cfg in cats_to_scrape:
            print(f"  {cfg['name']}: {cfg['url']}")
        return

    browser_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--no-sandbox",
    ]

    all_new_jobs = {}
    all_done_urls = set(checkpoint.get("done_urls", []))

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            ".chrome_profile",
            headless=False,
            channel="chrome",
            viewport={"width": 1280, "height": 800},
            locale="vi-VN",
            args=browser_args,
        )
        page = ctx.new_page()

        for cat_id, cat_cfg in cats_to_scrape:
            name = cat_cfg["name"]
            print(f"\n{'='*60}")
            print(f"Scraping: {name}")
            print(f"{'='*60}")

            new_count, done, details = scrape_category(
                page, cat_id, cat_cfg, existing_urls, checkpoint, args
            )

            all_done_urls.update(done)
            all_new_jobs.update(details)

            print(f"\n  {name}: +{new_count} new jobs")

        ctx.close()

    # Final checkpoint
    checkpoint["done_urls"] = list(all_done_urls)
    checkpoint["job_details"] = all_new_jobs
    save_checkpoint(checkpoint)

    # Save new jobs
    new_records = [v for v in all_new_jobs.values() if "error" not in v and v.get("ten_vi_tri")]
    if new_records:
        save_path = "expansion_new_jobs.json"
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(new_records, f, indent=2, ensure_ascii=False)
        print(f"\nSaved {len(new_records)} new job records to {save_path}")

    total_corpus = len(existing_urls) + len(new_records)
    target = 2000
    print(f"\n{'='*60}")
    print(f"Expansion summary:")
    print(f"  Existing corpus: {len(existing_urls)}")
    print(f"  New jobs found: {len(new_records)}")
    print(f"  Total corpus: {total_corpus} / {target}")
    if total_corpus < target:
        print(f"  STILL NEED: {target - total_corpus} more jobs")
    else:
        print(f"  TARGET REACHED!")


if __name__ == "__main__":
    main()
