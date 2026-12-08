"""Render README.md to a styled HTML preview for local viewing.

Run from the repository root:
    backend/.venv/bin/python scripts/preview_readme.py
"""

import html
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "README.md").read_text(encoding="utf-8")
# Python-Markdown only parses markdown inside raw HTML blocks when told to.
source = source.replace('<div align="center">', '<div align="center" markdown="1">')

body = markdown.markdown(
    source,
    extensions=["tables", "fenced_code", "toc", "sane_lists", "attr_list", "md_in_html"],
)

body = re.sub(
    r'<pre><code class="language-mermaid">(.*?)</code></pre>',
    lambda m: f'<div class="mermaid">{html.unescape(m.group(1))}</div>',
    body,
    flags=re.S,
)

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Pulse · README</title>
<style>
  :root {{
    --bg: #ffffff; --fg: #1f2328; --muted: #59636e; --line: #d1d9e0;
    --accent: #0969da; --code-bg: #f6f8fa;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; background: var(--bg); color: var(--fg);
    font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  }}
  .markdown-body {{ max-width: 980px; margin: 0 auto; padding: 44px 32px 96px; }}
  .markdown-body > div[align="center"] {{ text-align: center; }}
  h1, h2, h3, h4 {{ line-height: 1.25; margin: 1.6em 0 .6em; font-weight: 600; }}
  h1 {{ font-size: 2.2em; border-bottom: 1px solid var(--line); padding-bottom: .3em; }}
  h2 {{ font-size: 1.55em; border-bottom: 1px solid var(--line); padding-bottom: .3em; }}
  h3 {{ font-size: 1.2em; }}
  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  img {{ max-width: 100%; height: auto; border-radius: 8px; border: 1px solid var(--line); }}
  div[align="center"] img {{ border: 0; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1em 0; font-size: 14px; }}
  th, td {{ border: 1px solid var(--line); padding: 8px 12px; text-align: left; vertical-align: top; }}
  th {{ background: var(--code-bg); }}
  tr:nth-child(2n) td {{ background: #fbfcfd; }}
  code {{ font: 85%/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--code-bg); padding: .15em .35em; border-radius: 5px; }}
  pre {{ background: var(--code-bg); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; overflow: auto; }}
  pre code {{ background: none; padding: 0; }}
  blockquote {{ margin: 1em 0; padding: .2em 1em; color: var(--muted); border-left: 4px solid var(--line); }}
  hr {{ border: 0; border-top: 1px solid var(--line); margin: 2em 0; }}
  details {{ margin: .6em 0 1em; }}
  summary {{ cursor: pointer; }}
  sub {{ color: var(--muted); }}
  .mermaid {{ margin: 1.4em 0; text-align: center; }}
  .mermaid svg {{ max-width: 100%; height: auto; }}
</style>
</head>
<body>
<main class="markdown-body">
{body}
</main>
<script type="module">
  import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
  mermaid.initialize({{ startOnLoad: true, theme: "dark", securityLevel: "loose" }});
</script>
</body>
</html>
"""

out = ROOT / "readme-preview.html"
out.write_text(html, encoding="utf-8")
print(f"wrote {out}")
