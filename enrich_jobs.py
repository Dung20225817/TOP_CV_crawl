"""
Enhanced Job Crawler for TopCV.vn

Lấy thêm các trường dữ liệu còn thiếu:
  - salary, salary_p25, salary_p75
  - posted_date
  - job_level, job_type, years_experience
  - education_level, languages_required, remote_policy
  - application_url, logo_url
  - company_industry, company_size, company_address
  - hiring_post_url, job_source_platform
  - updated_at, acquired_at

Dùng: python enrich_jobs.py
"""

import json
import re
import sys
import io
import time
import random
from datetime import datetime, date
from dataclasses import dataclass, field, asdict
from typing import Optional

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# Fix encoding cho terminal Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


# ──────────────────────────────────────────────
#  Data model
# ──────────────────────────────────────────────

@dataclass
class JobRecord:
    # === Cốt lõi (Plan) ===
    url: str
    position_title: Optional[str] = None
    company_name: Optional[str] = None
    description: Optional[str] = None
    requirements: Optional[str] = None
    benefits: Optional[str] = None
    work_hours: Optional[str] = None
    location: Optional[str] = None
    salary: Optional[str] = None          # NEW
    salary_p25: Optional[int] = None      # NEW
    salary_p75: Optional[int] = None      # NEW
    posted_date: Optional[str] = None     # NEW
    job_level: Optional[str] = None       # NEW
    job_type: Optional[str] = None        # NEW
    years_experience: Optional[int] = None # NEW
    skills_required: Optional[list] = None # NEW
    education_level: Optional[str] = None  # NEW
    languages_required: Optional[list] = None  # NEW
    remote_policy: Optional[str] = None   # NEW

    # === Bổ sung (Enrichment) ===
    application_url: Optional[str] = None # NEW
    logo_url: Optional[str] = None        # NEW
    company_industry: Optional[str] = None  # NEW
    company_size: Optional[str] = None    # NEW
    company_address: Optional[str] = None  # NEW
    hiring_post_url: Optional[str] = None  # NEW
    job_source_platform: Optional[str] = "TopCV"  # NEW

    # === Nội bộ ===
    job_id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None      # NEW
    acquired_at: Optional[str] = None     # NEW

    # Raw field names kept for back-compat (all_jobs.json uses Vietnamese keys)
    # These are the original field names from the raw JSON
    ten_vi_tri: Optional[str] = None
    ten_cong_ty: Optional[str] = None
    mo_ta_cong_viec: Optional[str] = None
    yeu_cau_ung_vien: Optional[str] = None
    quyen_loi: Optional[str] = None
    quyen_loi_duoc_huong: Optional[str] = None
    thoi_gian_lam_viec: Optional[str] = None
    dia_diem: Optional[str] = None
    dia_diem_full: Optional[str] = None
    tom_tat: Optional[str] = None
    thong_tin: Optional[str] = None
    cach_thuc_ung_tuyen: Optional[str] = None


# ──────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────

def norm(text: Optional[str]) -> Optional[str]:
    """Strip whitespace, collapse multiple spaces."""
    if not text:
        return None
    return re.sub(r'\s+', ' ', text).strip()


def parse_salary_numeric(text: str) -> tuple[Optional[int], Optional[int]]:
    """
    Parse salary string like '15 - 30 triệu/tháng' or '30,000,000 - 50,000,000 VNĐ'
    Returns (p25, p75) in VND.
    """
    if not text:
        return None, None

    cleaned = text.replace('.', '').replace(',', '').lower()

    # Pattern: "X - Y"  (triệu or VND)
    m = re.search(r'(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)', cleaned)
    if m:
        low = float(m.group(1).replace(',', ''))
        high = float(m.group(2).replace(',', ''))
        # Detect unit
        if any(u in cleaned for u in ['triệu', 'million', 'trieu']):
            low = int(low * 1_000_000)
            high = int(high * 1_000_000)
        elif any(u in cleaned for u in ['nghìn', 'k']):
            low = int(low * 1_000)
            high = int(high * 1_000)
        else:
            low = int(low)
            high = int(high)
        return low, high

    # Single value
    m2 = re.search(r'(\d+(?:[.,]\d+)*)\s*(?:triệu|million|trieu)', cleaned)
    if m2:
        val = float(m2.group(1).replace(',', '')) * 1_000_000
        return int(val), int(val)

    # Raw number only
    m3 = re.search(r'(\d{6,})', cleaned.replace(' ', ''))
    if m3:
        val = int(m3.group(1))
        return val, val

    return None, None


