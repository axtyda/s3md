import os
import sys
from datetime import datetime, timezone
from dotenv import load_dotenv
from scraper import fetch_articles
from uploader import sync_to_gemini


def main() -> None:
    load_dotenv()
    api_key = os.getenv("API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: API_KEY environment variable is required.", file=sys.stderr)
        sys.exit(1)

    max_articles = int(os.getenv("MAX_ARTICLES", "35"))
    print(f"=== OptiBot KB Sync Started: {datetime.now(timezone.utc).isoformat()} ===")

    articles = fetch_articles(limit=max_articles)
    print(f"Fetched {len(articles)} articles.")

    added, updated, skipped, total_chunks = sync_to_gemini(articles, api_key=api_key)

    print("=== Sync Summary ===")
    print(f"Added:   {added}")
    print(f"Updated: {updated}")
    print(f"Skipped: {skipped}")
    print(f"Files Uploaded: {added + updated}")
    print(f"Chunks Embedded (logged): {total_chunks}")
    print("=== Job Completed Successfully ===")


if __name__ == "__main__":
    main()