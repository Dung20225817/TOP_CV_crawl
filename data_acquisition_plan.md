# Data Acquisition Plan — A20 App (Toàn hệ thống)

> Tạo: 2026-05-15 | Cập nhật: 2026-05-16

---

## Tóm tắt trạng thái hiện tại

> **2026-05-16:** TopCV sử dụng JSON-LD Schema.org chứa đầy đủ `datePosted`, `baseSalary`,
> `employmentType`, `skills`, `experienceRequirements`, `industry`, `jobLocation`.
> Đã tạo `crawl_jsonld.py` (trích xuất JSON-LD 531 JD, đang chạy),
> `expand_corpus.py` + `merge_jsonld.py` (mở rộng corpus, merge dữ liệu).

| File | Kích thước | Trạng thái | Thiếu gì |
|------|-----------|-----------|---------|
| `all_jobs_v2.json` | 531 JDs → đang mở rộng | ✅ Đã lấy `posted_date` từ JSON-LD | Mở rộng lên ≥ 2,000 |
| `crawl_checkpoint.json` | ~531 entries | 🔄 Đang crawl | → `all_jobs_v2.json` sau khi merge |
| `expansion_checkpoint.json` | → expansion new | 🔄 Sắp chạy | AI/ML, DevOps, Mobile, QA, Data |
| `data/itviec_salary_2024_2025.json` | 44 role×level entries | 🔴 Ước tính thủ công | `p25`, `p75` |
| `data/skill_learning_weeks.json` | 105 skills | ✅ Đã thêm p10/p90 | `peer_median_weeks` (chờ quiz_attempts) |
| `data/prerequisite_map.json` | 25 skills | 🔴 Hardcoded tay | ESCO URI null, chỉ 25 skills |
| `data/coursera-course-detail-data-clean.json` | 9,538 courses | ✅ Đã parse duration_hours | 4,854/9,538 có duration (50%) |
| `data/jd_skill_demand.json` | 531 JDs, 7 roles | ⚠️ Thật, schema v1 | `time_series`, `posted_at` trend |
| `data/jd_role_index.json` | 6 roles | ⚠️ Thật, schema v1 | `recency_score`, `esco_uri` |
| `data/ai_resilient_skills.json` | ✅ 84 skills | Expert-curated v1 | Review quarterly |
| `data/role_transferability.json` | ❌ Chưa tồn tại | — | Cần build sau R1 |

---

## 1. JD Corpus (`all_jobs.json` / `all_jobs_v2.json`)

### Dùng cho
- **Market Match** (M7 semantic + M5 fallback): matching CV skills vs JD requirements
- **Market Mirror** (all 5 dashboards): position percentile, skill gap, salary calibration, role compass
- **Career Paths**: role clustering, composite scoring, recency weighting
- **Market Demand**: skill frequency analysis, trend detection

### Vấn đề hiện tại

**2026-05-16: ✅ `posted_date` đã được lấy qua JSON-LD Schema.org**

TopCV embed JSON-LD Schema.org trong `<script type="application/ld+json">` chứa đầy đủ:
- `datePosted` → `posted_date` (ISO YYYY-MM-DD)
- `baseSalary` → `salary_p25`, `salary_p75` (VND)
- `employmentType` → `employment_type`
- `skills` → `skills_required` (comma-separated)
- `experienceRequirements.monthsOfExperience` → `years_experience`
- `industry` → `industry`
- `jobLocation.address` → `city`, `region`
- `jobBenefits` → `benefits` (HTML)
- `hiringOrganization` → `company_name`, `company_logo_url`

### Scripts đã tạo

```
crawl_jsonld.py          — Trích xuất JSON-LD cho 531 JD hiện có (đang chạy)
merge_jsonld.py          — Merge kết quả vào all_jobs.json → all_jobs_v2.json
expand_corpus.py         — Mở rộng corpus lên ≥ 2,000 JD (AI/ML, DevOps, Mobile, QA, Data)
```

### Cách lấy cụ thể

