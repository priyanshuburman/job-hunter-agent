# 🔍 Job Hunter Agent

**Automated job search agent that finds, filters, and logs qualifying jobs to Google Sheets — so you can focus on applying, not searching.**

Scrapes LinkedIn and Indeed daily, uses a free local LLM to filter jobs matching your experience level, and pushes results to a Google Sheet (or CSV).

## How It Works

```
LinkedIn + Indeed (scrape last 24h, entry-level jobs)
        │
        ▼
   Quick Filter (exclude Senior/Lead/Director etc.)
        │
        ▼
   LLM Filter (Ollama - free, local, no API costs)
   Checks: YOE ≤ your max | Role relevance | Skill match
        │
        ▼
   Google Sheets + CSV (deduplicated, scored, ready-to-apply)
```

## Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/job-hunter-agent.git
cd job-hunter-agent

python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

### 2. Install Ollama (Free Local LLM)

**macOS:**
```bash
brew install ollama
# Or download from https://ollama.com/download
```

**Linux:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**Windows:**
Download from [ollama.com/download](https://ollama.com/download)

Then pull the model:
```bash
ollama pull llama3.1:8b
```

### 3. Configure Your Preferences

Run the interactive setup wizard:
```bash
python setup.py
```

Or manually edit `config.yaml` with your:
- Target roles (e.g., "Software Engineer", "Data Analyst")
- Skills (e.g., "python", "react", "sql")
- Max years of experience
- Preferred locations

### 4. Run

```bash
# Start Ollama (in a separate terminal)
ollama serve

# Run the agent
source venv/bin/activate
python main.py
```

## Output

Jobs are saved to:
- **Google Sheets** (if configured) — shareable, mobile-friendly
- **CSV files** (always) — `output_data/all_jobs_master.csv`

| Column | Description |
|--------|-------------|
| Job Title | Role name |
| Company | Company name |
| Location | City/Remote |
| Source | LinkedIn/Indeed |
| Posted Date | When posted |
| YOE Required | Experience needed (extracted by LLM) |
| Apply Link | Direct link to apply |
| Match Score | 0-100 relevance score |
| Key Requirements | Top requirements from JD |
| Apply Type | Easy Apply or External |
| Status | *You fill this* (Applied/Skipped) |

## Google Sheets Setup (Optional)

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a project → Enable **Google Sheets API** + **Google Drive API**
3. Create a **Service Account** → Keys tab → Add Key → JSON
4. Save the JSON as `credentials/google_service_account.json`
5. Create a Google Sheet (name it in config.yaml)
6. Share that sheet with the service account email (from the JSON file)

Without Sheets configured, jobs are still saved to CSV.

## Configuration Reference

Edit `config.yaml`:

```yaml
profile:
  max_yoe: 2  # Only jobs requiring ≤ 2 years experience

target_roles:
  - "Software Engineer"
  - "Data Analyst"
  - "Product Manager"

preferred_skills:
  - "python"
  - "sql"
  - "javascript"

locations:
  - "Remote"
  - "Bengaluru"
  - "Mumbai"
```

## Tips

- **Run daily** for best results (filters to last 24h only)
- **Add LinkedIn credentials** to `.env` for full JD text (better filtering)
- **Use `llama3.2:3b`** if filtering is too slow (faster, slightly less accurate)
- **Adjust `max_jobs_per_source`** in config if runs take too long

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "Cannot connect to Ollama" | Run `ollama serve` in another terminal |
| LinkedIn blocking | Reduce `max_pages`, increase delays |
| No jobs found | Check internet, disable headless mode |
| Google Sheets auth error | Verify service account JSON and sheet sharing |

## Project Structure

```
├── main.py                  # Entry point - run this
├── setup.py                 # Interactive setup wizard
├── config.yaml              # Your preferences (edit this!)
├── .env                     # Credentials (not committed)
├── requirements.txt         # Python dependencies
├── models/
│   └── job.py               # Job data model
├── scrapers/
│   ├── base_scraper.py      # Shared scraping utilities
│   ├── linkedin_scraper.py  # LinkedIn scraper
│   ├── naukri_scraper.py    # Naukri.com scraper (India)
│   └── indeed_scraper.py    # Indeed scraper
├── filters/
│   └── llm_filter.py        # Ollama-based JD evaluation
├── output/
│   ├── sheets_writer.py     # Google Sheets integration
│   └── csv_writer.py        # CSV fallback output
└── credentials/             # Google service account JSON (you add)
```

## Contributing

PRs welcome! Some ideas:
- Add more job sources (Glassdoor, AngelList, etc.)
- Better bot detection evasion
- Telegram/Slack notifications for new jobs
- Resume tailoring suggestions per job

## License

MIT
