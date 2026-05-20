"""
Data Normalization Pipeline
Chuyển đổi all_jobs.json / enriched_jobs.json sang schema mới,
chuẩn hóa field names, và load vào database.

Sử dụng:
    python normalize_jobs.py [--input INPUT] [--output OUTPUT] [--db] [--dry-run]

Fields được chuẩn hóa:
    ten_vi_tri           → position_title
    ten_cong_ty          → company_name
    Mô tả công việc     → description
    Yêu cầu ứng viên    → requirements
    Quyền lợi / Quyền lợi được hưởng → benefits
    Thời gian làm việc  → work_hours
    Địa điểm…            → location
    salary (mới)         → salary
    salary_p25 (mới)     → salary_p25
    salary_p75 (mới)     → salary_p75
    posted_date (mới)    → posted_date
    job_level (mới)      → job_level
    job_type (mới)       → job_type
    years_experience (mới) → years_experience
    skills_required (mới) → skills_required
    education_level (mới) → education_level
    languages_required (mới) → languages_required
    remote_policy (mới)  → remote_policy
    application_url (mới) → application_url
    logo_url (mới)       → logo_url
    company_industry (mới) → company_industry
    company_size (mới)   → company_size
    company_address (mới) → company_address
    hiring_post_url (mới) → hiring_post_url
    job_source_platform (mới) → job_source_platform
    updated_at (mới)     → updated_at
    acquired_at (mới)    → acquired_at
    Các trường hệ thống: job_id, created_at
"""

import json
import re
import sys
import io
import argparse
import logging
from datetime import datetime, date
from typing import Optional, Any

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s")
log = logging.getLogger("normalize")


# ──────────────────────────────────────────────
# Field mapping: old_name → new_name
# ──────────────────────────────────────────────

OLD_TO_NEW = {
    "ten_vi_tri": "position_title",
    "ten_cong_ty": "company_name",
    "Mô tả công việc": "description",
    "Yêu cầu ứng viên": "requirements",
    "Quyền lợi": "benefits",
    "Quyền lợi được hưởng": "benefits",
    "Thời gian làm việc": "work_hours",
    "Địa điểm làm việc": "location",
    "Địa điểm làm việc(đã được cập nhật theo Danh mục Hành chính mới - thêm quận/huyện cũ tương ứng để dễ dàng tra cứu)": "location",
    "Cách thức ứng tuyển": "application_instruction",
    "Tóm tắt": "summary",
    "Thông tin": "thong_tin",
    # New fields (already in new format)
    "url": "url",
    "salary": "salary",
    "salary_p25": "salary_p25",
    "salary_p75": "salary_p75",
    "posted_date": "posted_date",
    "job_level": "job_level",
    "job_type": "job_type",
    "years_experience": "years_experience",
    "skills_required": "skills_required",
    "education_level": "education_level",
    "languages_required": "languages_required",
    "remote_policy": "remote_policy",
    "application_url": "application_url",
    "logo_url": "logo_url",
    "company_industry": "company_industry",
    "company_size": "company_size",
    "company_address": "company_address",
    "hiring_post_url": "hiring_post_url",
    "job_source_platform": "job_source_platform",
    "updated_at": "updated_at",
    "acquired_at": "acquired_at",
    "job_id": "job_id",
    "created_at": "created_at",
}


# ──────────────────────────────────────────────
# Normalization helpers
# ──────────────────────────────────────────────

