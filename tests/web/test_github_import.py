import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the browser-state harness")
def test_github_import_parses_links_and_enforces_limits_without_network():
    subprocess.run(
        [NODE, str(ROOT / "tests/web/github_import.mjs")],
        cwd=ROOT,
        check=True,
        timeout=15,
    )
