#!/usr/bin/env python3
"""Install an authenticated published release, or explicitly install local source."""
from pathlib import Path
import subprocess
import sys

def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    source = Path(__file__).resolve().parent / 'client' / 'install.py'
    if not source.is_file():
        raise SystemExit('Clone https://github.com/Stille-Vande/worldkeeper-client.git and run install.py from that checkout.')
    if '--from-source' in argv:
        argv.remove('--from-source')
        print('Local source installation: release authenticity is UNVERIFIED.',flush=True)
        return subprocess.call([sys.executable,str(source),*argv])
    from scripts.bootstrap_source import program
    sys.argv=[sys.argv[0],*argv]
    exec(compile(program(),'<Worldkeeper bootstrap>','exec'),{'__name__':'__main__'})

if __name__ == '__main__':
    raise SystemExit(main())
