#!/usr/bin/env python3
"""Git checkout entry point for the one canonical standalone uninstaller."""
from pathlib import Path
import subprocess,sys

def main(argv=None):
 source=Path(__file__).resolve().parent/'client/uninstall.py'
 if not source.is_file():raise SystemExit('Run uninstall.py from the Worldkeeper Git checkout or use the standalone published release asset.')
 return subprocess.call([sys.executable,str(source),*(sys.argv[1:] if argv is None else argv)])
if __name__=='__main__':raise SystemExit(main())