def parse_posted_date(text: str) -> Optional[str]:
    """Parse posted date string to ISO format YYYY-MM-DD."""
    if not text:
        return None

    text = text.lower().strip()

    # Vietnamese months
    months = {
        'jan': 1, 'tháng 1': 1, 'tháng mười một': 11, 'tháng mười': 10,
        'feb': 2, 'tháng 2': 2,
        'mar': 3, 'tháng 3': 3,
        'apr': 4, 'tháng 4': 4,
        'may': 5, 'tháng 5': 5,
        'jun': 6, 'tháng 6': 6,
        'jul': 7, 'tháng 7': 7,
        'aug': 8, 'tháng 8': 8,
        'sep': 9, 'tháng 9': 9,
        'oct': 10, 'tháng 10': 10,
        'nov': 11, 'tháng 11': 11,
        'dec': 12, 'tháng 12': 12,
    }

    # Pattern: "dd/mm/yyyy" or "dd-mm-yyyy"
    m = re.search(r'(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})', text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            pass

    # Pattern: "dd tháng mm, yyyy" (Vietnamese)
    m2 = re.search(r'(\d{1,2})\s*tháng\s*(\d{1,2}),?\s*(\d{4})', text)
    if m2:
        d, mo, y = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            pass

    # Pattern: "N ngày trước" or "N giờ trước" (relative)
    m3 = re.search(r'(\d+)\s*ngày?\s*trước', text)
    if m3:
        days = int(m3.group(1))
        return (date.today() - __import__('datetime').timedelta(days=days)).isoformat()

    m4 = re.search(r'(\d+)\s*giờ?\s*trước', text)
    if m4:
        return date.today().isoformat()

    return None


def infer_job_level(text: str) -> Optional[str]:
    """Infer job level from text."""
    if not text:
        return None
    text_lower = text.lower()

    if re.search(r'\bintern\b|\bthực tập\b|\btrainee\b', text_lower):
        return 'Intern'
    if re.search(r'\bfresher\b', text_lower):
        return 'Fresher'
    if re.search(r'\bjunior\b|\bjr\.?\b', text_lower):
        return 'Junior'
    if re.search(r'\b(mid[- ]?level|trung cấp|experienced)\b', text_lower):
        return 'Mid-Level'
    if re.search(r'\bsenior\b|\bsr\.?\b|\bcao cấp\b|\bchuyên viên\b', text_lower):
        return 'Senior'
    if re.search(r'\blead\b|\btrưởng nhóm\b', text_lower):
        return 'Lead'
    if re.search(r'\b(manager|giám đốc|director)\b', text_lower):
        return 'Manager'
    if re.search(r'\b(entry[- ]?level|mới tốt nghiệp|new grad)\b', text_lower):
        return 'Entry'
    return None


def infer_job_type(text: str) -> Optional[str]:
    """Infer job type from text."""
    if not text:
        return None
    text_lower = text.lower()

    if re.search(r'\bfull[- ]?time\b|\btoàn thời gian\b', text_lower):
        return 'Full-time'
    if re.search(r'\bpart[- ]?time\b|\bbán thời gian\b', text_lower):
        return 'Part-time'
    if re.search(r'\bcontract\b|\bhợp đồng\b', text_lower):
        return 'Contract'
    if re.search(r'\bfreelance\b|\bfreelance\b|\bda thuê\b', text_lower):
        return 'Freelance'
    if re.search(r'\bremote\b|\btừ xa\b', text_lower):
        return 'Remote'
    return None


def infer_remote_policy(text: str) -> Optional[str]:
    """Infer remote policy from text."""
    if not text:
        return None
    text_lower = text.lower()

    if re.search(r'\bremote\b|\btừ xa\b|\b100% remote\b|\bxoay tua\b', text_lower) \
       and not re.search(r'\bhybrid\b|\blai\b', text_lower):
        return 'Remote'
    if re.search(r'\bhybrid\b|\blai\b|\bkết hợp\b', text_lower):
        return 'Hybrid'
    if re.search(r'\b(onsite|tại văn phòng|at office)\b', text_lower):
        return 'Onsite'
    return None


def extract_years_experience(text: str) -> Optional[int]:
    """Extract years of experience from text."""
    if not text:
        return None
    text_lower = text.lower()

    # Pattern: "X năm kinh nghiệm" or "X-X năm kinh nghiệm"
    m = re.search(r'(\d+)\s*(?:-\s*\d+)?\s*(?:năm|year)', text_lower)
    if m:
        return int(m.group(1))

    # Pattern: "X+ years"
    m2 = re.search(r'(\d+)\+?\s*(?:năm|years?)\s*(?:kinh nghiệm|experience)?', text_lower)
    if m2:
        return int(m2.group(1))

    return None


def extract_education_level(text: str) -> Optional[str]:
    """Extract education level from text."""
    if not text:
        return None
    text_lower = text.lower()

    if re.search(r'\bđại học\b|\b university\b|\b college\b', text_lower):
        return 'University'
    if re.search(r'\bcao đẳng\b|\bcollege\b', text_lower):
        return 'College'
    if re.search(r'\bthạc sĩ\b|\b master\b', text_lower):
        return "Master's"
    if re.search(r'\btiến sĩ\b|\bphd\b|\bdoctor\b', text_lower):
        return 'PhD'
    if re.search(r'\btrung học\b|\bhigh school\b', text_lower):
        return 'High School'
    return None


def extract_languages(text: str) -> Optional[list]:
    """Extract required languages from text."""
    if not text:
        return None
    text_lower = text.lower()
    langs = []
    if re.search(r'\btiếng anh\b|\benglish\b|\btoeic\b|\bielts\b|\btoefl\b', text_lower):
        langs.append('English')
    if re.search(r'\btiếng nhật\b|\bjapanese\b|\bjlpt\b', text_lower):
        langs.append('Japanese')
    if re.search(r'\btiếng hàn\b|\bkorean\b|\btopik\b', text_lower):
        langs.append('Korean')
    if re.search(r'\btiếng trung\b|\bchinese\b|\bhsk\b', text_lower):
        langs.append('Chinese')
    if re.search(r'\btiếng pháp\b|\bfrench\b', text_lower):
        langs.append('French')
    return langs if langs else None


def extract_skills_from_text(text: str) -> Optional[list]:
    """Extract common tech skills from job description text."""
    if not text:
        return None
    text_lower = text.lower()

    skill_keywords = [
        'Python', 'Java', 'JavaScript', 'TypeScript', 'C#', 'C++', 'Go', 'Rust',
        'Ruby', 'PHP', 'Swift', 'Kotlin', 'Scala', 'Dart',
        'React', 'Angular', 'Vue', 'Next.js', 'Nuxt', 'Node.js', 'Express',
        'Django', 'Flask', 'FastAPI', 'Spring', 'Spring Boot',
        'AWS', 'Azure', 'GCP', 'Docker', 'Kubernetes', 'Terraform',
        'PostgreSQL', 'MySQL', 'MongoDB', 'Redis', 'Elasticsearch',
        'Kafka', 'RabbitMQ', 'GraphQL', 'REST API', 'gRPC',
        'Git', 'CI/CD', 'Jenkins', 'GitHub Actions', 'GitLab CI',
        'Machine Learning', 'Deep Learning', 'TensorFlow', 'PyTorch',
        'AI', 'LLM', 'NLP', 'Computer Vision',
        'Agile', 'Scrum', 'Kanban', 'Jira',
        'HTML', 'CSS', 'SASS', 'Tailwind', 'Bootstrap',
        'Linux', 'Nginx', 'Apache',
        'Microservices', 'DevOps', 'SRE', 'Data Engineering',
        'SQL', 'NoSQL', 'Big Data', 'Spark', 'Hadoop',
    ]

    found = []
    for skill in skill_keywords:
        if re.search(r'\b' + re.escape(skill.lower()) + r'\b', text_lower):
            found.append(skill)

    return found if found else None


# ──────────────────────────────────────────────
#  HTML Parsers
# ──────────────────────────────────────────────

def parse_detail_page(html: str, url: str) -> dict:
    """
    Parse TopCV detail page HTML and extract ALL fields.
    Supports both regular job pages and brand pages.
    Returns a flat dict with all extracted fields.
    """
    soup = BeautifulSoup(html, "html.parser")
    is_brand = "/brand/" in url

    result = {}

    # ── Company name ──
    company_tag = soup.find("span", class_="company-name")
    if company_tag:
        result["ten_cong_ty"] = norm(company_tag.get_text())

    # ── Job title ──
    if is_brand:
        title_tag = soup.find("h2", class_="premium-job-basic-information__content--title")
        if not title_tag:
            box_header = soup.find("div", class_="box-header")
            if box_header:
                title_tag = box_header.find(["h1", "h2"])
    else:
        title_tag = soup.find("h1", class_="job-detail__info--title")
    if title_tag:
        result["ten_vi_tri"] = norm(title_tag.get_text())

    # ── Salary (high priority - often in a dedicated box) ──
    # Try multiple selectors for salary
    salary_text = None

    # Method 1: premium job info box
    salary_box = soup.find("div", class_="premium-job-basic-information__content--info-item")
    if salary_box:
        salary_tag = salary_box.find("span", class_="text")
        if not salary_tag:
            salary_tag = salary_box.find("span")
        if salary_tag:
            salary_text = norm(salary_tag.get_text())

    # Method 2: salary box on regular pages
    if not salary_text:
        salary_boxes = soup.find_all("div", class_="job-info__box")
        for box in salary_boxes:
            box_title = box.find("div", class_="job-info__box--title")
            if box_title and "lương" in box_title.get_text().lower():
                box_val = box.find("div", class_="job-info__box--value")
                if box_val:
                    salary_text = norm(box_val.get_text())
                else:
                    salary_text = norm(box.get_text())
                break

    # Method 3: text search in page
    if not salary_text:
        salary_div = soup.find("div", class_=re.compile(r"salary", re.I))
        if salary_div:
            salary_text = norm(salary_div.get_text())

    # Method 4: Look in job-header section
    if not salary_text:
        job_header = soup.find("div", class_="job-header")
        if job_header:
            for tag in job_header.find_all(True):
                if tag.string and "lương" in tag.string.lower():
                    salary_text = norm(tag.get_text())
                    break

    result["salary"] = salary_text

    # Parse salary to numeric
    if salary_text:
        p25, p75 = parse_salary_numeric(salary_text)
        result["salary_p25"] = p25
        result["salary_p75"] = p75

    # ── Posted date ──
    posted_text = None

    # Method 1: Look for "Ngày đăng tuyển" label
    labels = soup.find_all(string=re.compile(r'ngày\s*đăng\s*tuyển', re.I))
    for lbl in labels:
        parent = lbl.parent
        if parent:
            # Next sibling
            next_sib = parent.find_next_sibling()
            if next_sib:
                posted_text = norm(next_sib.get_text())
                break
            # Parent's next sibling
            gp_next = parent.parent.find_next_sibling() if parent.parent else None
            if gp_next:
                posted_text = norm(gp_next.get_text())
                break

    # Method 2: Look for date-like text near "đăng tuyển"
    if not posted_text:
        date_spans = soup.find_all("span", class_=re.compile(r'date|time', re.I))
        for span in date_spans:
            txt = norm(span.get_text())
            if txt and re.search(r'\d', txt):
                posted_text = txt
                break

    # Method 3: Search in premium job info
    if not posted_text:
        info_items = soup.find_all("div", class_=re.compile(r'information', re.I))
        for item in info_items:
            txt = norm(item.get_text())
            if "đăng" in txt.lower() and re.search(r'\d', txt):
                posted_text = txt
                break

    # Method 4: raw text search
    if not posted_text:
        for tag in soup.find_all(True):
            txt = tag.get_text()
            if ("đăng" in txt.lower() or "cập nhật" in txt.lower()) and re.search(r'\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}', txt):
                m = re.search(r'(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})', txt)
                if m:
                    posted_text = m.group(1)
                    break

    result["posted_date"] = parse_posted_date(posted_text) if posted_text else None

    # ── Job level (Cấp bậc) ──
    level_text = None
    level_labels = soup.find_all(string=re.compile(r'cấp bậc|cap bac|level|vị trí', re.I))
    for lbl in level_labels:
        parent = lbl.parent
        if parent:
            next_sib = parent.find_next_sibling()
            if next_sib:
                level_text = norm(next_sib.get_text())
                break
            gp = parent.parent
            if gp:
                val = gp.find(["span", "div"], class_=re.compile(r'value|val', re.I))
                if val:
                    level_text = norm(val.get_text())
                    break

    if not level_text:
        # Search in job-info boxes
        for box in soup.find_all("div", class_=re.compile(r'info', re.I)):
            box_title = box.find(["div", "span"], class_=re.compile(r'title', re.I))
            if box_title and ("cấp" in box_title.get_text().lower() or "level" in box_title.get_text().lower()):
                box_val = box.find(["div", "span"], class_=re.compile(r'value|val', re.I))
                if box_val:
                    level_text = norm(box_val.get_text())
                    break

    result["job_level"] = level_text

    # ── Job type (Hình thức) ──
    job_type_text = None
    type_labels = soup.find_all(string=re.compile(r'hình thức|loại công việc|type', re.I))
    for lbl in type_labels:
        parent = lbl.parent
        if parent:
            next_sib = parent.find_next_sibling()
            if next_sib:
                job_type_text = norm(next_sib.get_text())
                break

    if not job_type_text:
        for box in soup.find_all("div", class_=re.compile(r'info', re.I)):
            box_title = box.find(["div", "span"], class_=re.compile(r'title', re.I))
            if box_title and ("hình thức" in box_title.get_text().lower() or "type" in box_title.get_text().lower()):
                box_val = box.find(["div", "span"], class_=re.compile(r'value|val', re.I))
                if box_val:
                    job_type_text = norm(box_val.get_text())
                    break

    result["job_type"] = job_type_text

    # ── Work hours (Thời gian làm việc) ──
    hours_text = None
    for box in soup.find_all("div", class_=re.compile(r'info|description', re.I)):
        box_title = box.find(["div", "span"], class_=re.compile(r'title', re.I))
        if box_title and ("thời gian" in box_title.get_text().lower() or "time" in box_title.get_text().lower()):
            box_val = box.find(["div", "span"], class_=re.compile(r'value|val|content', re.I))
            if box_val:
                hours_text = norm(box_val.get_text())
                break

    if not hours_text:
        for tag in soup.find_all(True):
            if tag.string and ("thời gian" in tag.string.lower() or "giờ" in tag.string.lower()):
                hours_text = norm(tag.get_text())
                break

    result["thoi_gian_lam_viec"] = hours_text

    # ── Location (Địa điểm) ──
    location_text = None
    loc_labels = soup.find_all(string=re.compile(r'địa điểm|location', re.I))
    for lbl in loc_labels:
        parent = lbl.parent
        if parent:
            next_sib = parent.find_next_sibling()
            if next_sib:
                location_text = norm(next_sib.get_text())
                break

    if not location_text:
        loc_div = soup.find("div", class_=re.compile(r'location|address', re.I))
        if loc_div:
            location_text = norm(loc_div.get_text())

    if not location_text:
        for box in soup.find_all("div", class_=re.compile(r'info', re.I)):
            box_title = box.find(["div", "span"], class_=re.compile(r'title', re.I))
            if box_title and ("địa" in box_title.get_text().lower()):
                box_val = box.find(["div", "span"], class_=re.compile(r'value|val', re.I))
                if box_val:
                    location_text = norm(box_val.get_text())
                    break

    result["dia_diem"] = location_text

    # ── Company info ──
    logo_url = None
    logo_tag = soup.find("img", class_=re.compile(r'logo', re.I))
    if logo_tag and logo_tag.get("src"):
        logo_url = logo_tag["src"]
    if not logo_url:
        logo_tag = soup.find("img", src=re.compile(r'logo', re.I))
        if logo_tag:
            logo_url = logo_tag.get("src")

    result["logo_url"] = logo_url

    # Company size, industry from company profile section
    company_size_text = None
    company_industry_text = None
    company_address_text = None

    # Search in company profile / company-info sections
    company_sections = soup.find_all(["div", "section"], class_=re.compile(r'company|profile', re.I))
    for section in company_sections:
        section_text = norm(section.get_text())
        if "quy mô" in section_text.lower() or "size" in section_text.lower():
            m = re.search(r'(?:quy mô|size)[^:\d]*(\d+[,\s\d]*)', section_text, re.I)
            if m:
                company_size_text = m.group(1)
        if "ngành" in section_text.lower() or "industry" in section_text.lower():
            m = re.search(r'(?:ngành|industry)[^:\n]*([^\n]+)', section_text, re.I)
            if m:
                company_industry_text = m.group(1).strip()

    # Also search for company size in text
    if not company_size_text:
        for tag in soup.find_all(True):
            txt = tag.get_text()
            if re.search(r'quy mô|company size', txt, re.I):
                company_size_text = norm(txt)
                break

    result["company_size"] = company_size_text
    result["company_industry"] = company_industry_text
    result["company_address"] = company_address_text

    # ── Application URL ──
    apply_url = None
    apply_btn = soup.find("a", class_=re.compile(r'apply|ung-tuyen|btn.*apply', re.I))
    if apply_btn and apply_btn.get("href"):
        apply_url = apply_btn["href"]
    if not apply_url:
        apply_btn = soup.find("a", href=re.compile(r'apply|ung.tuyen', re.I))
        if apply_btn:
            apply_url = apply_btn.get("href")

    result["application_url"] = apply_url

    # ── Hiring post URL (brand pages) ──
    if is_brand:
        hiring_links = soup.find_all("a", href=re.compile(r'topcv\.vn/viec-lam', re.I))
        for link in hiring_links:
            href = link.get("href")
            if href and "/brand/" not in href:
                result["hiring_post_url"] = href.split("?")[0]
                break

    # ── Job description content ──
    desc_text = None
    if is_brand:
        boxes = soup.find_all("div", class_="premium-job-description__box")
        if boxes:
            for box in boxes:
                h2 = box.find("h2", class_="premium-job-description__box--title")
                content_div = box.find("div", class_="premium-job-description__box--content")
                if h2 and content_div:
                    key = norm(h2.get_text())
                    val = norm(content_div.get_text())
                    k_lower = key.lower()
                    if "mô tả" in k_lower or "description" in k_lower:
                        desc_text = val
                    result[f"_raw_{key}"] = val
        else:
            for box in soup.find_all("div", class_="box-info"):
                h2 = box.find("h2", class_="title")
                if not h2:
                    continue
                key = norm(h2.get_text())
                h2_copy = h2.__copy__()
                h2.extract()
                val = norm(box.get_text())
                h2.insert_before(h2_copy)
                if val:
                    result[f"_raw_{key}"] = val
    else:
        job_desc = soup.find("div", class_="job-description")
        if job_desc:
            for item in job_desc.find_all("div", class_="job-description__item"):
                h3 = item.find("h3")
                content_div = item.find("div", class_="job-description__item--content")
                if h3 and content_div:
                    key = norm(h3.get_text())
                    val = norm(content_div.get_text())
                    k_lower = key.lower()
                    if "mô tả" in k_lower or "description" in k_lower:
                        desc_text = val
                    result[f"_raw_{key}"] = val

    result["mo_ta_cong_viec"] = desc_text

    # ── Requirements ──
    req_text = None
    for key, val in result.items():
        if key.startswith("_raw_") and val:
            k_lower = key[5:].lower()
            if "yêu cầu" in k_lower or "requirement" in k_lower:
                req_text = val
                break
    result["yeu_cau_ung_vien"] = req_text

    # ── Benefits ──
    benefit_text = None
    for key, val in result.items():
        if key.startswith("_raw_") and val:
            k_lower = key[5:].lower()
            if "quyền lợi" in k_lower or "benefit" in k_lower:
                benefit_text = val
                break
    result["quyen_loi"] = benefit_text

    # ── Summary (Tóm tắt) ──
    tomtat_text = None
    for key, val in result.items():
        if key.startswith("_raw_") and val:
            k_lower = key[5:].lower()
            if "tóm tắt" in k_lower or "summary" in k_lower:
                tomtat_text = val
                break
    result["tom_tat"] = tomtat_text

    # ── Full description text for inference ──
    full_text = desc_text or ""
    if req_text:
        full_text += " " + req_text
    if benefit_text:
        full_text += " " + benefit_text

    # ── Inferred fields from full text ──
    # job_level from text if not extracted
    if not result.get("job_level"):
        inferred = infer_job_level(full_text)
        if inferred:
            result["job_level"] = inferred

    # job_type from text
    if not result.get("job_type"):
        inferred = infer_job_type(full_text)
        if inferred:
            result["job_type"] = inferred

    # remote_policy from text
    result["remote_policy"] = infer_remote_policy(full_text)

    # years_experience from text
    result["years_experience"] = extract_years_experience(full_text)

    # education_level from text
    if not result.get("education_level"):
        result["education_level"] = extract_education_level(full_text)

    # languages_required from text
    if not result.get("languages_required"):
        result["languages_required"] = extract_languages(full_text)

    # skills_required from text
    result["skills_required"] = extract_skills_from_text(full_text)

    # ── System fields ──
    result["job_source_platform"] = "TopCV"
    result["acquired_at"] = datetime.utcnow().isoformat()

    return result


# ──────────────────────────────────────────────
#  Fetch page
# ──────────────────────────────────────────────

def fetch_detail_page(page, url: str) -> str:
    """Navigate to detail page and return HTML."""
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    try:
        page.wait_for_selector("span.company-name", timeout=20000)
    except Exception:
        page.wait_for_timeout(5000)

    # Also wait for potential lazy-loaded content
    page.wait_for_timeout(2000)
    return page.content()


# ──────────────────────────────────────────────
#  Main enrichment loop
# ──────────────────────────────────────────────

def load_existing():
    """Load existing all_jobs.json."""
    with open("all_jobs.json", encoding="utf-8") as f:
        return json.load(f)


def save_enriched(enriched_records, output_path="enriched_jobs.json"):
    """Save enriched records to JSON."""
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(enriched_records, f, indent=2, ensure_ascii=False)
    print(f"\nSaved {len(enriched_records)} enriched records to {output_path}")


def main():
    print("=" * 60)
    print("TopCV Enhanced Job Crawler - Field Enrichment")
    print("=" * 60)

    # Load existing data
    existing_records = load_existing()
    total = len(existing_records)
    print(f"Loaded {total} existing records from all_jobs.json\n")

    # Collect URLs that need re-crawling
    urls_to_crawl = [rec.get("url") for rec in existing_records if rec.get("url")]
    print(f"Need to crawl: {len(urls_to_crawl)} URLs")

    # Load already enriched (resume support)
    enriched_file = "enriched_jobs.json"
    already_done = set()
    try:
        with open(enriched_file, encoding="utf-8") as f:
            existing_enriched = json.load(f)
            already_done = {rec.get("url") for rec in existing_enriched if rec.get("url")}
        print(f"Resume: {len(already_done)} already enriched, will skip")
    except (FileNotFoundError, json.JSONDecodeError):
        existing_enriched = []
        print("Starting fresh (no enriched_jobs.json found)")

    pending = [u for u in urls_to_crawl if u not in already_done]
    print(f"Pending: {len(pending)} URLs\n")

    if not pending:
        print("All records already enriched!")
        return

    # Launch browser
    user_data_dir = ".chrome_profile"
    browser_args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-dev-shm-usage",
        "--no-sandbox",
    ]

    errors = []

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            channel="chrome",
            viewport={"width": 1280, "height": 800},
            locale="vi-VN",
            args=browser_args,
        )
        page = ctx.new_page()

        for i, url in enumerate(pending, 1):
            print(f"[{i}/{len(pending)}] ", end="", flush=True)

            try:
                html = fetch_detail_page(page, url)
                parsed = parse_detail_page(html, url)

                # Find original record
                orig = next((r for r in existing_records if r.get("url") == url), {})

                # Merge: original data first, then parsed data (parsed can override)
                merged = {**orig, **parsed}

                # Add standard fields
                merged["url"] = url
                merged["acquired_at"] = parsed.get("acquired_at") or datetime.utcnow().isoformat()
                merged["job_source_platform"] = "TopCV"

                # Remove raw keys
                merged = {k: v for k, v in merged.items() if not k.startswith("_raw_")}

                existing_enriched.append(merged)
                already_done.add(url)

                company = merged.get("ten_cong_ty") or merged.get("company_name") or ""
                title = merged.get("ten_vi_tri") or merged.get("position_title") or ""
                salary = merged.get("salary") or "?"
                posted = merged.get("posted_date") or "?"
                job_level = merged.get("job_level") or "?"
                job_type = merged.get("job_type") or "?"
                skills_count = len(merged.get("skills_required") or [])
                new_fields = [
                    k for k in ["salary", "posted_date", "job_level", "job_type",
                                "years_experience", "education_level", "languages_required",
                                "remote_policy", "application_url", "logo_url",
                                "company_industry", "company_size", "company_address",
                                "hiring_post_url", "job_source_platform"]
                    if merged.get(k)
                ]

                print(f"{company[:30]:<30} | {title[:30]:<30} | salary={salary[:25]:<25} | posted={posted} | level={job_level:<10} | type={job_type:<12} | +{len(new_fields)} new fields | skills={skills_count}")

                # Save checkpoint every 10 records
                if i % 10 == 0:
                    with open(enriched_file, "w", encoding="utf-8") as f:
                        json.dump(existing_enriched, f, indent=2, ensure_ascii=False)
                    print(f"  >> Checkpoint saved ({i}/{len(pending)})")

            except Exception as e:
                errors.append((url, str(e)))
                print(f"ERROR: {url} — {e}")

            # Respectful delay
            time.sleep(random.uniform(1.5, 3.5))

        ctx.close()

    # Final save
    save_enriched(existing_enriched, enriched_file)

    # Save error log
    if errors:
        error_file = "enrichment_errors.json"
        with open(error_file, "w", encoding="utf-8") as f:
            json.dump(errors, f, indent=2, ensure_ascii=False)
        print(f"\nErrors: {len(errors)} — see {error_file}")

    print(f"\nDone! {len(existing_enriched)}/{total} records enriched")


if __name__ == "__main__":
    main()
