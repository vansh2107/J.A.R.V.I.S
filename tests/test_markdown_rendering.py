"""Regression tests for Part B: safe Markdown rendering in dashboard/static/chat.html."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

CHAT_HTML = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "chat.html"


def _extract_renderer_js() -> str:
    html = CHAT_HTML.read_text(encoding="utf-8")
    m = re.search(
        r"(function escapeHtml\(s\) \{.*?function renderMarkdown\(rawText\) \{.*?\n  \})",
        html,
        re.DOTALL,
    )
    assert m, "Could not locate Markdown renderer functions in chat.html"
    return m.group(1)


def _run_md(text: str) -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = _extract_renderer_js() + f"\nconsole.log(renderMarkdown({json.dumps(text)}));\n"
    res = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def test_chat_html_uses_markdown_renderer_for_jarvis_only():
    html = CHAT_HTML.read_text(encoding="utf-8")
    assert "bubble.innerHTML = renderMarkdown(text);" in html
    assert "bubble.textContent = text;" in html


def test_markdown_headings_bold_italic_and_lists():
    md = (
        "# Title\n"
        "## Bottom Line\n"
        "### Note\n"
        "- **Claude Max Effort =** Give me the *best* answer.\n"
        "1. First\n"
        "2. Second"
    )
    out = _run_md(md)
    assert "<h1>Title</h1>" in out
    assert "<h2>Bottom Line</h2>" in out
    assert "<h3>Note</h3>" in out
    assert "<ul><li><strong>Claude Max Effort =</strong> Give me the <em>best</em> answer.</li></ul>" in out
    assert "<ol><li>First</li><li>Second</li></ol>" in out


def test_markdown_code_blockquote_hr_table_and_links():
    md = (
        "Use `pip install` here.\n\n"
        "```python\nprint('<script>')\n```\n\n"
        "> Quoted line\n\n"
        "---\n\n"
        "| Aspect | Value |\n"
        "| --- | --- |\n"
        "| Speed | Fast |\n\n"
        "[Docs](https://example.com/docs)"
    )
    out = _run_md(md)
    assert "<code>pip install</code>" in out
    assert "<pre><code>print(&#39;&lt;script&gt;&#39;)</code></pre>" in out
    assert "<blockquote>Quoted line</blockquote>" in out
    assert "<hr>" in out
    assert "<table><thead><tr><th>Aspect</th><th>Value</th></tr></thead>" in out
    assert "<td>Speed</td><td>Fast</td>" in out
    assert '<a href="https://example.com/docs" target="_blank" rel="noopener noreferrer">Docs</a>' in out


def test_markdown_blocks_xss_and_unsafe_protocols():
    md = (
        "<script>alert(1)</script>\n"
        "<img src=x onerror=alert(2)>\n"
        "[bad](javascript:alert(3))\n"
        "[data](data:text/html,<script>alert(4)</script>)"
    )
    out = _run_md(md)
    assert "<script>" not in out
    assert "<img " not in out
    assert "&lt;img src=x onerror=alert(2)&gt;" in out
    assert "javascript:" not in out
    assert "data:text/html" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
