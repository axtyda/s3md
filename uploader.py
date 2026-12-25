import hashlib
import json
from pathlib import Path
from typing import Dict, List, Tuple
from google import genai

STATE_FILE = Path("state.json")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_markdown(text: str, chunk_size: int = 1000, overlap: int = 150) -> List[str]:
    """Fixed-size sliding window chunker for counting/logging embedded chunks."""
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


def load_state() -> Dict[str, Dict]:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: Dict[str, Dict]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def sync_to_gemini(articles: List[Dict], api_key: str) -> Tuple[int, int, int, int]:
    client = genai.Client(api_key=api_key)
    state = load_state()

    added = 0
    updated = 0
    skipped = 0
    total_chunks = 0

    for art in articles:
        art_id = art["id"]
        content_hash = sha256_text(art["content"])
        prev = state.get(art_id)

        if prev and prev.get("hash") == content_hash:
            skipped += 1
            continue

        # If updated, remove the old remote file if it exists
        if prev and prev.get("gemini_file_name"):
            try:
                client.files.delete(name=prev["gemini_file_name"])
            except Exception as e:
                print(f"[WARN] Could not delete old file {prev['gemini_file_name']}: {e}")

        # Upload Markdown file via Gemini Files API
        uploaded = client.files.upload(file=art["path"])
        chunks = chunk_markdown(art["content"])
        total_chunks += len(chunks)

        if prev is None:
            added += 1
            action = "ADDED"
        else:
            updated += 1
            action = "UPDATED"

        state[art_id] = {
            "slug": art["slug"],
            "url": art["url"],
            "hash": content_hash,
            "updated_at": art["updated_at"],
            "gemini_file_name": uploaded.name,
            "chunks": len(chunks),
        }
        print(f"[{action}] {art['slug']}.md -> {uploaded.name} ({len(chunks)} chunks)")

    save_state(state)
    return added, updated, skipped, total_chunks