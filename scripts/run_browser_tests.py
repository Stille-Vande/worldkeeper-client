#!/usr/bin/env python3
"""Exercise synthetic browser fixtures; never connect to a live installation."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
reports = Path(os.environ.get('WORLDKEEPER_TEST_REPORTS', ROOT / 'test-results')).resolve()
reports.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, WORLDKEEPER_TEST_REPORTS=str(reports))
for name in ('admin', 'local', 'nwsync', 'setup', 'transfers', 'users', 'updates', 'themes'):
    subprocess.run([sys.executable, str(ROOT / 'tests' / ('client_' + name + '_browser.py'))],
                   cwd=ROOT, env=env, check=True)
