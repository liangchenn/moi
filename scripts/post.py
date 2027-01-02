#!/usr/bin/env python3
"""Start a draft, or move a finished draft to src/posts/.

    post.py new <name> [title]   create src/drafts/<today>-<name>.md
    post.py publish <name>       set the date to today and move the draft, with
                                 the local images it uses, to src/posts/

<name> is the short name ("langevin") or the full one ("2027-01-02-langevin").
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "src" / "drafts"
POSTS = ROOT / "src" / "posts"
DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}-")
IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)|<img[^>]*\ssrc=[\"']([^\"']+)")


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def short(stem: str) -> str:
    return DATE_PREFIX.sub("", stem)


def sources(folder: Path):
    return sorted(folder.glob("*.md")) + sorted(folder.glob("*.ipynb"))


def new(name: str, title: str) -> None:
    name = short(name)
    for folder in (DRAFTS, POSTS):
        for path in sources(folder):
            if short(path.stem) == name:
                sys.exit(f"post: '{name}' already exists: {rel(path)}")
    today = date.today().isoformat()
    path = DRAFTS / f"{today}-{name}.md"
    DRAFTS.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        f"title: {json.dumps(title or name, ensure_ascii=False)}\n"
        f"date: {today}\n"
        "tags: []\n"
        'description: ""\n'
        "---\n\n",
        encoding="utf-8",
    )
    print(f"Created {rel(path)}")


def update_meta(text: str, today: str, sidecar: bool) -> str:
    """Set `date` and drop `draft` in the front matter only."""
    if sidecar:
        start, meta, rest = "", text, ""
    else:
        m = re.match(r"(---[ \t]*\n)(.*?\n)((?:---|\.\.\.)[ \t]*(?:\n|$).*)", text, re.S)
        if not m:
            sys.exit("post: the draft has no front matter (--- ... ---)")
        start, meta, rest = m.groups()
    meta = re.sub(r"^draft:.*(?:\n|$)", "", meta, flags=re.M)
    meta, found = re.subn(r"^date:.*$", f"date: {today}", meta, flags=re.M)
    if not found:
        meta = f"date: {today}\n{meta}"
    return start + meta + rest


def publish(name: str) -> None:
    drafts = sources(DRAFTS)
    found = [p for p in drafts if p.stem == name] or [
        p for p in drafts if short(p.stem) == short(name)
    ]
    if len(found) != 1:
        which = found or drafts
        print(f"post: {'several drafts match' if found else 'no draft named'} '{name}'", file=sys.stderr)
        for p in which:
            print(f"  {p.stem}", file=sys.stderr)
        sys.exit(1)

    src = found[0]
    today = date.today().isoformat()
    stem = f"{today}-{short(src.stem)}"
    text = src.read_text(encoding="utf-8")

    # Work out every move first, so that nothing changes if one is impossible.
    moves = [(src, POSTS / f"{stem}{src.suffix}")]
    meta_file = src
    if src.suffix == ".ipynb":
        meta_file = src.with_suffix(".yaml")
        if not meta_file.exists():
            sys.exit(f"post: missing {rel(meta_file)} (title, date, ...)")
        moves.append((meta_file, POSTS / f"{stem}.yaml"))
    for match in IMAGE.finditer(text):
        ref = match.group(1) or match.group(2)
        image = (DRAFTS / ref).resolve()
        if image.is_file() and DRAFTS in image.parents:
            move = (image, POSTS / image.relative_to(DRAFTS))
            if move not in moves:
                moves.append(move)
    for _, target in moves:
        if target.exists():
            sys.exit(f"post: {rel(target)} already exists, nothing was moved")

    meta = update_meta(
        meta_file.read_text(encoding="utf-8"), today, sidecar=meta_file != src
    )
    meta_file.write_text(meta, encoding="utf-8")
    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
        print(f"Moved {rel(source)} -> {rel(target)}")


def main() -> None:
    args = sys.argv[1:]
    if len(args) < 2 or args[0] not in ("new", "publish") or not args[1]:
        sys.exit("usage: make new name=langevin [title=...]  |  make publish name=langevin")
    command, name = args[:2]
    if not re.fullmatch(r"\w[\w-]*", name):
        sys.exit("post: use only letters, digits, - and _ in name")
    if command == "new":
        new(name, args[2] if len(args) > 2 else "")
    else:
        publish(name)


if __name__ == "__main__":
    main()
