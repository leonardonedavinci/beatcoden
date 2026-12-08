import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is required for the browser-state harness")
def test_submission_keeps_exact_snapshot_and_handles_failures():
    subprocess.run(
        [NODE, str(ROOT / "tests/web/submission.mjs")],
        cwd=ROOT,
        check=True,
        timeout=15,
    )