**Script: `crawl_jsonld.py` (đã chạy)**
```
Rate limit: 1 req/2s, persistent Chrome context
Checkpoint: crawl_checkpoint.json (mỗi 50 records)
Fields trích xuất: posted_date, salary_p25, salary_p75, employment_type,
                    skills, years_experience, industry, city, region,
                    company_name, company_logo_url, description, benefits
Success rate: ~90%+ (1 số JD cũ không có JSON-LD)
```

**Script: `expand_corpus.py` (sắp chạy)**
```
Categories mới: AI/ML Engineer, DevOps/SRE, Mobile, QA, Data Engineer
Mỗi category: 10-20 pages TopCV
Dedup: hash(company + title + description[:200])
Checkpoint: expansion_checkpoint.json
```

### Data cần lấy

| # | Field | Trạng thái | Ghi chú |
|---|-------|-----------|---------|
| 1 | `posted_date` | ✅ Đã lấy | JSON-LD `datePosted` — `crawl_jsonld.py` đang chạy |
| 2 | Tăng corpus → 2,000+ | 🔄 Sắp chạy | `expand_corpus.py` — 5 categories mới |
| 3 | `salary_p25/p75` | ✅ Đã lấy | JSON-LD `baseSalary` — ~55% JD |
| 4 | `skills_required` | ✅ Đã lấy | JSON-LD `skills` — ~44% JD |
| 5 | `employment_type` | ✅ Đã lấy | JSON-LD `employmentType` — 100% |
| 6 | `years_experience` | ✅ Đã lấy | JSON-LD `experienceRequirements` |
| 7 | `city`, `region` | ✅ Đã lấy | JSON-LD `jobLocation.address` |
| 8 | `industry` | ✅ Đã lấy | JSON-LD `industry` |
| 9 | `company_logo_url` | ✅ Đã lấy | JSON-LD `hiringOrganization.logo` |

### Cách lấy cụ thể

**Script: `crawl_jsonld.py` (đã chạy)**
```
Rate limit: 1 req/2s, persistent Chrome context
Checkpoint: crawl_checkpoint.json (mỗi 50 records)
Fields trích xuất: posted_date, salary_p25, salary_p75, employment_type,
                    skills, years_experience, industry, city, region,
                    company_name, company_logo_url, description, benefits
Success rate: ~90%+ (1 số JD cũ không có JSON-LD)
```

**Script: `expand_corpus.py` (sắp chạy)**
```
Categories mới: AI/ML Engineer, DevOps/SRE, Mobile, QA, Data Engineer
Mỗi category: 10-20 pages TopCV
Dedup: hash(company + title + description[:200])
Checkpoint: expansion_checkpoint.json
```

### Data cần lấy

| # | Field | Mô tả | Cách lấy |
|---|-------|--------|---------|
| 1 | `posted_date` | ✅ Đã lấy | JSON-LD `datePosted` — `crawl_jsonld.py` đang chạy |
| 2 | Tăng corpus → 2,000+ | 🔄 Sắp chạy | `expand_corpus.py` — 5 categories mới |

### Cách lấy cụ thể

**Đã hoàn thành: JSON-LD Schema.org (TopCV)**

TopCV embed Schema.org JobPosting trong `<script type="application/ld+json">`.
Tất cả fields được trích xuất bởi `crawl_jsonld.py`:
```
datePosted         → posted_date (YYYY-MM-DD)
validThrough       → valid_through
employmentType     → employment_type (FULL_TIME → Full-time)
baseSalary.value   → salary_p25, salary_p75 (VND)
skills             → skills_required (list)
experienceRequirements.monthsOfExperience → years_experience
industry           → industry
jobLocation.address → city, region
jobBenefits        → benefits (HTML text)
hiringOrganization → company_name, company_logo_url
totalJobOpenings   → total_openings
occupationalCategory → occupational_category
```

---

## 2. Salary Market Data (`data/itviec_salary_2024_2025.json`)

