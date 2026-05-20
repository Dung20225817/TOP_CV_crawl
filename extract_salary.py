"""
Smart Salary & Metadata Extractor

Giải pháp 2 chiến lược:
  1. HTML Extraction: parse trực tiếp từ cấu trúc DOM (selector-based)
  2. Text Extraction: regex/heuristic trích từ benefits/description text

Ưu điểm: hoạt động được với cả HTML structure lẫn text thuần túy,
không cần chạy lại browser (có thể chạy offline trên JSON).

Kết hợp: chạy text extraction trước trên all_jobs.json để có data ngay,
sau đó chạy enrich_jobs.py để lấy thêm structured fields từ HTML.

Usage:
    python extract_salary.py --input all_jobs.json --output enriched_salary.json
"""

import json
import re
import sys
import io
from dataclasses import dataclass, field, asdict
from typing import Optional

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ──────────────────────────────────────────────
# Salary extraction patterns
# ──────────────────────────────────────────────

SALARY_PATTERNS = [
    # "15 - 30 triệu/tháng" or "15-30 triệu"
    (r'(\d+(?:[.,]\d+)?)\s*[-–—to]+\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|million|m)',
     'triệu'),
    # "15.000.000 - 30.000.000" (Vietnamese format)
    (r'(\d{1,3}(?:[.,]\d{3})+)\s*[-–—]\s*(\d{1,3}(?:[.,]\d{3})+)(?!\s*(?:triệu|trieu))',
     'raw'),
    # "$X,XXX - $X,XXX" (USD) — handles comma-separated thousands
    (r'\$(\d+(?:,\d{3})*(?:\.\d{2})?)\s*[-–—]\s*\$(\d+(?:,\d{3})*(?:\.\d{2})?)', 'usd'),
    # "Up to X triệu" or "Up to X million"
    (r'(?:up\s*to|max|tối\s*đa)\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|million|m)',
     'single-triệu'),
    # "Từ X triệu"
    (r'(?:từ|from)\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|million|m)',
     'single-triệu'),
    # "Negotiable" / "Thỏa thuận" (no number)
    (r'(?:thỏa\s*thuận|negotiable|discuss)', 'negotiable'),
    # "X triệu - Y triệu"
    (r'(\d+(?:[.,]\d+)?)\s*triệu.*?(\d+(?:[.,]\d+)?)\s*triệu', 'triệu'),
    # Generic large number (6+ digits) - likely salary
    (r'(\d{7,})', 'raw'),
]


def parse_salary_text(text: str) -> tuple[Optional[str], Optional[int], Optional[int]]:
    """
    Trích salary từ text, trả về (display_str, p25, p75) trong VND.
    """
    if not text:
        return None, None, None

    text = text.lower()

    # Priority: exact structured match
    for pattern, unit in SALARY_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE)
        if not m:
            continue

        if unit == 'negotiable':
            return 'Negotiable', None, None

        if unit == 'usd':
            # USD → VND (rough estimate: 1 USD ≈ 25,000 VND)
            usd_low = float(m.group(1).replace(',', '').replace('$', ''))
            usd_high = float(m.group(2).replace(',', '').replace('$', ''))
            rate = 25_000
            return f"${usd_low:,.0f} - ${usd_high:,.0f}", int(usd_low * rate), int(usd_high * rate)

        if unit in ('triệu', 'single-triệu'):
            if m.lastindex == 2:
                low = float(m.group(1).replace(',', ''))
                high = float(m.group(2).replace(',', ''))
            else:
                low = high = float(re.search(r'(\d+(?:[.,]\d+)?)', m.group(0)).group(1).replace(',', ''))
            p25 = int(low * 1_000_000)
            p75 = int(high * 1_000_000)
            if low == high:
                display = f"{low:.1f} triệu/tháng"
            else:
                display = f"{low:.0f} - {high:.0f} triệu/tháng"
            return display, p25, p75

        if unit == 'raw':
            # Vietnamese number format
            raw = m.group(1).replace('.', '').replace(',', '')
            if len(raw) >= 6:  # At least 1 million
                val = int(raw)
                return f"{val:,} VND", val, val

    return None, None, None


# ──────────────────────────────────────────────
# Posted date extraction from text
# ──────────────────────────────────────────────

