import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from google import genai
from markdownify import markdownify as md

from store_helper import resolve_file_search_store

DEFAULT_ZENDESK_URL = (
    "https://support.optisigns.com/api/v2/help_center/articles.json"
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "article"


def html_to_markdown(html: str) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    converted = md(str(soup), heading_style="ATX")
    return re.sub(r"\n{3,}", "\n\n", converted).strip()


def fetch_articles(base_url: str, max_articles: int) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    url: str | None = base_url
    params: dict[str, Any] | None = {"per_page": 100}

    while url and len(articles) < max_articles:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        payload = resp.json()

        batch = payload.get("articles") or []
        for item in batch:
            articles.append(item)
            if len(articles) >= max_articles:
                break

        url = payload.get("next_page")
        params = None  # next_page already encodes query params

    return articles


def write_markdown_articles(
    articles: list[dict[str, Any]], articles_dir: Path
) -> list[Path]:
    articles_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    seen_names: set[str] = set()

    for art in articles:
        title = (art.get("title") or "Untitled").strip()
        article_url = (art.get("html_url") or "").strip()
        article_id = art.get("id")
        updated_at = (art.get("updated_at") or "").strip()
        body_md = html_to_markdown(art.get("body") or "")

        base_slug = slugify(title)
        filename = f"{base_slug}.md"
        if filename in seen_names and article_id is not None:
            filename = f"{base_slug}-{article_id}.md"
        seen_names.add(filename)

        lines = [f"# {title}", "", f"Article URL: {article_url}"]
        if updated_at:
            lines.append(f"Updated At: {updated_at}")
        lines.extend(["", body_md, ""])

        out_path = articles_dir / filename
        out_path.write_text("\n".join(lines), encoding="utf-8")
        written.append(out_path)

    return written


def wait_for_operation(
    client: genai.Client, op: Any, poll_interval: float = 2.0
) -> Any:
    while not getattr(op, "done", False):
        time.sleep(poll_interval)
        op = client.operations.get(op)
    if getattr(op, "error", None):
        raise RuntimeError(f"File Search operation failed: {op.error}")
    return op


def load_state(state_path: Path) -> dict[str, Any]:
    if not state_path.is_file():
        return {"file_search_store": "", "hashes": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("hashes", {})
            return data
    except json.JSONDecodeError:
        pass
    return {"file_search_store": "", "hashes": {}}


def save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(".tmp")
    tmp_path.write_text(
        json.dumps(state, indent=2, sort_keys=True), encoding="utf-8"
    )
    tmp_path.replace(state_path)


def sync_to_file_search(
    client: genai.Client,
    store_name: str,
    articles_dir: Path,
    state_path: Path,
    state: dict[str, Any],
    dry_run: bool = False,
) -> tuple[int, int, int]:
    hashes: dict[str, str] = state.setdefault("hashes", {})
    md_files = sorted(articles_dir.glob("*.md"))
    disk_names = {p.name for p in md_files}

    # Prune deleted local articles from hash state so re-adding later counts as added
    stale_keys = [name for name in hashes if name not in disk_names]
    for name in stale_keys:
        del hashes[name]

    added = 0
    updated = 0
    skipped = 0

    for md_file in md_files:
        digest = file_sha256(md_file)
        prev_digest = hashes.get(md_file.name)

        if prev_digest == digest:
            skipped += 1
            print(f"Skip unchanged: {md_file.name}")
            continue

        if dry_run:
            if prev_digest is None:
                added += 1
                print(f"[dry-run] Would add: {md_file.name}")
            else:
                updated += 1
                print(f"[dry-run] Would update: {md_file.name}")
            continue

        op = client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=store_name,
            file=str(md_file),
            config={"display_name": md_file.name},
        )
        wait_for_operation(client, op)

        hashes[md_file.name] = digest
        state["file_search_store"] = store_name
        save_state(state_path, state)

        if prev_digest is None:
            added += 1
            print(f"Added: {md_file.name}")
        else:
            updated += 1
            print(f"Updated: {md_file.name}")

    return added, updated, skipped


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape OptiSigns KB articles and delta-sync to Gemini File Search."
    )
    parser.add_argument(
        "--articles-dir",
        default=os.environ.get("ARTICLES_DIR", "articles"),
        help="Directory for scraped Markdown files (default: articles)",
    )
    parser.add_argument(
        "--state-file",
        default=os.environ.get("STATE_FILE", "state.json"),
        help="Path to JSON state file for hashes and store ID (default: state.json)",
    )
    parser.add_argument(
        "--max-articles",
        type=int,
        default=int(os.environ.get("MAX_ARTICLES", "100")),
        help="Maximum articles to scrape per run (default: 100)",
    )
    parser.add_argument(
        "--zendesk-url",
        default=os.environ.get("ZENDESK_ARTICLES_URL", DEFAULT_ZENDESK_URL),
        help="Zendesk Help Center articles endpoint",
    )
    parser.add_argument(
        "--skip-scrape",
        action="store_true",
        help="Sync existing local Markdown files without calling Zendesk",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show which files would be added/updated without mutating the store or state.json",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv(".env")
    args = parse_args()

    api_key = os.environ.get("API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Error: API_KEY is not set in environment or .env")

    articles_dir = Path(args.articles_dir)
    state_path = Path(args.state_file)
    state = load_state(state_path)

    if not args.skip_scrape:
        print(f"Fetching up to {args.max_articles} articles from Zendesk...")
        articles = fetch_articles(args.zendesk_url, args.max_articles)
        written = write_markdown_articles(articles, articles_dir)
        print(f"Wrote {len(written)} Markdown files to {articles_dir}/")

    client = genai.Client(api_key=api_key)
    store_name = resolve_file_search_store(client, state_path=state_path)
    state["file_search_store"] = store_name
    print(f"Using store: {store_name}")

    added, updated, skipped = sync_to_file_search(
        client=client,
        store_name=store_name,
        articles_dir=articles_dir,
        state_path=state_path,
        state=state,
        dry_run=args.dry_run,
    )

    if not args.dry_run:
        save_state(state_path, state)

    print(f"Sync complete: added={added}, updated={updated}, skipped={skipped}")


if __name__ == "__main__":
    main()