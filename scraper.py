import os
import re
from pathlib import Path
from typing import List, Dict
import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md

BASE_URL = "https://support.optisigns.com"
ZENDESK_API = f"{BASE_URL}/api/v2/help_center/en-us/articles.json"
ARTICLES_DIR = Path("articles")


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text).strip("-") or "article"


def clean_html_to_markdown(html_body: str, title: str, url: str) -> str:
    soup = BeautifulSoup(html_body or "", "html.parser")

    # Remove noise (scripts, styles, nav, footers, ads)
    for tag in soup(["script", "style", "nav", "footer", "aside", "iframe"]):
        tag.decompose()

    # Keep relative links working as-is (or leave them intact per spec)
    markdown_body = md(
        str(soup),
        heading_style="ATX",
        code_language_callback=lambda el: el.get("class", [""])[0].replace("language-", "") if el.get("class") else "",
    )
    # Collapse excessive blank lines
    markdown_body = re.sub(r"\n{3,}", "\n\n", markdown_body).strip()

    header = f"# {title}\n\nArticle URL: {url}\n\n---\n\n"
    return header + markdown_body + "\n"


def fetch_articles(limit: int = 35) -> List[Dict]:
    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    articles: List[Dict] = []
    url = f"{ZENDESK_API}?per_page=30&page=1"

    while url and len(articles) < limit:
        resp = requests.get(url, timeout=20)
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("articles", []):
            if item.get("draft"):
                continue
            title = item.get("title", "Untitled")
            slug = slugify(title)
            html_url = item.get("html_url", f"{BASE_URL}/hc/en-us/articles/{item['id']}")
            body_md = clean_html_to_markdown(item.get("body", ""), title, html_url)

            file_path = ARTICLES_DIR / f"{slug}.md"
            file_path.write_text(body_md, encoding="utf-8")

            articles.append({
                "id": str(item["id"]),
                "slug": slug,
                "title": title,
                "url": html_url,
                "updated_at": item.get("updated_at", ""),
                "path": str(file_path),
                "content": body_md,
            })
            if len(articles) >= limit:
                break

        url = data.get("next_page")

    return articles


if __name__ == "__main__":
    limit = int(os.getenv("MAX_ARTICLES", "35"))
    items = fetch_articles(limit=limit)
    print(f"Scraped {len(items)} articles into {ARTICLES_DIR}/")