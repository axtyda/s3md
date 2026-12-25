import json
import os
from pathlib import Path
from typing import Optional
from google import genai


def resolve_file_search_store(
    client: genai.Client,
    display_name: Optional[str] = None,
    state_path: Path = Path("state.json"),
) -> str:
    # 1. Explicit env/CLI override takes priority
    env_store = os.environ.get("FILE_SEARCH_STORE", "").strip()
    if env_store:
        return env_store

    # 2. Reuse persisted store ID from state.json if present
    state: dict = {}
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}

    saved_store = (state.get("file_search_store") or "").strip()
    if saved_store:
        return saved_store

    # 3. Look up an existing store by display_name
    target_name = (
        display_name
        or os.environ.get("FILE_SEARCH_STORE_DISPLAY_NAME", "optibot-kb").strip()
    )
    for store in client.file_search_stores.list():
        if getattr(store, "display_name", None) == target_name:
            store_name = store.name
            break
    else:
        # 4. Create once if missing
        created = client.file_search_stores.create(
            config={"display_name": target_name}
        )
        store_name = created.name

    # Save for fast future lookups
    state["file_search_store"] = store_name
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return store_name