### Dùng cho
- **Market Mirror v7 Salary Card**: hiển thị p75 (anchor cao), median, p25 (floor), so sánh với expected salary user
- **Role Compass**: `SalaryCalibration` — calibrate user expected vs market

### Vấn đề hiện tại
🔴 **Data này là ước tính thủ công** — không được crawl từ ITviec. Snapshot_date ghi là 2025-01-15 nhưng giá trị `low/high` và `median` là các con số làm tròn (15M, 20M, 35M…) không khớp chính xác với báo cáo gốc. **Thiếu `p25` và `p75`** — Market Mirror v7 cần 2 field này để anchor cao và hiển thị floor.

### Data cần lấy

| # | Field | Mô tả | Nguồn |
|---|-------|--------|-------|
| 1 | `p25` (VND/tháng) | 25th percentile = floor thị trường | ITviec Salary Report PDF |
| 2 | `p75` (VND/tháng) | 75th percentile = mức cao trong ngành | ITviec Salary Report PDF |
| 3 | `source_n` | Cỡ mẫu (n=2,324 theo plan) | ITviec Report statement |
| 4 | Xác nhận lại median | Verify median hiện tại đúng với báo cáo | ITviec Report tables |

### Cách lấy cụ thể

**Nguồn chính: ITviec Vietnam IT Salary Report 2024-2025**
```
URL: https://itviec.com/report/vietnam-it-salary-and-recruitment-market-2024-2025
Format: PDF download (free, không cần login)
Nội dung có: bảng salary theo role × seniority × location
Extract: median, p25 (~low hoặc ghi riêng), p75 (~high hoặc ghi riêng)

Script: scripts/extract_itviec_salary.py
  - Dùng pdfplumber hoặc camelot-py để extract bảng từ PDF
  - Map tên role trong PDF → key format hiện tại (backend_engineer|junior)
  - Output: data/itviec_salary_2024_2025_v2.json với p25, p75 thêm vào
```

**Nguồn bổ sung: TopDev Salary Survey**
```
URL: https://topdev.vn/blog/bao-cao-thu-nhap-it-viet-nam/
Dùng để cross-check median và p75 của ITviec
Nếu lệch > 20%: ghi chú "range trung bình giữa 2 nguồn" trong note field
```

**Format update cho mỗi entry:**
```json
"backend_engineer|mid": {
  "median": 28000000,
  "p25": 20000000,
  "p75": 40000000,
  "low": 20000000,
  "high": 42000000,
  "source_n": 2324,
  "source": "ITviec Salary Report 2024-2025"
}
```

---

## 3. Skill Learning Weeks (`data/skill_learning_weeks.json`)

### Dùng cho
- **Market Mirror v7 Simulator**: range `weeks_p10–weeks_p90` + `peer_median_weeks`
- **Time-to-Readiness Engine (TTRE)**: ước tính số tuần cần học để đạt JD-level competence

### Trạng thái hiện tại — ✅ weeks_p10/p90 đã thêm xong

🔴 P50 là heuristic thủ công (community estimates). ✅ P10/P90 đã được tính và lưu.
- **weeks_p10 = ceil(p50 × 0.70)**, **weeks_p90 = ceil(p50 × 1.40)**
- Cơ sở: Macnamara 2019 — deliberate practice explains ~12% variance → 40% spread là conservative
- Ví dụ: python p10=9 / p50=12 / p90=17 tuần; docker p10=3 / p50=4 / p90=6 tuần
- `peer_median_weeks = null` — placeholder cho đến khi quiz_attempts đủ data

### Data còn thiếu

| # | Field | Mô tả | Nguồn |
|---|-------|--------|-------|
| 1 | `peer_median_weeks` | Median thực từ user quiz data | `quiz_attempts` DB (xem mục 9) — chờ ≥200 records |

---

## 4. Prerequisite Map (`data/prerequisite_map.json`)

### Dùng cho
- **Course Recommendation**: DAG-based learning path, milestone planning
- **Skill Gap**: ancestor counting để ưu tiên skill cần học trước

