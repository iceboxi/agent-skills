"""The agent-skills wrapper in a sandbox root with stub git and python.

Invariant: after `install`, verification belongs to install.py, which knows the chosen --home and --tools.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WRAPPER = Path(__file__).resolve().parent.parent / "agent-skills"

STUB_GIT = """#!/bin/sh
case "$*" in
  *ls-tree*) printf '160000 commit pinned\\tupstream/mattpocock-skills\\n' ;;
  *rev-parse*) echo pinned ;;
esac
"""


class WrapperInstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        sandbox = Path(temporary.name).resolve()
        self.root = sandbox / "repo"
        (self.root / "upstream/mattpocock-skills").mkdir(parents=True)
        (self.root / "upstream/mattpocock-skills/.git").write_text("gitdir: elsewhere\n")
        shutil.copy2(WRAPPER, self.root / "agent-skills")

        bin_dir = sandbox / "bin"
        bin_dir.mkdir()
        self.calls = sandbox / "python-calls.log"
        stubs = {
            "git": STUB_GIT,
            "python": f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{self.calls}"\n',
        }
        for name, text in stubs.items():
            (bin_dir / name).write_text(text)
            (bin_dir / name).chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "PYTHON": str(bin_dir / "python"),
        }

    def installer_calls(self, *args):
        result = subprocess.run(
            [str(self.root / "agent-skills"), *args],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        installer = str(self.root / "install.py")
        return [line for line in self.calls.read_text().splitlines() if installer in line]

    def test_install_runs_installer_once_with_the_given_options(self):
        calls = self.installer_calls("install", "--tools", "claude")
        self.assertEqual(calls, [f"{self.root / 'install.py'} --tools claude"])


if __name__ == "__main__":
    unittest.main()
