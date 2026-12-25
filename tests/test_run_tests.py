"""tests/run_tests.py itself: does the option --jobs count every failure and every crash?

Judge: a small folder of planted test files with a known number of failures. The real runner and the real harness are
copied beside them and run as a user runs them (a process of their own). One file passes, one fails twice, one raises
on import, one kills its process without a word (os._exit), one leaves through sys.exit(0) after a failure, one prints
characters outside the Windows code page, one passes and then ends its process with exit code 5, and one local file
(x_local.py) fails. The count is worked out by hand: 2 + 1 + 1 + (1 + 1) + 1 + 1 = 8.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _harness import check

HERE = Path(__file__).resolve().parent
HEAD = "from _harness import check\n"
PASS = HEAD + "check('a true statement', True)\n"
PLANTED = {
    "test_a_pass.py": PASS,
    "test_b_two.py": HEAD + "check('first planted failure', False, 'why')\ncheck('fine', True)\n"
                            "check('second planted failure', False)\n",
    "test_c_raise.py": HEAD + "check('before the error', True)\nraise RuntimeError('planted crash')\n",
    "test_d_dead.py": HEAD + "check('before the end', True)\nimport os\nos._exit(3)\n",
    "test_e_exit.py": HEAD + "check('failure before the exit', False)\nimport sys\nsys.exit(0)\n",
    "test_g_code.py": PASS + "import atexit, os\natexit.register(os._exit, 5)\n",
    "x_local.py": HEAD + "check('failure in a local file', False)\n",
    "test_f_text.py": HEAD + "check('symbols \u2264 \U0001d70e \u65e5', True)\n",
}


def run(files, *args):
    """(exit code, output) of the runner on a folder with these test files."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tests = Path(tmp) / "tests"
        tests.mkdir()
        for name in ("run_tests.py", "_harness.py"):
            shutil.copy(HERE / name, tests / name)
        for name, text in files.items():
            (tests / name).write_text(text, encoding="utf-8")
        p = subprocess.run([sys.executable, "-I", str(tests / "run_tests.py"), *args], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        return p.returncode, p.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")


def verdicts(text):
    return re.findall(r"^(\d+) failure\(s\)$", text, re.M)


code, out = run(PLANTED, "--jobs", "3")
check("--jobs 3: two failures, one error, one dead process, one failure with sys.exit(0), one exit code 5, "
      "one local file: 8 failures and exit code 1",
      code == 1 and verdicts(out) == ["8"] and out.rstrip().endswith("8 failure(s)"), (code, verdicts(out), out[-900:]))
summary = out[out.index("\nFailed:"):] if "\nFailed:" in out else ""
check("... the summary names the dead process and the one that passed and then ended with exit code 5",
      "test_d_dead.py: its process ended early (exit code 3)" in summary
      and "test_g_code.py: its process ended early (exit code 5)" in summary, summary)
check("... and the file that left through sys.exit(0)", "test_e_exit.py ran to the end" in summary, summary)
check("... and each planted failure once", all(summary.count(s) == 1 for s in (
    "first planted failure", "second planted failure", "test_c_raise.py ran to the end", "failure before the exit",
    "failure in a local file")),
    summary)
check("... every file ran, and its output is whole", all(out.count(f"===== {n} =====") == 1 for n in PLANTED), out[:900])
code, out = run({"test_a_pass.py": PASS, "test_z_pass.py": PASS}, "--jobs=2")
check("files that pass: 0 failure(s), once, and exit code 0", code == 0 and verdicts(out) == ["0"], (code, out[-300:]))
one = {n: PLANTED[n] for n in ("test_a_pass.py", "test_b_two.py", "test_c_raise.py", "test_e_exit.py", "x_local.py")}
serial, parallel = run(one), run(one, "--jobs", "2")
check("the serial run and --jobs 2 give the same count and exit code on the same files (3 + 2 + 1 = 6 failures)",
      (serial[0], verdicts(serial[1])) == (parallel[0], verdicts(parallel[1])) == (1, ["6"]),
      (serial[0], verdicts(serial[1]), parallel[0], verdicts(parallel[1])))
code, out = run(one, "a_pass", "--jobs", "2")
check("names still choose the files with --jobs", code == 0 and "test_b_two" not in out and verdicts(out) == ["0"], out)
for how, extra in (("--jobs 2", ("--jobs", "2")), ("the serial run", ())):
    code, out = run(one, "no_such_file", *extra)
    check(f"{how}: a name that matches no file stops with an error, not with 0 failures",
          code == 1 and not verdicts(out) and "no test file matches no_such_file" in out, (code, out))
for bad in ("0", "x"):
    code, out = run(one, "--jobs", bad)
    check(f"--jobs {bad} is refused", code == 1 and "whole number" in out and not verdicts(out), (code, out))