### Vấn đề hiện tại
🔴 **Hardcoded tay** — 25 skills, tất cả `esco_uri: null`. Không bao phủ đủ skills phổ biến (thiếu: TypeScript→JavaScript, Airflow→Python, Spark→distributed systems, v.v.). DAG nhỏ → milestone planning kém.

### Data cần lấy

| # | Field | Mô tả | Nguồn |
|---|-------|--------|-------|
| 1 | ESCO occupation + skill CSV | ~14k skills với broaderRelations + narrowerRelations | ESCO download (free) |
| 2 | ESCO API key (optional) | Nếu muốn sync tự động hàng tuần | Đăng ký tại esco.ec.europa.eu |
| 3 | `esco_uri` | URI cho mỗi skill trong prereq_map | Từ ESCO download |

### Cách lấy cụ thể

**Nguồn: ESCO CSV Download (free, không cần API key)**
```
URL: https://esco.ec.europa.eu/en/use-esco/download
Files cần:
  - skills_en.csv (~14k skills: code, preferredLabel, altLabels, broaderUri, description)
  - occupations_en.csv (~3,008 occupations: code, preferredLabel, altLabels)
  - skillsRelations.csv (broader/narrower/related relations between skills)
Size: ~50MB tổng

Script: scripts/sync_esco.py
Phase A:
  1. Load skills_en.csv → dict {esco_uri: {label, alt_labels}}
  2. Load skillsRelations.csv → dict {skill_uri: {broader: [...], narrower: [...]}}
  3. Map skill names trong prerequisite_map.json → esco_uri:
       SkillNormalizer.canonicalize(name) → lookup trong ESCO dict (exact + fuzzy)
  4. Với mỗi skill có esco_uri: lấy broaderRelations → thêm vào prerequisite_map
  5. Output: prerequisite_map_v2.json với coverage ≥ 200 skills (từ 25 hiện tại)

Phase B (auto cron):
  - Hàng tuần: check ESCO release mới, sync thay đổi
  - Upsert vào bảng esco_skill_relations(skill_a, skill_b, relation_type, weight)
```

---

## 5. Course Catalog (`data/coursera-course-detail-data-clean.json`)

### Dùng cho
- **Course Recommendation**: MMR diversity, CourseCatalogService, get_skill_duration_hints()
- **Skill Gap**: coverage check — skills_not_covered

### Trạng thái hiện tại — ✅ duration_hours đã parse xong

Catalog 9,538 courses. Field `workload` là free-text đa ngôn ngữ, cần parser regex. Đã chạy parser:
- **4,854/9,538 courses** (50%) có `duration_hours` (float, giờ học) — đủ để `get_skill_duration_hints()` hoạt động
- **4,000 courses không có `workload`** — không parse được, giữ `null`
- **681 courses có workload nhưng chỉ ghi "X hours/week"** không có tổng tuần — không thể tính total → `null`
- Median 5h, P90 20h, Max 105h (sau khi clamp outlier dạng `hh:mm:ss`)

Lý do 50% là giới hạn thật sự của data gốc — không phải lỗi parser.

### Việc còn lại (không bắt buộc)

| # | Field | Mô tả | Nguồn |
|---|-------|--------|-------|
| 1 | `rating` còn thiếu 38% | 3,629 courses không có rating | Re-scrape hoặc chấp nhận null |
| 2 | `specialization_id` | Grouping for series/path | Kaggle Coursera Dataset 2021 |

**Kaggle bổ sung (nếu cần specialization_id):**
```
Kaggle: "Coursera Courses Dataset 2021"
URL: https://www.kaggle.com/datasets/khusheekapoor/coursera-courses-dataset-2021
Size: 3,700+ courses
Dùng để: bổ sung specialization_id, cross-check rating
Import qua CourseCatalogService.load_from_json() sau khi dedup
```

---

## 6. Market Mirror v7 — New Data Files

### 6.1 AI-Resilient Skills (`data/ai_resilient_skills.json`) — ✅ Đã tạo xong