def parse_relative_date(text: str) -> Optional[str]:
    """Try to extract date from job text (relative or absolute)."""
    from datetime import date, timedelta

    text_lower = text.lower()

    # Absolute date patterns
    # "dd-mm-yy" or "dd/mm/yy" — TopCV format like "26-05-15"
    m = re.search(r'(\d{1,2})[-/\.](\d{1,2})[-/\.](\d{2,4})', text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = 2000 + y if y < 100 else y
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            pass

    # Relative patterns
    patterns = [
        (r'(\d+)\s*ngày?\s*trước', lambda m: date.today() - timedelta(days=int(m.group(1)))),
        (r'(\d+)\s*giờ?\s*trước', lambda m: date.today()),
        (r'hôm\s*qua', lambda m: date.today() - timedelta(days=1)),
        (r'hôm\s*nay', lambda m: date.today()),
    ]

    for pattern, resolver in patterns:
        m = re.search(pattern, text_lower)
        if m:
            d = resolver(m)
            return d.isoformat()

    return None


# ──────────────────────────────────────────────
# Job level from text
# ──────────────────────────────────────────────

def infer_job_level(text: str, title: str = "") -> Optional[str]:
    text_lower = (text + " " + (title or "")).lower()

    # Check title first (most reliable)
    title_lower = (title or "").lower()
    if re.search(r'\btechlead\b|\btech\s*lead\b|\blead\b', title_lower):
        if re.search(r'\bmanager\b', title_lower):
            return 'Manager'
        return 'Lead'
    if re.search(r'\b(intern|thực\s*tập|trainee)\b', title_lower):
        return 'Intern'
    if re.search(r'\bfresher\b', title_lower):
        return 'Fresher'
    if re.search(r'\bjunior\b|\bjr\.?\b', title_lower):
        return 'Junior'
    if re.search(r'\b(mid[- ]?level|trung\s*cấp)\b', title_lower):
        return 'Mid-Level'
    if re.search(r'\bsenior\b|\bsr\.?\b|\bcao\s*cấp\b', title_lower):
        return 'Senior'
    if re.search(r'\b(entry[- ]?level|mới\s*tốt\s*nghiệp)\b', title_lower):
        return 'Entry'

    # Check text content
    if re.search(r'\btechlead\b|\btech\s*lead\b|\btrưởng\s*nhóm\b', text_lower):
        return 'Lead'
    if re.search(r'\b(intern|thực\s*tập|trainee)\b', text_lower):
        return 'Intern'
    if re.search(r'\bfresher\b', text_lower):
        return 'Fresher'
    if re.search(r'\bsenior\b|\bsr\.?\b|\bcao\s*cấp\b', text_lower):
        return 'Senior'
    if re.search(r'\bjunior\b|\bjr\.?\b', text_lower):
        return 'Junior'
    if re.search(r'\b(mid[- ]?level|trung\s*cấp|experienced)\b', text_lower):
        return 'Mid-Level'
    if re.search(r'\b(entry[- ]?level|mới\s*tốt\s*nghiệp)\b', text_lower):
        return 'Entry'
    return None


# ──────────────────────────────────────────────
# Job type from text
# ──────────────────────────────────────────────

def infer_job_type(text: str) -> Optional[str]:
    text_lower = text.lower()
    if re.search(r'\bfull[- ]?time\b|\btoàn\s*thời\s*gian\b', text_lower):
        return 'Full-time'
    if re.search(r'\bpart[- ]?time\b|\bbán\s*thời\s*gian\b', text_lower):
        return 'Part-time'
    if re.search(r'\bcontract\b|\bhợp\s*đồng\b', text_lower):
        return 'Contract'
    if re.search(r'\bfreelance\b|\bda\s*thuê\b', text_lower):
        return 'Freelance'
    return None


# ──────────────────────────────────────────────
# Remote policy from text
# ──────────────────────────────────────────────

def infer_remote_policy(text: str) -> Optional[str]:
    text_lower = text.lower()
    # More specific patterns first
    if re.search(r'\bhybrid\b|\blai\b|\bkết\s*hợp\b|\btại\s*văn\s*phòng.*tuần\b', text_lower):
        return 'Hybrid'
    if re.search(r'\b(100%\s*)?remote\b|\btừ\s*xa\b|\bxoay\s*tua\b|\bhome\s*office\b', text_lower):
        return 'Remote'
    if re.search(r'\bonsite\b|\btoàn\s*thời\s*gian\s*tại\s*văn\s*phòng\b|\blàm\s*việc\s*tại\s*văn\s*phòng\b', text_lower):
        return 'Onsite'
    return None


# ──────────────────────────────────────────────
# Years experience from text
# ──────────────────────────────────────────────

def extract_years_experience(text: str) -> Optional[int]:
    text_lower = text.lower()

    # "Tối thiểu 2 năm kinh nghiệm" or "2-5 năm"
    m = re.search(r'(?:tối\s*thiểu|tối\s*thiểu\s*là|ít\s*nhất|min)\s*(\d+)', text_lower)
    if m:
        return int(m.group(1))

    m2 = re.search(r'(\d+)\s*[-–]\s*(\d+)\s*(?:năm|year)', text_lower)
    if m2:
        return int(m2.group(1))  # Use low end

    m3 = re.search(r'(\d+)\+?\s*(?:năm|year)', text_lower)
    if m3:
        return int(m3.group(1))

    return None


# ──────────────────────────────────────────────
# Education level from text
# ──────────────────────────────────────────────

def extract_education_level(text: str) -> Optional[str]:
    text_lower = text.lower()
    if re.search(r'\bthạc\s*sĩ\b|\bmaster\b', text_lower):
        return "Master's"
    if re.search(r'\btiến\s*sĩ\b|\bphd\b', text_lower):
        return 'PhD'
    if re.search(r'\bđại\s*học\b|\buniversity\b', text_lower):
        return 'University'
    if re.search(r'\bcao\s*đẳng\b', text_lower):
        return 'College'
    if re.search(r'\btrung\s*học\b|\bhigh\s*school\b', text_lower):
        return 'High School'
    return None


# ──────────────────────────────────────────────
# Languages from text
# ──────────────────────────────────────────────

def extract_languages(text: str) -> Optional[list]:
    text_lower = text.lower()
    langs = []
    if re.search(r'\btiếng\s*anh\b|\benglish\b|\btoeic\b|\bielts\b|\btoefl\b', text_lower):
        langs.append('English')
    if re.search(r'\btiếng\s*nhật\b|\bjapanese\b|\bjlpt\b', text_lower):
        langs.append('Japanese')
    if re.search(r'\btiếng\s*hàn\b|\bkorean\b|\btopik\b', text_lower):
        langs.append('Korean')
    if re.search(r'\btiếng\s*trung\b|\bchinese\b|\bhsk\b', text_lower):
        langs.append('Chinese')
    if re.search(r'\btiếng\s*pháp\b|\bfrench\b', text_lower):
        langs.append('French')
    return langs if langs else None


# ──────────────────────────────────────────────
# Skills extraction from text
# ──────────────────────────────────────────────

TECH_SKILLS = [
    'Python', 'Java', 'JavaScript', 'TypeScript', 'C#', 'C++', 'Go', 'Rust',
    'Ruby', 'PHP', 'Swift', 'Kotlin', 'Scala', 'Dart',
    'React', 'Angular', 'Vue', 'Next.js', 'Nuxt', 'Node.js', 'Express', 'NestJS',
    'Django', 'Flask', 'FastAPI', 'Spring', 'Spring Boot', 'ASP.NET',
    'AWS', 'Azure', 'GCP', 'Docker', 'Kubernetes', 'Terraform', 'Ansible',
    'PostgreSQL', 'MySQL', 'MongoDB', 'Redis', 'Elasticsearch', 'SQL Server',
    'Kafka', 'RabbitMQ', 'GraphQL', 'REST', 'REST API', 'gRPC',
    'Git', 'GitHub', 'GitLab', 'CI/CD', 'Jenkins', 'Azure DevOps',
    'Machine Learning', 'Deep Learning', 'TensorFlow', 'PyTorch', 'Keras',
    'AI', 'LLM', 'NLP', 'Computer Vision', 'Data Science', 'Data Engineering',
    'Agile', 'Scrum', 'Kanban', 'Jira',
    'HTML', 'CSS', 'SASS', 'Tailwind', 'Bootstrap', 'Figma',
    'Linux', 'Nginx', 'Apache', 'Windows Server',
    'Microservices', 'DevOps', 'SRE', 'Cloud', 'Serverless',
    'Big Data', 'Spark', 'Hadoop', 'ETL', 'Airflow',
    'Security', 'OAuth', 'JWT', 'API',
]

SKILL_PATTERN = re.compile(
    r'\b(' + '|'.join(re.escape(s) for s in TECH_SKILLS) + r')\b',
    re.IGNORECASE
)

def extract_skills(text: str) -> Optional[list]:
    if not text:
        return None
    found = list(set(SKILL_PATTERN.findall(text)))
    return found if found else None


# ──────────────────────────────────────────────
# Main extraction
# ──────────────────────────────────────────────

def enrich_record(record: dict) -> dict:
    """
    Trích xuất các trường còn thiếu từ text content của bản ghi.
    Ghép nội dung từ tất cả các trường text có sẵn.
    """
    # Combine all text for searching
    text_parts = []
    for key in ['benefits', 'description', 'requirements', 'summary',
                'quyen_loi', 'quyen_loi_duoc_huong', 'Mô tả công việc',
                'Quyền lợi', 'Quyền lợi được hưởng', 'Yêu cầu ứng viên',
                'Tóm tắt', 'Thông tin']:
        val = record.get(key)
        if val and isinstance(val, str):
            text_parts.append(val)

    combined = " ".join(text_parts)

    out = dict(record)  # Copy original

    # ── Salary ──
    salary_display, p25, p75 = parse_salary_text(combined)
    if salary_display:
        out['salary'] = salary_display
        out['salary_p25'] = p25
        out['salary_p75'] = p75

    # ── Posted date ──
    posted = parse_relative_date(combined)
    if posted:
        out['posted_date'] = posted

    # ── Job level ──
    if not out.get('job_level'):
        out['job_level'] = infer_job_level(combined, out.get('position_title', ''))

    # ── Job type ──
    if not out.get('job_type'):
        out['job_type'] = infer_job_type(combined)

    # ── Remote policy ──
    if not out.get('remote_policy'):
        out['remote_policy'] = infer_remote_policy(combined)

    # ── Years experience ──
    if not out.get('years_experience'):
        out['years_experience'] = extract_years_experience(combined)

    # ── Education level ──
    if not out.get('education_level'):
        out['education_level'] = extract_education_level(combined)

    # ── Languages ──
    if not out.get('languages_required'):
        out['languages_required'] = extract_languages(combined)

    # ── Skills ──
    if not out.get('skills_required'):
        out['skills_required'] = extract_skills(combined)

    # ── System fields ──
    from datetime import datetime
    now = datetime.utcnow().isoformat()
    out.setdefault('acquired_at', now)
    out.setdefault('job_source_platform', 'TopCV')

    return out


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Extract salary & metadata from job text")
    parser.add_argument("--input", default="normalized_jobs.json",
                        help="Input JSON (default: normalized_jobs.json)")
    parser.add_argument("--output", default="enriched_text.json",
                        help="Output JSON")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        records = json.load(f)

    print(f"Processing {len(records)} records...")

    enriched = []
    stats = {
        'salary': 0, 'posted_date': 0, 'job_level': 0, 'job_type': 0,
        'years_experience': 0, 'education_level': 0, 'languages': 0,
        'skills': 0, 'remote_policy': 0,
    }

    for rec in records:
        e = enrich_record(rec)
        enriched.append(e)

        if e.get('salary'): stats['salary'] += 1
        if e.get('posted_date'): stats['posted_date'] += 1
        if e.get('job_level'): stats['job_level'] += 1
        if e.get('job_type'): stats['job_type'] += 1
        if e.get('years_experience'): stats['years_experience'] += 1
        if e.get('education_level'): stats['education_level'] += 1
        if e.get('languages_required'): stats['languages'] += 1
        if e.get('skills_required'): stats['skills'] += 1
        if e.get('remote_policy'): stats['remote_policy'] += 1

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(enriched, f, indent=2, ensure_ascii=False)

    n = len(records)
    print(f"\nSaved to {args.output}")
    print("\nExtraction statistics:")
    for key, val in stats.items():
        pct = val / n * 100 if n else 0
        bar = "#" * int(pct / 5)
        print(f"  [{val:4d}/{n}] ({pct:5.1f}%) {key}: {bar}")


if __name__ == "__main__":
    main()
