import argparse
import os
import sys
from typing import List, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

DEFAULT_SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
Tone: helpful, factual, concise.
Only answer using the uploaded docs.
Max 5 bullet points; else link to the doc.
Cite up to 3 "Article URL:" lines per reply."""


def resolve_store_name(client: genai.Client, explicit_store: Optional[str]) -> str:
    if explicit_store:
        return explicit_store

    env_store = os.getenv("FILE_SEARCH_STORE")
    if env_store:
        return env_store

    stores = list(client.file_search_stores.list())
    if not stores:
        raise RuntimeError(
            "No File Search store found. Set FILE_SEARCH_STORE or pass --store fileSearchStores/..."
        )
    return stores[0].name


def print_citations(response) -> None:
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
        uri = getattr(ctx, "uri", None)
        label = f"{title} ({uri})" if uri else title
        if label not in seen:
            seen.append(label)

    if seen:
        print("\nSources:")
        for item in seen[:3]:
            print(f"  - {item}")


def ask_once(
    client: genai.Client,
    model: str,
    store_name: str,
    system_prompt: str,
    history: List[types.Content],
    question: str,
) -> str:
    contents = history + [
        types.Content(role="user", parts=[types.Part.from_text(text=question)])
    ]

    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        tools=[
            types.Tool(
                file_search=types.FileSearch(
                    file_search_store_names=[store_name]
                )
            )
        ],
    )

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=config,
    )

    answer = response.text or ""
    history.append(types.Content(role="user", parts=[types.Part.from_text(text=question)]))
    history.append(types.Content(role="model", parts=[types.Part.from_text(text=answer)]))
    return answer, response


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Interactive CLI chat against a Gemini File Search store.")
    parser.add_argument("--store", help="File Search store name (e.g. fileSearchStores/...)")
    parser.add_argument("--model", default=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--system", help="Initial system prompt text")
    parser.add_argument("--system-file", help="Path to a file containing the initial system prompt")
    parser.add_argument("--ask", help="Single non-interactive question (prints answer + exits)")
    args = parser.parse_args()

    api_key = os.getenv("API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: Set API_KEY (or GEMINI_API_KEY).", file=sys.stderr)
        sys.exit(1)

    if args.system_file:
        system_prompt = open(args.system_file, encoding="utf-8").read().strip()
    elif args.system:
        system_prompt = args.system.strip()
    else:
        system_prompt = DEFAULT_SYSTEM_PROMPT

    client = genai.Client(api_key=api_key)
    store_name = resolve_store_name(client, args.store)
    history: List[types.Content] = []

    if args.ask:
        answer, response = ask_once(client, args.model, store_name, system_prompt, history, args.ask)
        print(answer)
        print_citations(response)
        return

    print(f"Store: {store_name} | Model: {args.model}")
    print("Commands: /system <prompt> | /system-file <path> | /show-system | /clear | /exit")

    while True:
        try:
            line = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break

        if not line:
            continue
        if line in ("/exit", "/quit"):
            break
        if line == "/clear":
            history.clear()
            print("[History cleared]")
            continue
        if line == "/show-system":
            print(f"\n[System Prompt]\n{system_prompt}")
            continue
        if line.startswith("/system "):
            system_prompt = line[len("/system "):].strip()
            print("[System prompt updated]")
            continue
        if line.startswith("/system-file "):
            path = line[len("/system-file "):].strip()
            with open(path, encoding="utf-8") as f:
                system_prompt = f.read().strip()
            print(f"[System prompt loaded from {path}]")
            continue

        answer, response = ask_once(client, args.model, store_name, system_prompt, history, line)
        print(f"\nbot> {answer}")
        print_citations(response)


if __name__ == "__main__":
    main()