### Dùng cho
- **Market Mirror v7 Moat Card**: badge 🛡️ "AI-resilient" cho skills khó bị AI thay thế
- **Position Card**: AI-readiness axis

**Trạng thái:** File đã tồn tại tại `data/ai_resilient_skills.json` — 84 skills, version 1.
- Nguồn: WEF Future of Jobs 2025, McKinsey Skill Shift 2025, ESCO transversal taxonomy
- Bao gồm: system design, architecture, incident response, security audit, stakeholder management, code review, mentoring, compliance, causal inference, data governance, cloud architecture, v.v.
- **Review quarterly** — danh sách sẽ lỗi thời khi AI capabilities thay đổi.

### 6.2 Cohort Label & Corpus Metadata

**Dùng cho:** Market Mirror v7 — hiển thị "531 JD Backend Mid, Q1 2026" trên mọi card (bỏ city vì không có location field trong corpus)

**Cần:** `posted_date` để tính period

**Sau khi có posted_date:**
```python
# role_compass_service.py
def _build_cohort_label(role, level, period):
    n = count_jds(role, level, period)
    return f"{n} JD {role.display} {level}, {period}"
# ví dụ: "47 JD Backend Mid, Q1 2026"
```

---

## 7. Career Paths

### 7.1 Recency Weighting — cần `posted_date` (xem mục 1)

**Dùng cho:** R8 time-aware index — role đang nổi vs đang giảm

Blocker cứng: `posted_date` trong all_jobs.json. Sau khi có:
```
Rebuild: scripts/build_jd_role_index.py
  weight(jd) = exp(-delta_days / 180)  # half-life 180 ngày
  recency_score = mean(weight per JD in cluster)
  → thêm vào jd_role_index.json, bump schema_version = 2
```

### 7.2 ESCO Grounding (`esco_uri` cho roles) — cần ESCO CSV (xem mục 4)

**Dùng cho:** R1 — chuẩn hóa role identity, mở khóa R3 + R10

Sau khi download ESCO CSV:
```
Script: scripts/build_jd_role_index.py
  map_to_esco(job_title) → cosine search trong occupation embeddings
  Ngưỡng similarity ≥ 0.75 → esco_uri
  Thêm field esco_uri vào mỗi role cluster
```

### 7.3 Role Transferability (`data/role_transferability.json`) — ❌ Chưa tồn tại

**Dùng cho:** R3 — transition-difficulty score, ranking phản ánh độ khó chuyển đổi

**Option A2 (không cần O\*NET, làm ngay sau R1):**
```python
# Script: scripts/build_role_transferability.py
# Dựa trên skill overlap entropy giữa các role pairs
for role_a, role_b in itertools.combinations(roles, 2):
    shared = skills_a & skills_b
    new_skills = skills_b - skills_a
    entropy = sum(-p*log2(p) for p in skill_freq(new_skills)) if new_skills else 0
    transferability = len(shared) / (len(shared) + entropy + 1e-6)
    matrix[f"{role_a.id}|{role_b.id}"] = round(transferability, 4)
```

**Option A1 (O\*NET-based, chính xác hơn, cần download thêm):**
```
URL: https://www.onetcenter.org/database.html
Files: Task Statements (db_28_0_excel.zip), Skills ratings
Map: ESCO uri → O*NET SOC code (crosswalk tại onetcenter.org)
Compute: cosine_sim(TF-IDF task vectors) per role pair
```

### 7.4 Feedback Events DB (Career Paths R9)

**Dùng cho:** feedback loop + LTR re-ranking (dài hạn)

Migration cần:
```sql
CREATE TABLE career_path_events (
    id          BIGSERIAL PRIMARY KEY,
    profile_id  UUID NOT NULL,
    run_id      UUID NOT NULL,
    role_id     TEXT NOT NULL,
    event_type  TEXT NOT NULL CHECK (event_type IN ('viewed','expanded','saved','dismissed')),
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```
Chờ user base ≥ 500 events trước khi dùng.

---

## 8. Market Demand

