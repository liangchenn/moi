#!/usr/bin/env python3
"""Collect front matter from blog posts, then write what the Makefile needs.

Reads   src/*.md               pages (index, blog, tags); `list: recent|posts|tags` adds a list
        src/posts/*.md|ipynb   blog posts
        src/drafts/*.md|ipynb  only with --drafts (local preview)
        A notebook's metadata lives in a .yaml file of the same name.

Writes  <build>/site.mk             source lists and per-post Pandoc options
        <build>/lists/<page>.html   list included at the end of each page
        <build>/nav/<slug>.html     previous / next links for each post

Front matter is read with Pandoc itself, so no YAML library is needed.
Files are only rewritten when their content changes, so Make rebuilds only
the pages that are affected.
"""

import argparse
import html
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


def write_if_changed(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8")


def as_list(value):
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [s.strip() for s in str(value).split(",") if s.strip()]


def is_true(value) -> bool:
    return value is True or str(value).lower() in ("true", "yes", "1")


class MetaReader:
    """Reads front matter through Pandoc, cached by file modification time."""

    def __init__(self, build: Path):
        self.template = build / "meta.tpl"
        write_if_changed(self.template, "$meta-json$\n")
        self.cache_file = build / "meta-cache.json"
        try:
            self.cache = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}

    def read(self, path: Path, sidecar: Path | None = None) -> dict:
        stamp = [path.stat().st_mtime, sidecar.stat().st_mtime if sidecar else 0]
        hit = self.cache.get(str(path))
        if hit and hit["stamp"] == stamp:
            return hit["meta"]
        cmd = ["pandoc", "-f", "markdown", "-t", "plain", f"--template={self.template}"]
        if path.suffix == ".ipynb":
            # Notebook metadata comes only from the sidecar .yaml file.
            if sidecar:
                cmd.append(f"--metadata-file={sidecar}")
            cmd.append(os.devnull)
        else:
            cmd.append(str(path))
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            sys.exit(
                f"build_index: cannot read front matter of {path}:\n{result.stderr}"
            )
        meta = json.loads(result.stdout or "{}")
        self.cache[str(path)] = {"stamp": stamp, "meta": meta}
        return meta

    def save(self) -> None:
        write_if_changed(
            self.cache_file, json.dumps(self.cache, ensure_ascii=False, indent=1)
        )


def collect(reader: MetaReader, include_drafts: bool):
    folders = [(SRC / "posts", False)]
    if include_drafts:
        folders.append((SRC / "drafts", True))

    posts = []
    for folder, from_drafts in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")) + sorted(folder.glob("*.ipynb")):
            sidecar = path.with_suffix(".yaml") if path.suffix == ".ipynb" else None
            if sidecar and not sidecar.exists():
                sidecar = None
            meta = reader.read(path, sidecar)
            draft = from_drafts or is_true(meta.get("draft"))
            if draft and not include_drafts:
                continue
            posts.append(
                {
                    "slug": path.stem,
                    "src": path.relative_to(ROOT).as_posix(),
                    "sidecar": sidecar,
                    "notebook": path.suffix == ".ipynb",
                    "from_drafts": from_drafts,
                    "draft": draft,
                    "title": str(meta.get("title") or path.stem),
                    "date": str(meta.get("date") or ""),
                    "description": str(meta.get("description") or ""),
                    "tags": as_list(meta.get("tags")),
                    "toc": is_true(meta.get("toc")),
                    "numbered": is_true(meta.get("number-sections")),
                }
            )

    slugs = [p["slug"] for p in posts]
    for s in set(slugs):
        if slugs.count(s) > 1:
            sys.exit(f"build_index: two posts share the name '{s}'")

    # Newest first; undated posts last.
    posts.sort(key=lambda p: (p["date"] != "", p["date"], p["title"]), reverse=True)
    return posts


# ---------------------------------------------------------------- HTML snippets
def esc(s: str) -> str:
    return html.escape(s, quote=True)


def item(p, show_desc=False) -> str:
    badge = ' <span class="badge">草稿</span>' if p["draft"] else ""
    desc = (
        f'<p class="post-desc">{esc(p["description"])}</p>'
        if show_desc and p["description"]
        else ""
    )
    return (
        f'<li><time datetime="{esc(p["date"])}">{esc(p["date"])}</time>'
        f'<div class="post-item"><a href="posts/{esc(p["slug"])}.html">{esc(p["title"])}</a>'
        f"{badge}{desc}</div></li>"
    )


def plain_list(posts) -> str:
    if not posts:
        return '<p class="empty">...</p>\n'
    return '<ul class="post-list">\n' + "\n".join(item(p) for p in posts) + "\n</ul>\n"


