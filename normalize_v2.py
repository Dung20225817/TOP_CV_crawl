"""
Post-crawl normalization pipeline.
Runs after crawl_jsonld.py + merge_jsonld.py complete.

Usage:
    python normalize_v2.py                  # full pipeline
    python normalize_v2.py --dry-run        # show what would happen
"""

import json
import sys
import io
import re
import hashlib
import argparse
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ──────────────────────────────────────────────
# Field mapping: old → new names
# ──────────────────────────────────────────────

# Old TopCV keys → normalized keys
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
    "posted_date": "posted_date",
    "salary_p25": "salary_p25",
    "salary_p75": "salary_p75",
    "salary": "salary",
    "job_level": "job_level",
    "employment_type": "employment_type",
    "years_experience": "years_experience",
    "skills_required": "skills_required",
    "city": "city",
    "region": "region",
    "industry": "industry",
    "company_logo_url": "logo_url",
    "company_name": "company_name",
    "url": "url",
}


def norm(text):
    if not text:
        return None
    return re.sub(r'\s+', ' ', str(text).strip())


def parse_salary(text):
    """Parse salary string to (p25, p75) in VND."""
    if not text:
        return None, None
    cleaned = str(text).replace('.', '').replace(',', '').lower()
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*[-–—]\s*(\d+(?:[.,]\d+)?)', cleaned)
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


def infer_job_level(title, text):
    """Infer job level from title or text."""
    combined = f"{title or ''} {text or ''}".lower()
    if re.search(r'\bintern\b|\bthực tập\b|\btrainee\b', combined):
        return 'Intern'
    if re.search(r'\bfresher\b', combined):
        return 'Fresher'
    if re.search(r'\bjunior\b|\bjr\.?\b', combined):
        return 'Junior'
    if re.search(r'\b(mid[- ]?level|trung cấp|experienced)\b', combined):
        return 'Mid-Level'
    if re.search(r'\bsenior\b|\bsr\.?\b|\bcao cấp\b', combined):
        return 'Senior'
    if re.search(r'\blead\b|\btrưởng nhóm\b', combined):
        return 'Lead'
    if re.search(r'\b(manager|giám đốc|director)\b', combined):
        return 'Manager'
    return None


def infer_remote(text):
    if not text:
        return None
    t = text.lower()
    if re.search(r'\bremote\b|\btừ xa\b', t) and not re.search(r'\bhybrid\b', t):
        return 'Remote'
    if re.search(r'\bhybrid\b|\blai\b', t):
        return 'Hybrid'
    if re.search(r'\b(onsite|tại văn phòng)\b', t):
        return 'Onsite'
    return None


def dedup_key(rec):
    company = (rec.get("company_name") or rec.get("ten_cong_ty") or "").strip().lower()
    title = (rec.get("position_title") or rec.get("ten_vi_tri") or "").strip().lower()
    desc = (rec.get("description") or rec.get("Mô tả công việc") or "")[:200].strip().lower()
    raw = f"{company}|{title}|{desc}".encode("utf-8", errors="ignore")
    return hashlib.sha256(raw).hexdigest()[:16]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def normalize_record(rec):
    """Normalize a single record to the target schema."""
    out = {}

    for old_key, value in rec.items():
        if value is None:
            continue

        new_key = OLD_TO_NEW.get(old_key, old_key)

        # Skip system fields
        if old_key == "Thông tin":
            out["thong_tin"] = norm(value)
            continue

        # Normalize strings
        if isinstance(value, str):
            value = norm(value)
            if not value:
                continue

        # Core string fields
        if new_key in ("position_title", "company_name", "description",
                        "requirements", "benefits", "work_hours", "location",
                        "application_instruction", "summary", "salary",
                        "application_url", "logo_url", "company_industry",
                        "company_size", "company_address", "hiring_post_url",
                        "job_source_platform", "city", "region", "industry",
                        "employment_type", "job_level"):
            out[new_key] = value

        elif new_key in ("salary_p25", "salary_p75", "years_experience"):
            if isinstance(value, (int, float)):
                out[new_key] = int(value) if new_key != "years_experience" else round(float(value), 1)
            elif isinstance(value, str) and value.isdigit():
                out[new_key] = int(value)

        elif new_key == "skills_required":
            if isinstance(value, list):
                out[new_key] = [norm(v) for v in value if norm(v)] or None
            elif isinstance(value, str):
                items = [norm(s) for s in re.split(r'[,;]', value) if norm(s)]
                out[new_key] = items if items else None

        elif new_key in ("updated_at", "acquired_at", "created_at"):
            if isinstance(value, str) and value:
                out[new_key] = value
            elif hasattr(value, 'isoformat'):
                out[new_key] = value.isoformat()
        else:
            out[new_key] = value

    # ── Inferred fields ──
    full_text = " ".join(filter(None, [
        out.get("description"), out.get("requirements"), out.get("benefits")
    ]))

    if not out.get("job_level"):
        inferred = infer_job_level(out.get("position_title"), full_text)
        if inferred:
            out["job_level"] = inferred

    if not out.get("remote_policy"):
        out["remote_policy"] = infer_remote(full_text)

    if out.get("salary") and not out.get("salary_p25"):
        p25, p75 = parse_salary(out["salary"])
        if p25:
            out.setdefault("salary_p25", p25)
        if p75:
            out.setdefault("salary_p75", p75)

    # Ensure url
    out.setdefault("url", rec.get("url"))

    # Timestamps
    now = datetime.utcnow().isoformat()
    out.setdefault("job_source_platform", "TopCV")
    out.setdefault("acquired_at", now)
    out.setdefault("created_at", now)

    return out