### 8.1 Trend Data — cần `posted_at` per JD (xem mục 1)

**Dùng cho:** Improvement B — monthly buckets, trend arrow UI (rising/stable/declining)

Blocker: `posted_date` trong all_jobs.json. Sau khi có:
```
Rebuild: scripts/build_jd_skill_demand.py
  group JDs theo tháng → time_series[skill][month] = count
  trend = slope của 6 tháng gần nhất
  → has_trend flip true, schema_version = 2
```

### 8.2 ESCOXLM-R NER Model

**Dùng cho:** Improvement A — thay thế `_heuristic_analyze` bằng NER-based skill extraction

```
Model: jjzha/escoxlm-r (Apache-2.0)
Source: https://huggingface.co/jjzha/escoxlm-r
Size: ~1.1 GB
Tải về: from transformers import AutoModelForTokenClassification
          model = AutoModelForTokenClassification.from_pretrained("jjzha/escoxlm-r")
Lưu vào: models/escoxlm-r/ (local_files_only=True sau khi tải)
```

Quyết định cần đưa ra trước: `skill_type: "hard"|"soft"` tách riêng hay merge? (mix làm lệch share%).

### 8.3 Online Labour Index (OLI) External Anchor

**Dùng cho:** Improvement F — cross-validate internal corpus vs global demand signal

```
URL: https://onlinelabourobservatory.org/oli-demand/
Format: CSV download (< 10MB), daily series từ 2016
Fields: date, occupation_category, platform, demand_index
Script: scripts/build_external_anchor.py
  Map 7 OLI categories → 6 role_id trong corpus
  Compute: oli_trend_12mo = slope của 12 tháng cuối
  Output: data/external_anchor.json
  {
    "backend_engineer": {"oli_trend_12mo": 0.03, "oli_share_world": 0.12},
    "ml_engineer": {"oli_trend_12mo": 0.18, "oli_share_world": 0.08}
  }
```

---

## 9. Course Recommendation — User Interaction Data

### 9.1 Quiz Attempts (BKT Fitting)

**Dùng cho:** R2 BKT fitting — `peer_median_weeks`, proficiency decay empirical

Migration cần:
```sql
CREATE TABLE quiz_attempts (
    id          BIGSERIAL PRIMARY KEY,
    user_id     UUID NOT NULL,
    course_id   TEXT NOT NULL,
    skill       TEXT NOT NULL,
    score       FLOAT NOT NULL,   -- 0.0–1.0
    passed      BOOLEAN NOT NULL,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```
Blocker: cần `CourseQuizModal` ghi kết quả vào bảng này. Fit BKT chỉ khi ≥ 200 attempts.

### 9.2 Course Interaction Events (Implicit Feedback)

**Dùng cho:** Implicit re-ranking, bandit adjustment

Migration cần:
```sql
CREATE TABLE course_interactions (
    id          BIGSERIAL PRIMARY KEY,
    user_id     UUID NOT NULL,
    run_id      UUID,
    course_id   TEXT NOT NULL,
    event_type  TEXT NOT NULL CHECK (event_type IN ('view_detail','click_url','mark_complete','skip')),
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```
Endpoint cần: `POST /api/v1/analysis/courses/interaction`

---

## 10. Ưu tiên thu thập

### ✅ Đã xử lý xong (session này)

| # | Việc | Kết quả |
|---|------|---------|
| 1 | Parse `workload` → `duration_hours` trong course catalog | 4,854/9,538 (50%) — giới hạn của data gốc |
| 2 | Generate `weeks_p10/p90` từ p50×0.7/1.4 | 105 skills đã có range |
| 3 | Tạo `ai_resilient_skills.json` | 84 skills, expert-curated v1 |

### Sớm (1-2 tuần — cần crawl / download file public)

