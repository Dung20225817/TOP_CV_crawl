"""
Crawl TopCV detail pages and extract full job data from JSON-LD Schema.org.
Extracts: posted_date, salary (p25/p75), employmentType, skills, industry,
          experience (months), jobLocation, company info, benefits, etc.

This is a targeted, fast scraper — only fetches the JSON-LD data, not full HTML parsing.
Rate limit: 1 request every 2 seconds to be respectful.

Usage:
    python crawl_jsonld.py                    # crawl all 531 URLs
    python crawl_jsonld.py --limit 50         # test with first 50
    python crawl_jsonld.py --resume            # resume from checkpoint
    python crawl_jsonld.py --dry-run          # show what would be crawled
"""

import json
import re
import sys
import io
import time
import random
import hashlib
import argparse
from datetime import datetime, date, timedelta
from typing import Optional, Any

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def norm(text: Any) -> Optional[str]:
    if not text:
        return None
    s = str(text).strip()
    s = re.sub(r'\s+', ' ', s)
    return s if s else None


def parse_iso_date(text: str) -> Optional[str]:
    """Parse ISO date string to YYYY-MM-DD."""
    if not text:
        return None
    m = re.search(r'(\d{4})-(\d{2})-(\d{2})', text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def parse_salary_from_schema(base_salary: Any) -> tuple[Optional[int], Optional[int]]:
    """Parse baseSalary from JSON-LD MonetaryAmount to (p25, p75) in VND."""
    if not base_salary:
        return None, None

    try:
        if isinstance(base_salary, str):
            data = json.loads(base_salary)
        else:
            data = base_salary

        if not isinstance(data, dict):
            return None, None

        val_obj = data.get("value", {})
        if isinstance(val_obj, str):
            # "Thoả thuận" or similar
            return None, None

        if not isinstance(val_obj, dict):
            return None, None

        # Get min/max values
        min_val = val_obj.get("minValue") or val_obj.get("value") or val_obj.get("maxValue")
        max_val = val_obj.get("maxValue") or val_obj.get("value") or val_obj.get("minValue")

        if min_val is None and max_val is None:
            return None, None

        def to_vnd(v):
            if v is None:
                return None
            v = float(v)
            # Detect unit
            unit = (val_obj.get("unitText") or "").upper()
            if "YEAR" in unit:
                v = v / 12  # annual → monthly
            elif "HOUR" in unit:
                v = v * 160  # hourly → monthly (160h/month)
            return int(v)

        return to_vnd(min_val), to_vnd(max_val)
    except Exception:
        return None, None


def parse_experience_months(exp: Any) -> Optional[int]:
    """Parse experienceRequirements to months."""
    if not exp:
        return None
    try:
        if isinstance(exp, str):
            data = json.loads(exp)
        else:
            data = exp
        if isinstance(data, dict):
            months = data.get("monthsOfExperience")
            if months is not None:
                return int(months)
    except Exception:
        pass
    return None


def parse_job_location(loc: Any) -> Optional[dict]:
    """Parse jobLocation from JSON-LD."""
    if not loc:
        return None
    try:
        if isinstance(loc, str):
            data = json.loads(loc)
        else:
            data = loc
        if not isinstance(data, dict):
            return None
        addr = data.get("address", {})
        if isinstance(addr, str):
            addr = {"addressLocality": addr}
        return {
            "region": addr.get("addressRegion"),
            "city": addr.get("addressLocality"),
            "street": addr.get("streetAddress"),
            "postalCode": addr.get("postalCode"),
            "country": addr.get("addressCountry"),
        }
    except Exception:
        return None


def parse_company(org: Any) -> Optional[dict]:
    """Parse hiringOrganization from JSON-LD."""
    if not org:
        return None
    try:
        if isinstance(org, str):
            data = json.loads(org)
        else:
            data = org
        if not isinstance(data, dict):
            return None
        return {
            "name": data.get("name"),
            "same_as": data.get("sameAs"),
            "logo_url": data.get("logo"),
        }
    except Exception:
        return None


def parse_employment_type(et: str) -> Optional[str]:
    """Normalize employmentType."""
    if not et:
        return None
    mapping = {
        "FULL_TIME": "Full-time",
        "PART_TIME": "Part-time",
        "CONTRACTOR": "Contract",
        "TEMPORARY": "Temporary",
        "INTERN": "Intern",
        "PER_DIEM": "Per diem",
        "VOLUNTEER": "Volunteer",
        "OTHER": "Other",
    }
    return mapping.get(et, et)


def parse_skills(skills_str: str) -> Optional[list]:
    """Parse comma-separated skills string."""
    if not skills_str:
        return None
    skills = [s.strip() for s in skills_str.split(",") if s.strip()]
    return skills if skills else None


def infer_job_level(title: str, occ_cat: str) -> Optional[str]:
    """Infer job level from title or occupationalCategory."""
    text = f"{title} {occ_cat}".lower()
    if re.search(r'\bintern\b|\bthực tập\b|\btrainee\b', text):
        return 'Intern'
    if re.search(r'\bfresher\b', text):
        return 'Fresher'
    if re.search(r'\bjunior\b|\bjr\.?\b', text):
        return 'Junior'
    if re.search(r'\b(mid[- ]?level|trung cấp)\b', text):
        return 'Mid-Level'
    if re.search(r'\bsenior\b|\bsr\.?\b|\bcao cấp\b', text):
        return 'Senior'
    if re.search(r'\blead\b|\btrưởng nhóm\b', text):
        return 'Lead'
    if re.search(r'\b(manager|giám đốc|director)\b', text):
        return 'Manager'
    return None


# ──────────────────────────────────────────────
# JSON-LD Extractor
# ──────────────────────────────────────────────

def extract_from_jsonld(html: str, url: str) -> Optional[dict]:
    """Extract all fields from JSON-LD Schema.org JobPosting in the HTML."""
    soup = BeautifulSoup(html, "html.parser")

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
            if not isinstance(data, dict):
                continue
            if data.get("@type") == "JobPosting":
                return _parse_jobposting(data, url)
        except Exception:
            continue

    return None


def _parse_jobposting(data: dict, url: str) -> dict:
    """Parse a JSON-LD JobPosting dict into our schema."""
    out = {"url": url}

    # Core fields
    out["posted_date"] = parse_iso_date(data.get("datePosted", ""))
    out["title"] = norm(data.get("title"))
    out["valid_through"] = parse_iso_date(data.get("validThrough", ""))
    out["employment_type"] = parse_employment_type(data.get("employmentType", ""))
    out["industry"] = norm(data.get("industry"))

    # Salary
    p25, p75 = parse_salary_from_schema(data.get("baseSalary"))
    out["salary_p25"] = p25
    out["salary_p75"] = p75

    # Experience (months)
    months = parse_experience_months(data.get("experienceRequirements"))
    if months:
        out["years_experience"] = round(months / 12, 1)

    # Skills
    out["skills"] = parse_skills(data.get("skills", ""))

    # Company
    company = parse_company(data.get("hiringOrganization"))
    if company:
        out["company_name"] = company.get("name")
        out["company_logo_url"] = company.get("logo_url")
        out["company_profile_url"] = company.get("same_as")

    # Location
    loc = parse_job_location(data.get("jobLocation"))
    if loc:
        out["city"] = loc.get("city")
        out["region"] = loc.get("region")
        out["street_address"] = loc.get("street")

    # Description & benefits (HTML)
    desc_html = data.get("description", "")
    out["description"] = norm(BeautifulSoup(desc_html, "html.parser").get_text(separator=" ", strip=True)) if desc_html else None

    benefits_html = data.get("jobBenefits", "")
    out["benefits"] = norm(BeautifulSoup(benefits_html, "html.parser").get_text(separator=" ", strip=True)) if benefits_html else None

    # Job level inference
    occ_cat = data.get("occupationalCategory", "")
    out["job_level"] = infer_job_level(out.get("title", ""), occ_cat)

    out["occupational_category"] = occ_cat
    out["total_openings"] = data.get("totalJobOpenings")

    return out


# ──────────────────────────────────────────────
# Browser Fetch
# ──────────────────────────────────────────────

def fetch_page(page, url: str) -> str:
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    try:
        page.wait_for_selector("span.company-name", timeout=20000)
    except Exception:
        page.wait_for_timeout(5000)
    page.wait_for_timeout(1000)
    return page.content()


# ──────────────────────────────────────────────
# Main Crawl Logic
# ──────────────────────────────────────────────

def load_urls_from_all_jobs() -> list[str]:
    with open("all_jobs.json", encoding="utf-8") as f:
        data = json.load(f)
    return [rec["url"] for rec in data if rec.get("url")]


def load_checkpoint() -> dict:
    try:
        with open("crawl_checkpoint.json", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_checkpoint(results: dict):
    with open("crawl_checkpoint.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="Crawl JSON-LD data from TopCV job pages")
    parser.add_argument("--limit", type=int, default=0,
                        help="Limit number of URLs to crawl (0 = all)")
    parser.add_argument("--resume", action="store_true",
                        help="Resume from checkpoint")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show URLs without crawling")
    parser.add_argument("--batch-size", type=int, default=50,
                        help="Checkpoint every N records")
    args = parser.parse_args()

    # Load URLs
    all_urls = load_urls_from_all_jobs()
    total = len(all_urls)
    print(f"Loaded {total} URLs from all_jobs.json")

    # Load checkpoint
    checkpoint = {}
    if args.resume:
        checkpoint = load_checkpoint()
        done_urls = set(checkpoint.keys())
        all_urls = [u for u in all_urls if u not in done_urls]
        print(f"Resume: {len(done_urls)} already done, {len(all_urls)} remaining")

    if args.limit > 0:
        all_urls = all_urls[:args.limit]

    if args.dry_run:
        print(f"Dry run — would crawl {len(all_urls)} URLs:")
        for u in all_urls[:10]:
            print(f"  {u}")
        if len(all_urls) > 10:
            print(f"  ... and {len(all_urls)-10} more")
        return

    if not all_urls:
        print("Nothing to crawl!")
        return

    results = checkpoint
    errors = []
    browser_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--no-sandbox",
    ]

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

        for i, url in enumerate(all_urls, 1):
            print(f"[{i}/{len(all_urls)}] ", end="", flush=True)

            try:
                html = fetch_page(page, url)
                data = extract_from_jsonld(html, url)

                if data is None:
                    errors.append({"url": url, "error": "No JSON-LD JobPosting found"})
                    print(f"NO DATA: {url}")
                    results[url] = {"url": url, "error": "no_jsonld"}
                else:
                    results[url] = data
                    pd = data.get("posted_date") or "?"
                    lvl = data.get("job_level") or "?"
                    et = data.get("employment_type") or "?"
                    skills_n = len(data.get("skills") or [])
                    sal = f"{data.get('salary_p25','?')}-{data.get('salary_p75','?')}" if data.get("salary_p25") else "?"
                    city = data.get("city") or "?"
                    print(f"{url[:55]:<55} | posted={pd} | level={lvl:<10} | type={et:<12} | sal={sal:<20} | city={city:<15} | skills={skills_n}")

            except Exception as e:
                errors.append({"url": url, "error": str(e)})
                print(f"ERROR: {url} — {e}")
                results[url] = {"url": url, "error": str(e)}

            # Checkpoint
            if i % args.batch_size == 0:
                save_checkpoint(results)
                print(f"  >> Checkpoint saved ({i}/{len(all_urls)})")

            # Respectful delay
            time.sleep(random.uniform(1.5, 3.5))

        ctx.close()

    # Final save
    save_checkpoint(results)
    print(f"\n{'='*60}")
    print(f"Crawl complete! {len(results)} total, {len(errors)} errors")
    print(f"Results saved to crawl_checkpoint.json")

    # Summary
    success = {k: v for k, v in results.items() if "error" not in v}
    print(f"\nSuccess: {len(success)} / {len(results)}")

    # Stats
    posted_dates = sum(1 for v in success.values() if v.get("posted_date"))
    salary_found = sum(1 for v in success.values() if v.get("salary_p25"))
    skills_found = sum(1 for v in success.values() if v.get("skills"))
    level_found = sum(1 for v in success.values() if v.get("job_level"))
    employment_found = sum(1 for v in success.values() if v.get("employment_type"))
    city_found = sum(1 for v in success.values() if v.get("city"))
    industry_found = sum(1 for v in success.values() if v.get("industry"))

    n = len(success)
    print(f"\n{'Field':<25} {'Found':>6} {'%':>7}")
    print("-" * 40)
    for field, count in [
        ("posted_date", posted_dates),
        ("salary (p25/p75)", salary_found),
        ("skills", skills_found),
        ("job_level", level_found),
        ("employment_type", employment_found),
        ("city/location", city_found),
        ("industry", industry_found),
    ]:
        pct = count / n * 100 if n else 0
        print(f"{field:<25} {count:>6} {pct:>6.1f}%")

    if errors:
        with open("crawl_errors.json", "w", encoding="utf-8") as f:
            json.dump(errors, f, indent=2, ensure_ascii=False)
        print(f"\nErrors saved to crawl_errors.json")


if __name__ == "__main__":
    main()
