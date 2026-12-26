## Setup

1. Clone the repository and install dependencies:
  ```bash
   git clone https://github.com/axtyda/s3md.git
   cd s3md
   pip install -r requirements.txt
  ```
2. Copy `.env.sample` to `.env` and configure:
  ```env
   API_KEY=your_gemini_api_key
   MAX_ARTICLES=35
   GEMINI_MODEL=gemini-3.5-flash-lite
   FILE_SEARCH_STORE=your_file_search_store  # Should be able to find this after running the main.py
  ```

## Running Locally

```bash
python main.py                 # Scrape and sync articles
python main.py --skip-scrape   # Sync existing Markdown files
python main.py --dry-run       # Preview changes without uploading
python ask_cli.py              # Query the knowledge base
```



## Docker

```bash
docker build -t kb-sync-bot .
docker run --rm -e API_KEY="$API_KEY" -e MAX_ARTICLES=35 kb-sync-bot
```

Runs `main.py` once and exits upon completion.

## Railway Scheduled Job

- **Schedule:** Daily at 02:00 UTC (`0 2 `* * *).
- **Sync:** Compares SHA-256 hashes in `state.json` (persistent volume at `/app/data/state.json`) and uploads only new or updated articles.
- **Logs:** [logs.1798215045267.log](docs/logs.1798215045267.log) (exported manually, as Railway does not provide a direct public link to deployment logs).



## Sample Assistant Output

![OptiBot Assistant Screenshot](docs/assistant-screenshot.png)

> **Note:** Unlike OpenAI's Vector Store Playground, Google AI Studio has no native UI for File Search stores, hence the custom `ask_cli.py`.



## Chunking Strategy

- **Article-level files:** Each Zendesk article is stored as a separate Markdown file, preserving its headings and structure.
- **Automatic chunking:** Gemini File Search handles splitting, embedding, and indexing during ingestion. No manual text chunking is required.

