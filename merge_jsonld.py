"""
Merge crawled JSON-LD data into all_jobs.json.

Usage:
    python merge_jsonld.py                    # standard merge
    python merge_jsonld.py --dry-run           # show what would change
    python merge_jsonld.py --output all_jobs_v2.json  # custom output
"""

import json
import sys
import io
import argparse
import hashlib
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def make_dedup_key(rec):
    """Create a deduplication key from company + title + description[:200]."""
    company = (rec.get("ten_cong_ty") or rec.get("company_name") or "").strip().lower()
    title = (rec.get("ten_vi_tri") or rec.get("position_title") or rec.get("title") or "").strip().lower()
    desc = (rec.get("Mô tả công việc") or rec.get("description") or "")[:200].strip().lower()
    raw = f"{company}|{title}|{desc}".encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:16]


def merge_records(all_jobs, jsonld_data):
    """Merge JSON-LD extracted fields into all_jobs records."""
    updated = 0
    skipped = 0

    for rec in all_jobs:
        url = rec.get("url")
        crawled = jsonld_data.get(url, {})

        if crawled.get("error"):
            skipped += 1
            continue

        # Merge new fields from JSON-LD
        changes = []

        # posted_date (KEY FIELD - was 0/531, now fill from JSON-LD)
        if crawled.get("posted_date") and not rec.get("posted_date"):
            rec["posted_date"] = crawled["posted_date"]
            changes.append("posted_date")

        # salary (parse from p25/p75)
        if crawled.get("salary_p25") and not rec.get("salary_p25"):
            rec["salary_p25"] = crawled["salary_p25"]
            changes.append("salary_p25")
        if crawled.get("salary_p75") and not rec.get("salary_p75"):
            rec["salary_p75"] = crawled["salary_p75"]
            changes.append("salary_p75")

        # job_level (infer from title/OccupationalCategory)
        if crawled.get("job_level") and not rec.get("job_level"):
            rec["job_level"] = crawled["job_level"]
            changes.append("job_level")

        # employment_type
        if crawled.get("employment_type") and not rec.get("employment_type"):
            rec["employment_type"] = crawled["employment_type"]
            changes.append("employment_type")

        # years_experience
        if crawled.get("years_experience") and not rec.get("years_experience"):
            rec["years_experience"] = crawled["years_experience"]
            changes.append("years_experience")

        # skills (from JSON-LD skills field)
        if crawled.get("skills") and not rec.get("skills_required"):
            rec["skills_required"] = crawled["skills"]
            changes.append("skills_required")

        # industry
        if crawled.get("industry") and not rec.get("industry"):
            rec["industry"] = crawled["industry"]
            changes.append("industry")

        # city / region (from jobLocation)
        if crawled.get("city") and not rec.get("city"):
            rec["city"] = crawled["city"]
            changes.append("city")
        if crawled.get("region") and not rec.get("region"):
            rec["region"] = crawled["region"]
            changes.append("region")

        # company fields
        if crawled.get("company_name") and not rec.get("ten_cong_ty"):
            rec["ten_cong_ty"] = crawled["company_name"]
        if crawled.get("company_logo_url") and not rec.get("company_logo_url"):
            rec["company_logo_url"] = crawled["company_logo_url"]

        # description (if not already set)
        if crawled.get("description") and not rec.get("Mô tả công việc"):
            rec["Mô tả công việc"] = crawled["description"]
            changes.append("description")

        # benefits (if not already set)
        if crawled.get("benefits") and not rec.get("Quyền lợi") and not rec.get("Quyền lợi được hưởng"):
            rec["Quyền lợi"] = crawled["benefits"]
            changes.append("benefits")

        if changes:
            rec["_merged_fields"] = changes
            updated += 1
        else:
            skipped += 1

    return updated, skipped


def deduplicate(records):
    """Remove duplicate records based on hash(company+title+description[:200])."""
    seen_keys = set()
    unique = []
    dup_count = 0

    for rec in records:
        key = make_dedup_key(rec)
        if key not in seen_keys:
            seen_keys.add(key)
            unique.append(rec)
        else:
            dup_count += 1

    return unique, dup_count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", default="all_jobs.json")
    parser.add_argument("--crawled", default="crawl_checkpoint.json")
    parser.add_argument("--output", default="all_jobs_v2.json")
    parser.add_argument("--dedup", action="store_true",
                        help="Remove duplicate records before saving")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    print("Loading all_jobs.json...")
    all_jobs = load_json(args.jobs)
    print(f"  Loaded {len(all_jobs)} records")

    print(f"Loading crawled JSON-LD data...")
    try:
        crawled_data = load_json(args.crawled)
        success = {k: v for k, v in crawled_data.items() if "error" not in v}
        print(f"  Loaded {len(crawled_data)} crawled records, {len(success)} successful")
    except (FileNotFoundError, json.JSONDecodeError):
        print(f"  WARNING: {args.crawled} not found — skipping JSON-LD merge")
        crawled_data = {}
        success = {}

    # Check current coverage
    print(f"\n--- BEFORE MERGE coverage ---")
    n = len(all_jobs)
    for field in ["posted_date", "salary_p25", "job_level", "employment_type",
                  "skills_required", "city", "industry"]:
        count = sum(1 for r in all_jobs if r.get(field))
        pct = count / n * 100 if n else 0
        print(f"  {field:<25} {count:>5}/{n} ({pct:5.1f}%)")

    print(f"\nMerging JSON-LD data...")
    updated, skipped = merge_records(all_jobs, success)
    print(f"  Updated: {updated} records")
    print(f"  No changes: {skipped} records")

    # Deduplicate
    if args.dedup:
        print(f"\nDeduplicating...")
        unique, dup_count = deduplicate(all_jobs)
        print(f"  Removed {dup_count} duplicates → {len(unique)} unique records")
        all_jobs = unique

    # Check after coverage
    print(f"\n--- AFTER MERGE coverage ---")
    n = len(all_jobs)
    for field in ["posted_date", "salary_p25", "salary_p75", "job_level",
                  "employment_type", "skills_required", "city", "industry"]:
        count = sum(1 for r in all_jobs if r.get(field))
        pct = count / n * 100 if n else 0
        print(f"  {field:<25} {count:>5}/{n} ({pct:5.1f}%)")

    # Summary of merged fields
    merged_counts = {}
    for rec in all_jobs:
        for f in (rec.get("_merged_fields") or []):
            merged_counts[f] = merged_counts.get(f, 0) + 1
    if merged_counts:
        print(f"\nMerged fields summary:")
        for f, c in sorted(merged_counts.items(), key=lambda x: -x[1]):
            print(f"  {f:<30} +{c}")

    if not args.dry_run:
        save_json(all_jobs, args.output)
        print(f"\nSaved to {args.output}")
    else:
        print(f"\nDry run — not saving")

    # Show sample records with posted_date
    with_date = [r for r in all_jobs if r.get("posted_date")]
    if with_date:
        print(f"\nSample records with posted_date ({len(with_date)} total):")
        for rec in with_date[:5]:
            print(f"  {rec.get('posted_date')} | {rec.get('ten_vi_tri','')[:40]} | {rec.get('ten_cong_ty','')[:30]}")


if __name__ == "__main__":
    main()