REQUIRED = ["url", "position_title", "company_name"]
OPTIONAL = [
    "description", "requirements", "benefits", "work_hours", "location",
    "salary", "salary_p25", "salary_p75", "posted_date",
    "job_level", "employment_type", "years_experience",
    "skills_required", "education_level", "languages_required", "remote_policy",
    "application_url", "logo_url", "company_industry", "company_size",
    "company_address", "hiring_post_url", "job_source_platform",
    "application_instruction", "summary", "thong_tin",
    "city", "region",
    "job_id", "created_at", "updated_at", "acquired_at",
]


def validate(rec):
    errors = []
    for f in REQUIRED:
        if not rec.get(f):
            errors.append(f"Missing: {f}")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="all_jobs_v2.json",
                        help="Input JSON (default: all_jobs_v2.json)")
    parser.add_argument("--output", default="normalized_v2.json",
                        help="Output JSON (default: normalized_v2.json)")
    parser.add_argument("--dedup", action="store_true",
                        help="Remove duplicates")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    print("Loading input...")
    try:
        records = load_json(args.input)
    except FileNotFoundError:
        print(f"ERROR: {args.input} not found!")
        print("  Run merge_jsonld.py first to create it.")
        return

    print(f"Loaded {len(records)} records")

    # Deduplicate
    if args.dedup:
        seen = set()
        unique = []
        dup_count = 0
        for rec in records:
            key = dedup_key(rec)
            if key not in seen:
                seen.add(key)
                unique.append(rec)
            else:
                dup_count += 1
        print(f"Dedup: removed {dup_count} → {len(unique)} unique records")
        records = unique

    # Normalize
    normalized = []
    errors_total = []
    for rec in records:
        try:
            nr = normalize_record(rec)
            errs = validate(nr)
            if errs:
                errors_total.append({"url": nr.get("url"), "errors": errs})
            normalized.append(nr)
        except Exception as e:
            errors_total.append({"url": rec.get("url"), "exception": str(e)})

    print(f"Normalized: {len(normalized)}/{len(records)}")

    if errors_total:
        with open("normalization_errors.json", "w", encoding="utf-8") as f:
            json.dump(errors_total, f, indent=2, ensure_ascii=False)
        print(f"Errors: {len(errors_total)} — see normalization_errors.json")

    # Coverage report
    print(f"\n{'='*60}")
    print("FIELD COVERAGE REPORT")
    print('='*60)
    n = len(normalized)
    for f in REQUIRED + OPTIONAL:
        cnt = sum(1 for r in normalized if r.get(f) is not None)
        pct = cnt / n * 100 if n else 0
        bar = "█" * int(pct / 5)
        icon = "✅" if cnt == n else ("⚠️" if cnt > 0 else "❌")
        print(f"  {icon} {f:<30} {cnt:>5}/{n} ({pct:5.1f}%) {bar}")

    if not args.dry_run:
        save_json(normalized, args.output)
        print(f"\nSaved to {args.output}")
    else:
        print("\nDry run — not saved")


if __name__ == "__main__":
    main()
