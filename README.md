# TOP_CV_crawl

Crawler va pipeline xu ly du lieu viec lam IT tu TopCV.

## Chuc nang

- Crawl danh sach viec lam TopCV theo batch trang.
- Crawl/merge JSON-LD tu trang chi tiet viec lam.
- Chuan hoa field ve schema dung cho phan tich hoac database.
- Trich xuat salary, metadata, skill va thong tin cong ty.

## Cai dat

```bash
python -m venv .venv
source .venv/Scripts/activate  # Git Bash/Windows
pip install -r requirements.txt
playwright install chromium
```

Tren PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

## Crawl co ban

```bash
python crawler.py 1 10
```

Hoac chay cac batch mac dinh:

```bash
./run.sh
```

Tren PowerShell:

```powershell
.\run.ps1
```

Neu muon chi dinh Python executable:

```bash
PYTHON=/path/to/python ./run.sh
```

```powershell
$env:PYTHON = ".\.venv\Scripts\python.exe"
.\run.ps1
```

## Pipeline du lieu

`all_jobs.json` la dataset input hien co cho cac buoc enrich/normalize.

```bash
python pipeline.py --all
python pipeline.py --step normalize
python pipeline.py --step extract
python pipeline.py --step merge
```

Mot so output nhu `normalized_jobs.json`, `enriched_text.json`, `final_jobs.json`,
`crawl_checkpoint.json`, `crawl_errors.json` va `recruit_*.json` la file generated
nen khong commit len git.

## Database

Buoc load PostgreSQL doc cac bien moi truong:

- `PGHOST`
- `PGPORT`
- `PGDATABASE`
- `PGUSER`
- `PGPASSWORD`

```bash
python pipeline.py --step db
```