def norm(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    return re.sub(r'\s+', ' ', str(text).strip())


def parse_date(text: Optional[str]) -> Optional[str]:
    """Parse various date formats to ISO YYYY-MM-DD."""
    if not text:
        return None
    text = str(text).strip()

    # Already ISO
    if re.match(r'^\d{4}-\d{2}-\d{2}$', text):
        return text

    # dd/mm/yyyy
    m = re.search(r'(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})', text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            pass

    # dd/mm/yy
    m2 = re.search(r'(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2})', text)
    if m2:
        d, mo, y = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        y = 2000 + y if y < 100 else y
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            pass

    # "dd tháng mm, yyyy"
    months = {
        'một': 1, 'một': 1, 'hai': 2, 'ba': 3, 'bốn': 4, 'năm': 5,
        'sáu': 6, 'bảy': 7, 'tám': 8, 'chín': 9, 'mười': 10,
        'mười một': 11, 'mười hai': 12,
        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
        'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12,
    }
    m3 = re.search(r'(\d{1,2})\s*tháng\s*(\w+),?\s*(\d{4})', text.lower())
    if m3:
        d = int(m3.group(1))
        mo_str = m3.group(2)
        y = int(m3.group(3))
        mo = months.get(mo_str)
        if mo:
            try:
                return date(y, mo, d).isoformat()
            except ValueError:
                pass

    return None


def parse_salary_numeric(text: Optional[str]) -> tuple[Optional[int], Optional[int]]:
    """Parse salary string to (p25, p75) in VND."""
    if not text:
        return None, None
    cleaned = str(text).replace('.', '').replace(',', '').lower()

    m = re.search(r'(\d+(?:[.,]\d+)?)\s*[-–—to]+\s*(\d+(?:[.,]\d+)?)', cleaned)
    if m:
        low = float(m.group(1).replace(',', ''))
        high = float(m.group(2).replace(',', ''))
        if any(u in cleaned for u in ['triệu', 'million', 'trieu']):
            low, high = int(low * 1_000_000), int(high * 1_000_000)
        elif any(u in cleaned for u in ['nghìn', 'k']):
            low, high = int(low * 1_000), int(high * 1_000)
        else:
            low, high = int(low), int(high)
        return low, high

    m2 = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:triệu|million|trieu)', cleaned)
    if m2:
        val = float(m2.group(1).replace(',', '')) * 1_000_000
        return int(val), int(val)

    return None, None


def clean_list_field(value: Any) -> Optional[list]:
    """Normalize a list field (skills, languages) from various input formats."""
    if value is None:
        return None
    if isinstance(value, list):
        cleaned = [norm(v) for v in value if v]
        return cleaned if cleaned else None
    if isinstance(value, str):
        # Comma or newline separated
        items = re.split(r'[,;\n]', value)
        cleaned = [norm(i) for i in items if norm(i)]
        return cleaned if cleaned else None
    return None


# ──────────────────────────────────────────────
# Record normalizer
# ──────────────────────────────────────────────

def normalize_record(raw: dict) -> dict:
    """
    Chuyển đổi một bản ghi từ schema cũ (all_jobs.json) sang schema mới.
    - Đổi tên trường từ tiếng Việt sang tiếng Anh chuẩn
    - Chuẩn hóa giá trị: trim, collapse spaces
    - Parse date, salary
    - Giữ nguyên các trường mới đã có từ enriched_jobs.json
    """
    out = {}

    for old_key, value in raw.items():
        if value is None:
            continue

        new_key = OLD_TO_NEW.get(old_key, old_key)

        # Skip system-only old fields
        if old_key == "Thông tin":
            # Merge into description or skip
            out["thong_tin"] = norm(value)
            continue

        # Normalize string fields
        if isinstance(value, str):
            value = norm(value)
            if not value:
                continue

        # Field-specific normalization
        if new_key in ("position_title", "company_name", "description",
                        "requirements", "benefits", "work_hours", "location",
                        "application_instruction", "summary", "salary",
                        "application_url", "logo_url", "company_industry",
                        "company_size", "company_address", "hiring_post_url",
                        "job_source_platform"):
            out[new_key] = value

        elif new_key == "posted_date":
            parsed = parse_date(value)
            if parsed:
                out["posted_date"] = parsed

        elif new_key in ("salary_p25", "salary_p75"):
            # Already parsed as int in enriched; skip
            if isinstance(value, int):
                out[new_key] = value

        elif new_key == "skills_required":
            out["skills_required"] = clean_list_field(value)

        elif new_key == "languages_required":
            out["languages_required"] = clean_list_field(value)

        elif new_key in ("years_experience", "job_id"):
            if isinstance(value, int):
                out[new_key] = value
            elif isinstance(value, str) and value.isdigit():
                out[new_key] = int(value)

        elif new_key in ("job_level", "job_type", "education_level",
                          "remote_policy"):
            out[new_key] = value

        elif new_key in ("updated_at", "acquired_at", "created_at"):
            if isinstance(value, str) and value:
                out[new_key] = value
            elif isinstance(value, datetime):
                out[new_key] = value.isoformat()

        else:
            # Pass through unknown fields
            out[new_key] = value

    # ── Secondary normalization ──
    # If salary is present as text but p25/p75 not set, parse it
    if out.get("salary") and not out.get("salary_p25"):
        p25, p75 = parse_salary_numeric(out["salary"])
        out["salary_p25"] = p25
        out["salary_p75"] = p75

    # Ensure url is present
    if "url" not in out:
        out["url"] = raw.get("url")

    # Source platform default
    out.setdefault("job_source_platform", "TopCV")

    # Timestamps
    now = datetime.utcnow().isoformat()
    out.setdefault("acquired_at", now)
    out.setdefault("created_at", now)

    return out


# ──────────────────────────────────────────────
# Schema definition (for validation)
# ──────────────────────────────────────────────

REQUIRED_FIELDS = ["url", "position_title", "company_name"]
OPTIONAL_FIELDS = [
    "description", "requirements", "benefits", "work_hours", "location",
    "salary", "salary_p25", "salary_p75", "posted_date",
    "job_level", "job_type", "years_experience",
    "skills_required", "education_level", "languages_required", "remote_policy",
    "application_url", "logo_url", "company_industry", "company_size",
    "company_address", "hiring_post_url", "job_source_platform",
    "application_instruction", "summary", "thong_tin",
    "job_id", "created_at", "updated_at", "acquired_at",
]
ALL_FIELDS = REQUIRED_FIELDS + OPTIONAL_FIELDS


def validate_record(rec: dict) -> list[str]:
    """Return list of validation errors for a record."""
    errors = []
    for f in REQUIRED_FIELDS:
        if not rec.get(f):
            errors.append(f"Missing required field: {f}")
    return errors


# ──────────────────────────────────────────────
# Database loader
# ──────────────────────────────────────────────

def get_db_connection():
    """Open PostgreSQL connection from environment variables."""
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
        return conn
    except ImportError:
        log.warning("psycopg2 not installed — database features disabled")
        return None


def upsert_record(conn, rec: dict):
    """Insert or update a job record in the database."""
    cursor = conn.cursor()

    # Check if exists
    cursor.execute("SELECT job_id FROM jobs WHERE url = %s", (rec.get("url"),))
    row = cursor.fetchone()

    now = datetime.utcnow().isoformat()

    # Build column list
    cols = []
    vals = []
    for field in ALL_FIELDS:
        if field in rec and rec[field] is not None:
            cols.append(field)
            vals.append(rec[field])

    cols.append("updated_at")
    vals.append(now)

    if row:
        # Update
        set_clause = ", ".join(f"{c} = %s" for c in cols if c != "job_id")
        sql = f"UPDATE jobs SET {set_clause}, updated_at = %s WHERE url = %s"
        cursor.execute(sql, vals + [now, rec.get("url")])
    else:
        # Insert
        cols.append("created_at")
        vals.append(rec.get("created_at") or now)
        placeholders = ", ".join(["%s"] * len(cols))
        sql = f"INSERT INTO jobs ({', '.join(cols)}) VALUES ({placeholders}) ON CONFLICT (url) DO UPDATE SET {set_clause}, updated_at = %s"
        cursor.execute(sql, vals + [now])

    conn.commit()
    cursor.close()
    return row is not None


def load_to_db(records: list[dict], dry_run: bool = True):
    """Load normalized records into PostgreSQL."""
    conn = get_db_connection()
    if not conn:
        log.error("Cannot connect to database")
        return

    for i, rec in enumerate(records, 1):
        errors = validate_record(rec)
        if errors:
            log.warning(f"Record {i} validation errors: {errors}")

        if dry_run:
            log.info(f"[DRY-RUN] Would upsert: {rec.get('url')}")
        else:
            try:
                is_update = upsert_record(conn, rec)
                action = "UPDATE" if is_update else "INSERT"
                log.info(f"[{action}] {rec.get('position_title', '?')} @ {rec.get('company_name', '?')}")
            except Exception as e:
                log.error(f"DB error for {rec.get('url')}: {e}")

    if not dry_run:
        conn.close()


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Normalize job data to new schema")
    parser.add_argument("--input", default="enriched_jobs.json",
                        help="Input JSON file (default: enriched_jobs.json)")
    parser.add_argument("--output", default="normalized_jobs.json",
                        help="Output JSON file (default: normalized_jobs.json)")
    parser.add_argument("--db", action="store_true",
                        help="Load normalized records into PostgreSQL")
    parser.add_argument("--dry-run", action="store_true",
                        help="Dry-run mode (no DB writes)")
    args = parser.parse_args()

    # ── Load ──
    log.info(f"Loading {args.input}…")
    try:
        with open(args.input, encoding="utf-8") as f:
            raw_records = json.load(f)
    except FileNotFoundError:
        log.error(f"File not found: {args.input}")
        log.info("Falling back to all_jobs.json — run enrich_jobs.py first for best results")
        with open("all_jobs.json", encoding="utf-8") as f:
            raw_records = json.load(f)

    log.info(f"Loaded {len(raw_records)} records")

    # ── Normalize ──
    normalized = []
    errors_total = []
    for i, raw in enumerate(raw_records, 1):
        try:
            rec = normalize_record(raw)
            errors = validate_record(rec)
            if errors:
                errors_total.append({"url": rec.get("url", raw.get("url")), "errors": errors})
            normalized.append(rec)
        except Exception as e:
            errors_total.append({"url": raw.get("url"), "exception": str(e)})

    log.info(f"Normalized: {len(normalized)}/{len(raw_records)} records")
    if errors_total:
        log.warning(f"Validation/parse errors in {len(errors_total)} records — see validation_errors.json")
        with open("validation_errors.json", "w", encoding="utf-8") as f:
            json.dump(errors_total, f, indent=2, ensure_ascii=False)

    # ── Save ──
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(normalized, f, indent=2, ensure_ascii=False)
    log.info(f"Saved normalized data to {args.output}")

    # ── DB load ──
    if args.db:
        load_to_db(normalized, dry_run=args.dry_run)

    # ── Summary ──
    coverage = {}
    for rec in normalized:
        for field in ALL_FIELDS:
            if rec.get(field) is not None:
                coverage[field] = coverage.get(field, 0) + 1

    print("\n" + "=" * 60)
    print("FIELD COVERAGE SUMMARY")
    print("=" * 60)
    n = len(normalized)
    for field in REQUIRED_FIELDS + OPTIONAL_FIELDS:
        count = coverage.get(field, 0)
        pct = count / n * 100 if n else 0
        bar = "#" * int(pct / 5)
        status = "[OK]" if count == n else "[--]" if count > 0 else "[  ]"
        print(f"  {status} {field:<30} {count:>4}/{n} ({pct:5.1f}%) {bar}")

    # New fields that were missing
    print("\n" + "=" * 60)
    print("NEW FIELDS GAP CHECK")
    print("=" * 60)
    new_fields = [
        "salary", "salary_p25", "salary_p75", "posted_date",
        "job_level", "job_type", "years_experience",
        "skills_required", "education_level", "languages_required",
        "remote_policy", "application_url", "logo_url",
        "company_industry", "company_size", "company_address",
        "hiring_post_url", "job_source_platform",
        "updated_at", "acquired_at",
    ]
    for field in new_fields:
        count = coverage.get(field, 0)
        pct = count / n * 100 if n else 0
        print(f"  {'✅' if count > 0 else '❌'} {field:<30} {count:>4}/{n} ({pct:5.1f}%)")


if __name__ == "__main__":
    main()
