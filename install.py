#!/usr/bin/env python3
"""Install the Worldkeeper source in this Git checkout."""
from pathlib import Path
import subprocess
import sys

def main(argv=None):
    source = Path(__file__).resolve().parent / 'client' / 'install.py'
    if not source.is_file():
        raise SystemExit('Clone https://github.com/Stille-Vande/worldkeeper-client.git and run install.py from that checkout.')
    return subprocess.call([sys.executable, str(source), *(sys.argv[1:] if argv is None else argv)])

if __name__ == '__main__':
    raise SystemExit(main())
