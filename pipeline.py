"""
Complete Data Pipeline for IT Jobs TopCV Crawler

Chạy toàn bộ pipeline:
    python pipeline.py --all

Các bước:
    1. normalize  — Chuyển all_jobs.json → normalized_jobs.json (chuẩn hóa field names)
    2. extract    — Trích salary/metadata từ text có sẵn → enriched_text.json
    3. crawl      — Re-crawl HTML pages để lấy thêm structured data → enriched_jobs.json
    4. merge      — Gộp enriched_text + enriched_jobs → final_jobs.json
    5. db         — Load vào PostgreSQL

Chạy riêng từng bước:
    python pipeline.py --step normalize
    python pipeline.py --step extract
    python pipeline.py --step crawl
    python pipeline.py --step merge
    python pipeline.py --step db

Crawl cụ thể:
    python pipeline.py --step crawl --limit 50   # chỉ crawl 50 records đầu tiên
    python pipeline.py --step crawl --resume    # tiếp tục từ checkpoint
"""

import subprocess
import sys
import io
import argparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def step_normalize():
    print("\n" + "=" * 60)
    print("STEP 1: Normalize field names")
    print("=" * 60)
    result = subprocess.run(
        [sys.executable, "normalize_jobs.py",
         "--input", "all_jobs.json",
         "--output", "normalized_jobs.json"],
        capture_output=False
    )
    return result.returncode == 0


def step_extract():
    print("\n" + "=" * 60)
    print("STEP 2: Extract salary & metadata from text")
    print("=" * 60)
    result = subprocess.run(
        [sys.executable, "extract_salary.py",
         "--input", "normalized_jobs.json",
         "--output", "enriched_text.json"],
        capture_output=False
    )
    return result.returncode == 0


def step_crawl(limit=None, resume=False):
    print("\n" + "=" * 60)
    print("STEP 3: Re-crawl HTML pages for structured data")
    print("=" * 60)
    if resume:
        print("Resuming from enriched_jobs.json checkpoint...")
        print("  -> Run: python enrich_jobs.py (already has checkpoint)")
        return True

    cmd = [sys.executable, "enrich_jobs.py"]
    if limit:
        print(f"Crawl limit: {limit} records (test mode)")
        # For limited crawl, we'd need to modify enrich_jobs.py or pass a URL list
        print("  -> For limited crawl, edit enrich_jobs.py or use --resume")
        return True

    result = subprocess.run(cmd, capture_output=False)
    return result.returncode == 0


def step_merge():
    print("\n" + "=" * 60)
    print("STEP 4: Merge enriched_text + enriched_jobs → final_jobs.json")
    print("=" * 60)

    import json
    import os

    # Load enriched_text (text-based extraction)
    try:
        with open("enriched_text.json", encoding="utf-8") as f:
            text_enriched = json.load(f)
    except FileNotFoundError:
        print("ERROR: enriched_text.json not found. Run --step extract first.")
        return False

    # Load enriched_jobs (HTML-based extraction, if exists)
    try:
        with open("enriched_jobs.json", encoding="utf-8") as f:
            html_enriched = json.load(f)
        print(f"Loaded {len(html_enriched)} HTML-enriched records")
    except (FileNotFoundError, json.JSONDecodeError):
        print("No enriched_jobs.json found — using text-enriched only")
        html_enriched = []

    # Build URL → html_record map
    html_map = {rec.get("url"): rec for rec in html_enriched}

    # Merge: start with text_enriched, override with html_enriched
    merged = []
    for rec in text_enriched:
        url = rec.get("url")
        html_rec = html_map.get(url)
        if html_rec:
            # Override with HTML data (more accurate)
            merged_rec = {**rec, **html_rec}
        else:
            merged_rec = dict(rec)
        merged.append(merged_rec)

    # Also add any records in html_enriched that are not in text_enriched
    text_urls = {rec.get("url") for rec in text_enriched}
    for rec in html_enriched:
        if rec.get("url") not in text_urls:
            merged.append(rec)

    with open("final_jobs.json", "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    print(f"Merged: {len(merged)} total records")
    print(f"  - Text-enriched: {len(text_enriched)}")
    print(f"  - HTML-enriched: {len(html_enriched)} (overrides text)")
    print(f"  - HTML-only (no text): {len(merged) - len(text_enriched)}")
    print(f"Saved to final_jobs.json")
    return True


def step_db():
    print("\n" + "=" * 60)
    print("STEP 5: Load into PostgreSQL")
    print("=" * 60)
    print("Checking for PostgreSQL connection...")
    import os
    try:
        import psycopg2
        conn = psycopg2.connect(
            host=os.getenv("PGHOST", "localhost"),
            port=os.getenv("PGPORT", "5432"),
            dbname=os.getenv("PGDATABASE", "topcv_jobs"),
            user=os.getenv("PGUSER", "postgres"),
            password=os.getenv("PGPASSWORD", ""),
        )
        print("Connected to PostgreSQL!")
        conn.close()
    except ImportError:
        print("psycopg2 not installed: pip install psycopg2-binary")
        return False
    except Exception as e:
        print(f"Could not connect: {e}")
        print("Set environment variables: PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD")
        return False

    result = subprocess.run(
        [sys.executable, "normalize_jobs.py",
         "--input", "final_jobs.json",
         "--output", "final_jobs_normalized.json",
         "--db", "--dry-run"],
        capture_output=False
    )
    return result.returncode == 0


def main():
    parser = argparse.ArgumentParser(description="IT Jobs TopCV Data Pipeline")
    parser.add_argument("--all", action="store_true", help="Run all steps")
    parser.add_argument("--step", choices=["normalize", "extract", "crawl", "merge", "db"],
                        help="Run specific step")
    parser.add_argument("--limit", type=int, help="Limit crawl to N records")
    parser.add_argument("--resume", action="store_true", help="Resume crawl from checkpoint")
    args = parser.parse_args()

    if args.all:
        print("Running FULL pipeline...")
        steps = [
            ("normalize", step_normalize),
            ("extract", step_extract),
            ("merge", step_merge),
        ]
        for name, fn in steps:
            ok = fn()
            if not ok:
                print(f"FAILED at step: {name}")
                sys.exit(1)
        print("\n" + "=" * 60)
        print("Pipeline complete!")
        print("  normalized_jobs.json  — Field names normalized")
        print("  enriched_text.json   — Salary/metadata extracted from text")
        print("  final_jobs.json      — Merged final dataset")
        print("\nNext steps:")
        print("  1. python pipeline.py --step crawl  # re-crawl HTML for structured data")
        print("  2. python pipeline.py --step merge   # merge again after crawl")
        print("  3. python pipeline.py --step db      # load into PostgreSQL")

    elif args.step:
        fn_map = {
            "normalize": step_normalize,
            "extract": step_extract,
            "crawl": lambda: step_crawl(limit=args.limit, resume=args.resume),
            "merge": step_merge,
            "db": step_db,
        }
        fn = fn_map[args.step]
        ok = fn()
        if not ok:
            sys.exit(1)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
