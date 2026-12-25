from scraper import slugify, clean_html_to_markdown
from uploader import sha256_text, chunk_markdown


def test_slugify():
    assert slugify("How do I add a YouTube video?") == "how-do-i-add-a-youtube-video"


def test_clean_html_strips_scripts_and_keeps_url():
    html = "<script>alert(1)</script><h2>Setup</h2><p>Click <a href='/hc/test'>here</a></p>"
    md = clean_html_to_markdown(html, "Setup Guide", "https://support.optisigns.com/hc/123")
    assert "alert(1)" not in md
    assert "Article URL: https://support.optisigns.com/hc/123" in md
    assert "## Setup" in md
    assert "(/hc/test)" in md


def test_chunking_and_hash():
    text = "a" * 2100
    chunks = chunk_markdown(text, chunk_size=1000, overlap=150)
    assert len(chunks) == 3
    assert sha256_text("abc") == sha256_text("abc")
    assert sha256_text("abc") != sha256_text("abd")