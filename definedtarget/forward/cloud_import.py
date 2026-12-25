"""Bring the cloud routines' captures (a local clone of the private capture repository) into the local data folder.

The cloud routines write into the capture repository:
- `roundhill/`: a data root of its own (`raw/manifest.jsonl` plus `raw/<source>/<UTC date>/<file>`), written by
  `roundhill.capture_all` and `cboe_flex.capture_all` exactly as on this computer.
- `tradingview/spx_dec2029_calls/<read time UTC>.json`: each TradingView reply, unchanged.
- `tradingview/spx_strips/<read time UTC>.json`: each reply of the three-expiry strike grid (H20, H21), unchanged.

`import_files` copies every file the cloud saved into the local data root and appends its manifest record (marked
"via": "cloud"); `import_quotes` files each reply through `listed.store`, with the read time from its file name, so
protocol P2's window check is the same one used locally. Both are safe to run again: nothing is copied twice and
nothing local is overwritten. A reply that cannot be read is refused on its own, and a reply whose table could not be
written is filed by the next import; the others go on.
"""
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import fetch, listed, strips

CLOUD_DATA = "roundhill"                                   # the cloud routines' data root inside the repository
QUOTES_DIR = Path("tradingview") / "spx_dec2029_calls"
STRIPS_DIR = Path("tradingview") / "spx_strips"


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_relative(path_text, *roots):
    """True if a manifest path is relative, has no '..' part, and resolves inside every given root (symlinks too)."""
    rel = Path(path_text)
    if rel.is_absolute() or rel.anchor or ".." in rel.parts or not rel.parts:
        return False
    # Windows device names (NUL, CON, COM1 ...) and ':' (alternate data streams) are never data files (audit B10e)
    if any(":" in part or part.split(".")[0].upper() in WINDOWS_DEVICES for part in rel.parts):
        return False
    for base in roots:
        base = Path(base).resolve()
        try:
            (base / rel).resolve().relative_to(base)
        except ValueError:
            return False
    return True


def import_files(capture_repo, root=None):
    """Copy files the cloud saved into the local data root. Returns counts: imported, already, refused."""
    cloud_root = Path(capture_repo) / CLOUD_DATA
    root = fetch.data_dir(root)
    local = fetch.read_manifest(root)
    seen = {(r["url"], r["fetched_utc"]) for r in local}
    counts = {"imported": 0, "already": 0, "refused": 0}
    for rec in fetch.read_manifest(cloud_root):
        if rec.get("result") != "saved" or "path" not in rec:
            continue                                       # errors and "unchanged" add no data
        if (rec["url"], rec["fetched_utc"]) in seen:
            counts["already"] += 1
            continue
        if not safe_relative(rec["path"], cloud_root, root):
            counts["refused"] += 1                         # absolute, '..' or outside a data root (external audit A13)
            continue
        src = cloud_root / rec["path"]
        if not src.exists() or _sha256(src) != rec.get("sha256"):
            counts["refused"] += 1                         # missing or altered: never import it
            continue
        dst_rel = Path(rec["path"])
        dst = root / dst_rel
        n = 1
        while dst.exists() and _sha256(dst) != rec["sha256"]:   # a different local copy: keep both, never overwrite
            dst_rel = dst_rel.with_name(f"{Path(rec['path']).stem}__cloud{'' if n == 1 else n}{dst_rel.suffix}")
            dst = root / dst_rel
            n += 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copyfile(src, dst)
        fetch._append_manifest(root, {**rec, "path": dst_rel.as_posix(), "via": "cloud"})
        seen.add((rec["url"], rec["fetched_utc"]))
        counts["imported"] += 1
    return counts


def _import_replies(folder, store, root):
    """[store() summary of each reply filed now, or {"file", "refused": why}]. One bad file never stops the later ones
    (audit of v0.3.1, S5-4)."""
    out = []
    for path in sorted(folder.glob("*.json")):
        try:
            read_utc = datetime.strptime(path.stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            s = store(path.read_text(encoding="utf-8"), read_utc, root=root)
        except ValueError as err:                              # a bad name, or a reply that is no reply
            out.append({"file": path.name, "refused": str(err)})
            continue
        except (KeyError, TypeError, AttributeError) as err:   # a reply with a shape no capture has had
            out.append({"file": path.name, "refused": f"unexpected content ({type(err).__name__}: {err})"})
            continue
        except OSError as err:                                 # the table is open in another program, the disk is full
            out.append({"file": path.name, "refused": f"not filed ({type(err).__name__}: {err.strerror}); close the "
                                                      "tables and import again"})
            continue
        if s["new"]:
            out.append(s)
    return out


def import_quotes(capture_repo, root=None):
    """File each cloud TradingView reply through listed.store. Returns a list of store() summaries for new ones."""
    return _import_replies(Path(capture_repo) / QUOTES_DIR, listed.store, root)


def import_strips(capture_repo, root=None):
    """File each cloud reply of the three-expiry grid through strips.store (same rules as import_quotes)."""
    return _import_replies(Path(capture_repo) / STRIPS_DIR, strips.store, root)
