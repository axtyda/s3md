import argparse
import os
import re
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

SYSTEM_INSTRUCTION = (
    "You are OptiBot, the customer-support bot for OptiSigns.com.\n"
    "- Tone: helpful, factual, concise.\n"
    "- Only answer using the uploaded docs.\n"
    "- Max 5 bullet points; else link to the doc.\n"
    "- Cite up to 3 \"Article URL:\" lines per reply.\n"
    "If the answer is not in the provided documents, say you could not find it "
    "in the knowledge base."
)


def extract_article_url(filename: str, articles_dir: Path) -> Optional[str]:
    path = articles_dir / filename
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"^Article URL:\s*(\S+)", text, flags=re.MULTILINE)
    return match.group(1).strip() if match else None


def print_citations(response, articles_dir: Path, max_sources: int = 3) -> None:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return

    grounding = getattr(candidates[0], "grounding_metadata", None)
    chunks = getattr(grounding, "grounding_chunks", None) or []
    if not chunks:
        return

    seen = []
    for ch in chunks:
        ctx = getattr(ch, "retrieved_context", None)
        if not ctx:
            continue
        title = getattr(ctx, "title", None) or "untitled"
        article_url = extract_article_url(title, articles_dir)
        label = (
            f"Article URL: {article_url}"
            if article_url
            else (getattr(ctx, "uri", None) or title)
        )
        if label not in seen:
            seen.append(label)

    if seen:
        print("\nSources:")
        for item in seen[:max_sources]:
            print(f"  - {item}")


def ask_once(
    client: genai.Client,
    model: str,
    store_name: str,
    question: str,
    articles_dir: Path,
) -> None:
    response = client.models.generate_content(
        model=model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ],
        ),
    )

    print(f"\nbot> {response.text or '(empty response)'}")
    print_citations(response, articles_dir)


def main() -> None:
    load_dotenv(".env")

    parser = argparse.ArgumentParser(
        description="Query the OptiSigns Gemini File Search knowledge base."
    )
    parser.add_argument(
        "--store",
        default=os.environ.get("FILE_SEARCH_STORE", "").strip(),
        help="File Search store resource name (fileSearchStores/...)",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        help="Gemini model name (default: gemini-2.5-flash)",
    )
    parser.add_argument(
        "--articles-dir",
        default="articles",
        help="Local directory containing scraped .md articles (default: articles)",
    )
    parser.add_argument(
        "--ask",
        help="Run a single question and exit",
    )
    args = parser.parse_args()

    api_key = os.environ.get("API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Error: API_KEY is not set in environment or .env")
    if not args.store:
        raise SystemExit(
            "Error: FILE_SEARCH_STORE is not set. Pass --store or set it in .env"
        )

    articles_dir = Path(args.articles_dir)
    client = genai.Client(api_key=api_key)

    if args.ask:
        ask_once(client, args.model, args.store, args.ask, articles_dir)
        return

    print(f"Store: {args.store} | Model: {args.model}")
    print("Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            break

        ask_once(client, args.model, args.store, question, articles_dir)
        print()


if __name__ == "__main__":
    main()