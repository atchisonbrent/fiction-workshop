#!/usr/bin/env python3
"""Write working/manuscript.md from working/chapters/*.md.

The validator rejects an aggregate that does not equal the chapter files joined
in assembly order, and the release tool freezes that same assembly. Regenerating
the aggregate by hand is therefore a step that can only be done one way; this
command does it, or with ``--check`` reports whether it needs doing.

It reads and writes only inside the story's ``working`` directory, and it never
touches a release tree.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate_story import assemble_manuscript, chapter_files  # noqa: E402


def assemble(story: Path, *, check: bool) -> tuple[bool, int, int]:
    """Return (changed, chapter count, word count); write unless ``check``."""
    chapters = chapter_files(story)
    if not chapters:
        raise ValueError("no chapter files in working/chapters; nothing to assemble")
    manuscript = story / "working" / "manuscript.md"
    if manuscript.is_symlink():
        raise ValueError("working/manuscript.md must be a real file, not a symlink")
    text = assemble_manuscript(chapters)
    current = manuscript.read_text(encoding="utf-8") if manuscript.exists() else None
    changed = current != text
    if changed and not check:
        handle, temporary = tempfile.mkstemp(
            dir=manuscript.parent, prefix=".manuscript-", suffix=".tmp"
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
                stream.write(text)
            os.replace(temporary, manuscript)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    return changed, len(chapters), len(text.split())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("story", type=Path)
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; exit 1 if working/manuscript.md is missing or stale",
    )
    args = parser.parse_args(argv)
    story = args.story.resolve()
    try:
        changed, count, words = assemble(story, check=args.check)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if args.check:
        if changed:
            print(f"stale: working/manuscript.md differs from its {count} chapters")
            return 1
        print(f"current: {count} chapters, {words} words")
        return 0
    state = "wrote" if changed else "unchanged"
    print(f"{state}: working/manuscript.md ({count} chapters, {words} words)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
