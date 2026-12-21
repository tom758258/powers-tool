"""Generate the offline Help bundle from canonical Markdown sources."""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import posixpath
from urllib.parse import unquote
import re
import shutil
from pathlib import Path

import markdown
from markdown.extensions.toc import TocExtension, slugify_unicode


REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = REPO_ROOT / "docs" / "help" / "template.html"
CSS_SOURCE_PATH = REPO_ROOT / "docs" / "help" / "help.css"

SOURCES = (
    ("docs/cli/USER_GUIDE.md", "cli.html", "en"),
    ("docs/cli/USER_GUIDE.zh-TW.md", "cli.zh-TW.html", "zh-TW"),
    ("docs/webui/USER_GUIDE.md", "webui.html", "en"),
    ("docs/webui/USER_GUIDE.zh-TW.md", "webui.zh-TW.html", "zh-TW"),
    ("docs/core/supported-models.md", "supported-models.html", "en"),
    (
        "docs/core/supported-models.zh-TW.md",
        "supported-models.zh-TW.html",
        "zh-TW",
    ),
)

LINK_TARGETS = {
    "../core/supported-models.md": "supported-models.html",
    "../core/supported-models.zh-TW.md": "supported-models.zh-TW.html",
}


def extract_h1_title(markdown_text: str) -> str:
    match = re.search(r"^# (.+)$", markdown_text, flags=re.MULTILINE)
    if not match:
        raise SystemExit("Error: no H1 title found in Help Markdown source.")
    return match.group(1).strip()


# Markdown stashes generated fenced code and entities alongside raw tags.
ANCHOR = re.compile(r"""<a(?:\s+(id|name)\s*=\s*("[^"\s<>]+"|'[^'\s<>]+'|[\w.-]+)){1,2}\s*/?>""", re.I)
CODE = re.compile(r'<pre><code(?: class="language-[^"<]*")?>[^<]*</code></pre>\n?')
ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[a-zA-Z][a-zA-Z0-9]+);")


def validate_raw_html(blocks: list[str]) -> None:
    opened = False
    for block in blocks:
        raw = block.strip()
        if CODE.fullmatch(raw) or ENTITY.fullmatch(raw):
            continue
        if raw.lower() == "</a>" and opened:
            opened = False
        elif not opened and ANCHOR.fullmatch(raw):
            names = re.findall(r"\s(id|name)\s*=", raw.lower())
            if len(names) != len(set(names)):
                raise SystemExit("Duplicate Help anchor attribute")
            opened = not raw.endswith("/>")
        else:
            raise SystemExit(f"Unsupported raw HTML in Help: {raw[:80]}")
    if opened:
        raise SystemExit("Unclosed Help anchor")


class HelpLinks(HTMLParser):
    """Inspect rendered destinations, leaving code samples untouched."""

    def __init__(self, content: str) -> None:
        super().__init__()
        self.offsets = [0, *(m.end() for m in re.finditer("\n", content))]
        self.changes: list[tuple[int, int, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            raise SystemExit("Images are not bundled in Help")
        for name, value in attrs:
            if name != "href" or not value:
                continue
            decoded = unquote(value)
            scheme = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", decoded.lstrip())
            if (any(ord(c) <= 32 or ord(c) == 127 for c in value)
                    or any(ord(c) < 32 or ord(c) == 127 for c in decoded)
                    or "\\" in decoded or decoded.lstrip().startswith("/")
                    or (scheme and scheme[1].lower() not in {"https", "http"})):
                raise SystemExit(f"Unsupported Help link: {value}")
            path = re.split(r"[?#]", value, 1)[0]
            normalized = posixpath.normpath(unquote(path)).casefold()
            target = next((v for k, v in LINK_TARGETS.items() if k.casefold() == normalized), None)
            if target and tag == "a":
                line, column = self.getpos()
                match = re.search(r' href="([^"]*)"', self.get_starttag_text())
                if not match:
                    raise SystemExit("Unexpected Markdown link format")
                offset = self.offsets[line - 1] + column
                replacement = html.escape(target + value[len(path):], quote=True)
                self.changes.append((offset + match.start(1), offset + match.end(1), replacement))


def rewrite_help_links(rendered_html: str) -> str:
    parser = HelpLinks(rendered_html)
    parser.feed(rendered_html)
    parser.close()
    for start, end, replacement in reversed(parser.changes):
        rendered_html = rendered_html[:start] + replacement + rendered_html[end:]
    return rendered_html


def render_document(source_path: Path, lang: str, template: str) -> str:
    markdown_text = source_path.read_text(encoding="utf-8")
    converter = markdown.Markdown(extensions=[
        "fenced_code", "tables", "sane_lists", TocExtension(slugify=slugify_unicode),
    ])
    content = converter.convert(markdown_text)
    validate_raw_html(converter.htmlStash.rawHtmlBlocks)
    values = {
        "lang": html.escape(lang, quote=True),
        "title": html.escape(extract_h1_title(markdown_text), quote=True),
        "content": rewrite_help_links(content),
    }
    if any(template.count("{{" + key + "}}") != 1 for key in values):
        raise SystemExit("Expected each Help template placeholder exactly once")
    return re.sub(r"\{\{(lang|title|content)\}\}", lambda match: values[match[1]], template)


def generate(output_dir: Path) -> None:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    token_counts = {token: template.count(token) for token in ("{{lang}}", "{{title}}", "{{content}}")}
    invalid_tokens = [token for token, count in token_counts.items() if count != 1]
    if invalid_tokens:
        raise SystemExit(
            f"Error: template tokens must appear exactly once; invalid: {invalid_tokens}."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    for relative_source, output_name, lang in SOURCES:
        source_path = REPO_ROOT / relative_source
        rendered = render_document(source_path, lang, template)
        (output_dir / output_name).write_text(
            rendered,
            encoding="utf-8",
            newline="\n",
        )

    shutil.copyfile(CSS_SOURCE_PATH, output_dir / "help.css")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate the offline Help bundle from canonical sources."
    )
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    generate(args.output_dir.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
