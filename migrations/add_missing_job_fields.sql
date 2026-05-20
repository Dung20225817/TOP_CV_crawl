-- ============================================================
-- Migration: add_missing_job_fields.sql
-- Mô tả: Thêm các trường còn thiếu vào bảng jobs theo kế hoạch phân tích data gap
-- ============================================================

BEGIN;

-- ──────────────────────────────────────────────
-- 1. Core fields (bắt buộc / ưu tiên cao)
-- ──────────────────────────────────────────────

-- salary: mức lương gốc (text tự do hoặc đã normalize)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS salary TEXT;

-- salary_p25 / salary_p75: phân bố lương (VND)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS salary_p25 BIGINT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS salary_p75 BIGINT;

-- posted_date: ngày đăng tuyển (ISO date)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS posted_date DATE;

-- job_level: cấp bậc (Intern, Junior, Mid-Level, Senior, Lead, Manager…)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS job_level VARCHAR(64);

-- job_type: hình thức làm việc (Full-time, Part-time, Contract, Freelance, Remote)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS job_type VARCHAR(32);

-- years_experience: số năm kinh nghiệm tối thiểu yêu cầu
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS years_experience SMALLINT;

-- skills_required: danh sách kỹ năng (JSON array)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS skills_required JSONB;

-- education_level: bằng cấp tối thiểu (High School, College, University, Master's, PhD)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS education_level VARCHAR(32);

-- languages_required: ngôn ngữ yêu cầu (JSON array)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS languages_required JSONB;

-- remote_policy: chính sách làm việc từ xa (Remote, Hybrid, Onsite)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS remote_policy VARCHAR(16);

-- ──────────────────────────────────────────────
-- 2. Enrichment fields (ưu tiên cao)
-- ──────────────────────────────────────────────

-- application_url: link nộp hồ sơ trực tiếp
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS application_url TEXT;

-- logo_url: URL logo công ty
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS logo_url TEXT;

-- company_industry: ngành công ty
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS company_industry VARCHAR(128);

-- company_size: quy mô công ty (text: "100-500 nhân viên")
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS company_size VARCHAR(64);

-- company_address: địa chỉ công ty
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS company_address TEXT;

-- hiring_post_url: URL bài tuyển dụng gốc trên TopCV (với brand page)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS hiring_post_url TEXT;

-- job_source_platform: nền tảng thu thập (TopCV, VietnamWork, TopDev…)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS job_source_platform VARCHAR(32) DEFAULT 'TopCV';

-- ──────────────────────────────────────────────
-- 3. System-managed fields
-- ──────────────────────────────────────────────

-- updated_at: thời điểm cập nhật gần nhất
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ;

-- acquired_at: thời điểm thu thập ban đầu
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS acquired_at TIMESTAMPTZ;

COMMIT;

-- ============================================================
-- Indexes cho các trường mới (tăng tốc truy vấn phân tích)
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_jobs_salary_range
    ON jobs (salary_p25, salary_p75) WHERE salary_p25 IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_posted_date
    ON jobs (posted_date) WHERE posted_date IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_job_level
    ON jobs (job_level) WHERE job_level IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_job_type
    ON jobs (job_type) WHERE job_type IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_remote_policy
    ON jobs (remote_policy) WHERE remote_policy IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_years_experience
    ON jobs (years_experience) WHERE years_experience IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_education_level
    ON jobs (education_level) WHERE education_level IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_company_industry
    ON jobs (company_industry) WHERE company_industry IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_skills
    ON jobs USING gin(skills_required) WHERE skills_required IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_languages
    ON jobs USING gin(languages_required) WHERE languages_required IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_updated_at
    ON jobs (updated_at) WHERE updated_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_acquired_at
    ON jobs (acquired_at) WHERE acquired_at IS NOT NULL;

COMMENT ON COLUMN jobs.salary IS 'Mức lương hiển thị (text tự do)';
COMMENT ON COLUMN jobs.salary_p25 IS 'Mức lương phân vị 25% (VND)';
COMMENT ON COLUMN jobs.salary_p75 IS 'Mức lương phân vị 75% (VND)';
COMMENT ON COLUMN jobs.posted_date IS 'Ngày đăng tuyển (ISO date)';
COMMENT ON COLUMN jobs.job_level IS 'Cấp bậc: Intern/Fresher/Junior/Mid-Level/Senior/Lead/Manager';
COMMENT ON COLUMN jobs.job_type IS 'Hình thức: Full-time/Part-time/Contract/Freelance/Remote';
COMMENT ON COLUMN jobs.years_experience IS 'Số năm kinh nghiệm tối thiểu yêu cầu';
COMMENT ON COLUMN jobs.skills_required IS 'Danh sách kỹ năng (JSON array)';
COMMENT ON COLUMN jobs.education_level IS 'Bằng cấp: High School/College/University/Master/PhD';
COMMENT ON COLUMN jobs.languages_required IS 'Ngôn ngữ yêu cầu (JSON array)';
COMMENT ON COLUMN jobs.remote_policy IS 'Chính sách từ xa: Remote/Hybrid/Onsite';
COMMENT ON COLUMN jobs.application_url IS 'URL nộp hồ sơ trực tiếp';
COMMENT ON COLUMN jobs.logo_url IS 'URL logo công ty';
COMMENT ON COLUMN jobs.company_industry IS 'Ngành công ty';
COMMENT ON COLUMN jobs.company_size IS 'Quy mô công ty (text)';
COMMENT ON COLUMN jobs.company_address IS 'Địa chỉ công ty';
COMMENT ON COLUMN jobs.hiring_post_url IS 'URL bài tuyển dụng gốc';
COMMENT ON COLUMN jobs.job_source_platform IS 'Nền tảng nguồn: TopCV/TopDev/VietnamWork…';
COMMENT ON COLUMN jobs.updated_at IS 'Thời điểm cập nhật gần nhất';
COMMENT ON COLUMN jobs.acquired_at IS 'Thời điểm thu thập ban đầu';
