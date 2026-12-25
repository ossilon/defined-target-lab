#!/usr/bin/env python3
"""Run every test. From target_funds/:   py tests\\run_tests.py         (must end with "0 failure(s)")

Optional: name parts to run a subset, e.g.  py tests\\run_tests.py kernel   (runs test_kernel.py only).
Optional: --jobs N runs the test files in N processes at the same time, e.g.  py tests\\run_tests.py --jobs 6.

What it does
1. Imports each tests/test_*.py in name order. Their test code runs on import and records results through
   tests/_harness.py (see its docstring for the contract).
2. Imports each tests/*_local.py (local cross-checks against private sibling folders; git-ignored, so absent
   in a public copy). If there are none it prints "local cross-check: skipped (file absent)".
3. Prints "N failure(s)" and exits with code 1 if anything failed (so scripts and CI can stop on it).

With --jobs N
- Each test file runs in a process of its own (one file, one process), at most N at a time. The files that take
  longest start first. The output of a file is printed in one piece when that file ends.
- Each process hands its list of failures back in a small file. The total is the sum. A process that ends without that
  list (a crash of Python itself) counts as one failure more than the FAIL lines it printed, so a crash can never look
  like a pass. So does a process whose exit code does not agree with its list.

In both modes a test file that calls sys.exit counts as one failure, and a name that matches no file is an error.
- numba gets an equal share of the processor's threads in each process, unless NUMBA_NUM_THREADS is set.
"""
import importlib
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))
import _harness  # noqa: E402  (also puts the repository root on sys.path)

# Files that take longest, slowest first (from the logs of serial runs in December 2026): --jobs starts them first, so
# none runs alone at the end. A file missing here only starts later.
SLOWEST = ("test_vol_twofactor", "test_xxdynamics", "test_mc_coverage", "test_fc2", "test_verdicts", "test_xxpaths",
           "test_vol_properties", "test_vol_stochvol", "test_vol_varswap", "test_vol_pricetable", "test_forecast",
           "test_vol_errors", "test_lookahead")


def run_module(path):
    """Import one test module; a crash during import counts as one failure, and the run carries on."""
    print(f"\n===== {path.name} =====")
    t0 = time.perf_counter()
    try:
        importlib.import_module(path.stem)
    except (Exception, SystemExit):  # noqa: BLE001 - a file that calls sys.exit has not run to its end
        print(traceback.format_exc())
        _harness.check(f"{path.name} ran to the end without crashing", False, "see traceback above")
    print(f"----- {path.name}: {time.perf_counter() - t0:.2f} s")


def child(name, result):
    """One test file in this process (started by run_parallel): run it, then write its failures to `result`."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")       # the parent reads a pipe as UTF-8
    run_module(TESTS / name)
    Path(result).write_text(json.dumps(_harness.failures), encoding="utf-8")
    return 1 if _harness.failures else 0


def run_one(path, folder, env):
    """(file, its output, its failures) from a process of its own."""
    result = Path(folder) / f"{path.stem}.json"
    flags = ["-I"] if sys.flags.isolated else []
    p = subprocess.run([sys.executable, *flags, "-u", str(TESTS / "run_tests.py"), "--child", path.name, str(result)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    text = p.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    try:
        failed = json.loads(result.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        failed = None
    if failed is None or p.returncode != (1 if failed else 0):
        printed = [line[5:] for line in text.splitlines() if line.startswith("FAIL ")] if failed is None else failed
        failed = printed + [f"{path.name}: its process ended early (exit code {p.returncode})"]
        text += f"FAIL {failed[-1]}\n"
    return path, text, failed


def run_parallel(paths, jobs):
    """Every file in `paths`, at most `jobs` at a time. Returns all failures, in file order."""
    env = dict(os.environ)
    env.setdefault("NUMBA_NUM_THREADS", str(max(1, (os.cpu_count() or 1) // jobs)))
    first = {name: i for i, name in enumerate(SLOWEST)}
    queue = sorted(paths, key=lambda p: (first.get(p.stem, len(first)), p.name))
    failed = {}
    with tempfile.TemporaryDirectory(prefix="tests_", ignore_cleanup_errors=True) as folder, \
            ThreadPoolExecutor(max_workers=jobs) as pool:
        for done in as_completed([pool.submit(run_one, p, folder, env) for p in queue]):
            path, text, failed[path] = done.result()
            sys.stdout.flush()
            sys.stdout.buffer.write(text.encode(sys.stdout.encoding or "utf-8", errors="replace"))
            sys.stdout.flush()
    return [f for path in paths for f in failed[path]]


def jobs_option(argv):
    """(selectors, N or None) from the command line: --jobs N or --jobs=N."""
    rest, jobs, words = [], None, iter(argv)
    for word in words:
        if word == "--jobs" or word.startswith("--jobs="):
            value = word[7:] if "=" in word else next(words, "")
            if not value.isdigit() or int(value) < 1:
                sys.exit(f"--jobs needs a whole number of 1 or more, got {value!r}")
            jobs = int(value)
        elif word.startswith("-"):
            sys.exit(f"unknown option {word}")
        else:
            rest.append(word)
    return rest, jobs


def main_parallel(selectors, jobs):
    t0 = time.perf_counter()
    paths = [p for pattern in ("test_*.py", "*_local.py") for p in sorted(TESTS.glob(pattern))
             if not selectors or any(s in p.stem for s in selectors)]
    if not paths:
        sys.exit(f"no test file matches {' '.join(selectors)}")
    if not selectors and not any(TESTS.glob("*_local.py")):
        print("local cross-check: skipped (file absent)")
    failed = run_parallel(paths, jobs)
    if failed:
        print("\nFailed:\n  " + "\n  ".join(failed))
    print(f"\ntotal time {time.perf_counter() - t0:.1f} s ({len(paths)} files, {jobs} at a time)")
    print(f"\n{len(failed)} failure(s)")
    return 1 if failed else 0


def main(selectors):
    def wanted(p):
        return not selectors or any(s in p.stem for s in selectors)

    t0 = time.perf_counter()
    paths = [p for p in sorted(TESTS.glob("test_*.py")) if wanted(p)]
    local = [p for p in sorted(TESTS.glob("*_local.py")) if wanted(p)]
    if not paths and not local:
        sys.exit(f"no test file matches {' '.join(selectors)}")
    for path in paths:
        run_module(path)
    if local:
        for path in local:
            run_module(path)
    elif not selectors:
        print("\nlocal cross-check: skipped (file absent)")

    n = len(_harness.failures)
    if n:
        print("\nFailed:\n  " + "\n  ".join(_harness.failures))
    print(f"\ntotal time {time.perf_counter() - t0:.1f} s")
    print(f"\n{n} failure(s)")
    return 1 if n else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        sys.exit(child(*sys.argv[2:]))
    names, n_jobs = jobs_option(sys.argv[1:])
    sys.exit(main_parallel(names, n_jobs) if n_jobs else main(names))

