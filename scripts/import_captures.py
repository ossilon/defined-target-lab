#!/usr/bin/env python3
"""Import the cloud routines' captures into the local data folder.  From the repository folder:

    py -I scripts\\import_captures.py [path to the local clone of the private capture repository]

Default path: the folder `research-captures` next to this repository. Update the clone first (GitHub Desktop:
Fetch, then Pull). Safe to run any number of times. Prints counts only. The last line says how many option quotes this
run filed, and names a capture whose newest close got none: a reply can be "successful" and empty (audit of v0.3.1,
S5-1). Whether that is an outage is for the daily routine to judge (forward/quotewatch.py gives the STOP; it knows the
early closes and the last test dates). Exit code 1 if a file or a reply was refused.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from definedtarget.forward import cloud_import, listed, strips  # noqa: E402


def filed_line(captures):
    """One line on the option quotes this run filed. captures: [(name, [(close, quoted calls) of each new reply])]."""
    parts, empty = [], []
    for name, replies in captures:
        word = "reply" if len(replies) == 1 else "replies"
        parts.append(f"{name} {sum(n for _, n in replies)} from {len(replies)} new {word}")
        if replies and max(replies)[1] == 0:
            empty.append(f"{name} (close {max(replies)[0]})")
    total = sum(n for _, replies in captures for _, n in replies)
    return (f"option quotes filed now: {total} ({', '.join(parts)})"
            + (f"; WARNING: NO quote for the newest close: {', '.join(empty)}" if empty else ""))


def main(argv):
    clone = Path(argv[0]) if argv else REPO.parent / "research-captures"
    if not (clone / ".git").exists():
        print(f"STOP: no clone of the capture repository at {clone}")
        return 1
    files = cloud_import.import_files(clone)
    quotes = cloud_import.import_quotes(clone)
    grid = cloud_import.import_strips(clone)
    print(f"files: {files['imported']} imported, {files['already']} already here, {files['refused']} refused")
    for g in grid:
        if "refused" in g:
            print(f"strips {g['file']}: REFUSED ({g['refused']})")
        else:
            counts = ", ".join(f"{code} {n}/{len(strips.STRIKES)}" for code, n in g["quoted"].items())
            print(f"strips close {g['close']}: quoted {counts}")
    if not grid:
        print("strips: nothing new")
    for q in quotes:
        if "refused" in q:
            print(f"quotes {q['file']}: REFUSED ({q['refused']})")
        else:
            print(f"quotes close {q['close']}: {'INSIDE' if q['in_window'] else 'outside'} P2's window, "
                  f"{q['quoted']} of {len(listed.STRIKES)} calls quoted")
    if not quotes:
        print("quotes: nothing new")
    print(filed_line([("Dec-2029 calls", [(q["close"], q["quoted"]) for q in quotes if "refused" not in q]),
                      ("strike grid", [(g["close"], sum(g["quoted"].values())) for g in grid if "refused" not in g])]))
    return 1 if files["refused"] or any("refused" in r for r in quotes + grid) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