def list_by_year(posts) -> str:
    if not posts:
        return plain_list([])
    out, year = [], None
    for p in posts:
        y = p["date"][:4] or "未標日期"
        if y != year:
            if year is not None:
                out.append("</ul>")
            out.append(
                f'<h2 class="list-year" id="y{esc(y)}">{esc(y)}</h2>\n<ul class="post-list">'
            )
            year = y
        out.append(item(p, show_desc=True))
    out.append("</ul>")
    return "\n".join(out) + "\n"


def tag_index(posts) -> str:
    by_tag = defaultdict(list)
    for p in posts:
        for t in p["tags"]:
            by_tag[t].append(p)
    if not by_tag:
        return '<p class="empty">目前還沒有標籤。</p>\n'
    # Cloud: most used first. Sections: alphabetical.
    cloud = " ".join(
        f'<a class="tag" href="#tag-{esc(t)}">{esc(t)}<span class="count">{len(by_tag[t])}</span></a>'
        for t in sorted(by_tag, key=lambda t: (-len(by_tag[t]), t.lower()))
    )
    out = [f'<p class="tag-cloud">{cloud}</p>']
    for t in sorted(by_tag, key=str.lower):
        out.append(f'<h2 class="tag-heading" id="tag-{esc(t)}">#{esc(t)}</h2>')
        out.append(plain_list(by_tag[t]).rstrip())
    return "\n".join(out) + "\n"


def nav(p, posts) -> str:
    i = posts.index(p)
    newer = posts[i - 1] if i > 0 else None
    older = posts[i + 1] if i + 1 < len(posts) else None

    def link(other, cls, label):
        if not other:
            return f'<span class="{cls}"></span>'
        return (
            f'<a class="{cls}" href="{esc(other["slug"])}.html">'
            f'<span class="post-nav-label">{label}</span>{esc(other["title"])}</a>'
        )

    return (
        '<nav class="post-nav" aria-label="文章導覽">\n'
        f"  {link(older, 'post-nav-prev', '← 上一篇')}\n"
        '  <a class="post-nav-back" href="../blog.html">所有文章</a>\n'
        f"  {link(newer, 'post-nav-next', '下一篇 →')}\n"
        "</nav>\n"
    )


# ---------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build", required=True, help="output folder, e.g. .build/site")
    ap.add_argument(
        "--drafts", action="store_true", help="include drafts (local preview)"
    )
    args = ap.parse_args()

    build = (ROOT / args.build).resolve()
    reader = MetaReader(build)
    posts = collect(reader, args.drafts)

    def sources(drafts: bool, notebook: bool) -> str:
        return " ".join(
            p["src"]
            for p in posts
            if p["from_drafts"] == drafts and p["notebook"] == notebook
        )

    mk = [
        "# Generated by scripts/build_index.py. Do not edit.",
        "",
        f"POSTS_MD := {sources(False, False)}",
        f"POSTS_NB := {sources(False, True)}",
        f"DRAFTS_MD := {sources(True, False)}",
        f"DRAFTS_NB := {sources(True, True)}",
        "",
    ]

    # Per-post Pandoc options, and the previous/next links.
    for p in posts:
        nav_file = build / "nav" / f"{p['slug']}.html"
        write_if_changed(nav_file, nav(p, posts))
        opts = [f"--include-after-body={nav_file}"]
        if p["toc"]:
            opts.append("--toc")
        if p["numbered"]:
            opts.append("--number-sections")
        if p["sidecar"]:
            opts.append(f"--metadata-file={p['sidecar']}")
        if p["draft"]:
            opts.append("-M draft=true")
        mk.append(f"OPTS.{p['slug']} := " + " ".join(opts))

    # Lists for the top-level pages.
    for page in sorted(SRC.glob("*.md")):
        meta = reader.read(page)
        kind = str(meta.get("list") or "")
        if kind == "recent":
            body = plain_list(posts[: int(str(meta.get("list_limit") or 5))])
        elif kind == "posts":
            body = list_by_year(posts)
        elif kind == "tags":
            body = tag_index(posts)
        else:
            body = ""
        list_file = build / "lists" / f"{page.stem}.html"
        write_if_changed(list_file, body)
        mk.append(f"OPTS.page.{page.stem} := --include-after-body={list_file}")

    reader.save()
    # Always rewrite site.mk (even if unchanged) so Make sees it as up to date.
    (build / "site.mk").write_text("\n".join(mk) + "\n", encoding="utf-8")
    print(
        f"build_index: {len(posts)} posts"
        + (" (drafts included)" if args.drafts else "")
    )


if __name__ == "__main__":
    main()
