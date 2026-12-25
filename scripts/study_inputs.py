"""Which data files a study read, and which saved version of each: shared by the volatility study scripts (audit of
v0.3.1: their manifests named no input files, and the scripts read the newest copy, so a rerun after a new capture
printed other numbers and nothing said why).

    from study_inputs import add_as_of, recorded
    add_as_of(parser)                                   # adds --data-as-of YYYY-MM-DD
    with recorded("name", argv, a.data_as_of, (this script,), extra=[a.closes]) as run:
        main(argv)

Plain words
- --data-as-of D: every downloaded file is the newest copy saved by the end of the UTC day D (parse.captured_by), so
  the output of a study that ran on D can be printed again after later captures. Without it: the newest copies.
- Every file that the study opens for reading in the data folder ($DEFINEDTARGET_DATA, else <repo>/data) is recorded,
  with its size and SHA-256. Python itself reports each open (sys.addaudithook), so no list is kept by hand and a new
  read cannot be forgotten. The label is the path inside the data folder, which names the capture date; files given on
  the command line (extra) are recorded by name.
- Not recorded: raw/manifest.jsonl (the index of the captures: it grows with each one) and cache/ (tables that the
  code computes from the model).
- Files without dated copies (the listed trade bars, the S&P 500 closes) are the working files: their SHA-256 shows
  whether they changed.
- A study that reads no data file at all stops with an error and writes no manifest.
"""
import os
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from definedtarget.forward import fetch, parse  # noqa: E402
from definedtarget.montecarlo import manifest  # noqa: E402

NOT_DATA = ("raw/manifest.jsonl", "cache/")
_active = [None]                     # the function that receives each path opened for reading, or None
_installed = [False]


def add_as_of(parser):
    parser.add_argument("--data-as-of", type=date.fromisoformat, default=None, metavar="YYYY-MM-DD",
                        help="read the newest copy of each downloaded file saved by the end of this UTC day")


def _hook(event, args):
    see = _active[0]
    if see is None or event != "open":
        return
    path, mode = args[0], args[1]
    if isinstance(path, (str, bytes, os.PathLike)) and not (isinstance(mode, str) and set(mode) & set("wax+")):
        see(os.fsdecode(path))


@contextmanager
def _watch(see):
    """Inside the block, see(path) runs for every file that this process opens for reading. The hook stays installed
    for the life of the process (Python cannot remove one) and does nothing outside a block."""
    if not _installed[0]:
        sys.addaudithook(_hook)
        _installed[0] = True

    def once(path):
        _active[0] = None            # hashing the file opens it again: not a new read
        try:
            see(path)
        finally:
            _active[0] = once
    old, _active[0] = _active[0], once
    try:
        yield
    finally:
        _active[0] = old


@contextmanager
def recorded(name, argv, as_of, scripts, extra=(), seeds=(), settings=None, ignore=()):
    """manifest.run for a study that reads data: the block sees the file versions of `as_of`, and the manifest holds
    every file it read. extra: files outside the data folder (named on the command line). ignore: more prefixes of
    paths in the data folder that are not inputs (a file the study writes). `settings` may be extended in the block."""
    root = fetch.data_dir().resolve()
    outside = {Path(p).resolve() for p in extra}
    settings = {} if settings is None else settings
    settings["data_as_of"] = as_of.isoformat() if as_of else None
    seen = set()
    with manifest.run(name, argv, REPO / "results" / "manifests", REPO, scripts, seeds=seeds, settings=settings) as run:
        def see(path):
            p = Path(path).resolve()
            if p in seen or not p.is_file():
                return
            seen.add(p)
            if p in outside:
                manifest.add_input(run, p.name, p)
            elif root in p.parents:
                rel = p.relative_to(root).as_posix()
                if not rel.startswith(NOT_DATA + tuple(ignore)):
                    manifest.add_input(run, rel, p)
        with parse.captured_by(f"{as_of.isoformat()}T23:59:59Z" if as_of else None), _watch(see):
            yield run
        if not run["inputs"]:
            raise ValueError(f"{name} read no data file: nothing would show which data gave this output")


def newest(name):
    """The manifest record of the newest saved copy of `name` (inside `recorded`: as of its date), or an error that
    says what is missing."""
    recs = parse.saved_versions(None, name)
    if not recs:
        raise FileNotFoundError(f"no copy of {name} was saved by the chosen date in the data folder")
    return recs[-1]
