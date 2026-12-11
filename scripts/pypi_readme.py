#!/usr/bin/env python3
"""Rewrite the README's links to files in this repository as full addresses.

    python scripts/pypi_readme.py OWNER/NAME REF

The README links to files beside it (docs/proofs.md, src/...), which works on
GitHub and nowhere else. The page on PyPI shows the same README, so the release
workflow runs this first: every such link becomes the file's address on GitHub
at the release's tag. Links that are already full addresses, links within the
page, and anything inside a code block are left alone. The README in the
repository is not changed; this edits the copy that is about to be packaged.
"""
import pathlib
import re
import sys

_LINK = re.compile(r"\]\(([^)\s]+)\)")


def rewrite(text: str, repository: str, ref: str) -> str:
    def full(found: re.Match) -> str:
        target = found.group(1)
        if re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*:|#|//)", target):
            return found.group(0)
        path = target[2:] if target.startswith("./") else target
        kind = "tree" if path.split("#")[0].endswith("/") else "blob"
        return f"](https://github.com/{repository}/{kind}/{ref}/{path})"

    out, fenced = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        out.append(line if fenced else _LINK.sub(full, line))
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    readme = pathlib.Path(__file__).resolve().parent.parent / "README.md"
    before = readme.read_text(encoding="utf-8")
    after = rewrite(before, sys.argv[1], sys.argv[2])
    readme.write_text(after, encoding="utf-8")
    print(f"README.md: {sum(a != b for a, b in zip(before.split(chr(10)), after.split(chr(10))))} lines changed")