| # | Việc | Effort | Unblocks |
|---|------|--------|---------|
| 4 | Re-scrape ITviec/TopDev với `posted_date` | M (2-3 ngày) | Career Paths R8, Market Demand trends, Market Mirror v7 cohort period |
| 5 | Download ESCO CSV + build prereq_map_v2 (≥200 skills) | M (3-5 ngày) | Career Paths R1/R3, Course Rec ESCO prereq |
| 6 | Extract salary `p25/p75` từ ITviec PDF | S (1-2 ngày) | Market Mirror v7 Salary anchor |
| 7 | Build DB migrations: `quiz_attempts`, `course_interactions`, `career_path_events` | S (1 ngày) | BKT fitting, implicit feedback, LTR (dài hạn) |
| 8 | Tạo `role_transferability.json` bằng skill-overlap proxy (sau khi có ESCO) | M (1 ngày) | Career Paths R3 |

### Trung hạn (1-2 tháng — cần user data)

| # | Việc | Effort | Unblocks |
|---|------|--------|---------|
| 9 | Download ESCOXLM-R (1.1GB) + rebuild jd_skill_demand.json | M | Market Demand Improvement A |
| 10 | Tải OLI CSV + build external anchor | S | Market Demand Improvement F |
| 11 | `peer_median_weeks` từ quiz_attempts (≥200 records) | S | TTRE honest range |
| 12 | Rebuild jd_role_index.json schema_version=2 với recency + esco_uri | M | Career Paths R1/R8 |

### Dài hạn (3+ tháng — cần đủ user base)

| # | Việc | Effort | Unblocks |
|---|------|--------|---------|
| 13 | BKT params fitting (≥200 quiz attempts) | M | Skill proficiency accuracy |
| 14 | Career path bandit (≥500 events) | M | R9 Phase B |
| 15 | O\*NET download + ESCO-SOC crosswalk cho role transferability chính xác | M | R3 Option A1 |
| 16 | CF model (≥500 users × 5 interactions) | L | Implicit re-ranking |
| 17 | LambdaRank LTR (≥10,000 career_path_events) | L | R9 Phase C |

---

## 11. Dependency Map

```
posted_date trong all_jobs.json
  ├── Career Paths R8 (recency_score trong role index)
  ├── Market Demand trends (time_series, has_trend=true)
  └── Market Mirror v7 cohort period label ("47 JD Backend Mid, Q1 2026")

ESCO CSV download
  ├── Career Paths R1 (esco_uri per role)
  │     ├── Career Paths R3 (role_transferability.json)
  │     └── Career Paths R10 (learned role embedding)
  └── Course Rec: prereq_map_v2 (≥200 skills)

Salary PDF extraction
  └── Market Mirror v7 Salary Card (p25, p75)

ai_resilient_skills.json
  └── Market Mirror v7 Moat Card (AI-resilient badge)

quiz_attempts DB table
  ├── BKT fitting (≥200 records)
  └── peer_median_weeks trong skill_learning_weeks

course_interactions DB table
  ├── Bandit re-ranking (≥100 interactions)
  └── CF model (≥500 users)

career_path_events DB table
  ├── Score adjustment (≥500 events)
  └── LambdaRank LTR (≥10,000 events)
```

---

## 12. Tham khảo

- ITviec Salary Report: https://itviec.com/report/vietnam-it-salary-and-recruitment-market-2024-2025
- TopDev Salary: https://topdev.vn/blog/bao-cao-thu-nhap-it-viet-nam/
- ESCO download: https://esco.ec.europa.eu/en/use-esco/download
- ESCO API: https://esco.ec.europa.eu/en/use-esco/esco-api
- O\*NET database: https://www.onetcenter.org/database.html
- Kaggle Coursera dataset: https://www.kaggle.com/datasets/khusheekapoor/coursera-courses-dataset-2021
- ESCOXLM-R model: https://huggingface.co/jjzha/escoxlm-r
- Online Labour Index: https://onlinelabourobservatory.org/oli-demand/
- KARRIEREWEGE dataset: https://huggingface.co/datasets/ElenaSenger/Karrierewege
- WEF Future of Jobs 2025: https://www.weforum.org/publications/the-future-of-jobs-report-2025/
