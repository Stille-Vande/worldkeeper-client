#!/usr/bin/env python3
"""Nonexecuting syntax, version, generated-bootstrap and workflow checks."""
import ast,re,subprocess,sys
from pathlib import Path
from bootstrap_source import program
ROOT=Path(__file__).resolve().parents[1]

def main():
 for folder in ('client','scripts','tests'):
  for path in (ROOT/folder).rglob('*.py'):
   if '__pycache__' not in path.parts:ast.parse(path.read_text(),filename=str(path))
 for name in ('client/bootstrap.py','client/install.py','client/uninstall.py','client/worldkeeper/release_io.py','client/worldkeeper/release_verify.py','client/worldkeeper/provenance.py'):
  ast.parse((ROOT/name).read_text(),filename=name,feature_version=(3,9))
 if (ROOT/'install.sh').exists():raise ValueError('Use the Python installer; no shell bootstrap is distributed')
 ast.parse(program(),filename='<generated install.py>',feature_version=(3,9))
 subprocess.run([sys.executable,str(ROOT/'install.py'),'--help'],check=True,stdout=subprocess.DEVNULL)
 for name in ('LICENSE','THIRD_PARTY_NOTICES.md'):
  expected=(ROOT/name).read_bytes().replace(b'](client/',b'](').replace(b'`client/',b'`')
  if expected!=(ROOT/'client'/name).read_bytes():raise ValueError('License/notice copies differ: '+name)
 for path in (ROOT/'.github/workflows').glob('*.yml'):
  for line in path.read_text().splitlines():
   match=re.search(r'\buses:\s*(\S+)',line)
   if match and not match[1].startswith('./') and not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[a-f0-9]{40}',match[1]):raise ValueError('Action must use a reviewed immutable revision: '+line.strip())
 print('Source syntax, Python 3.9 installer syntax, generated bootstrap, licenses and action pins checked')
if __name__=='__main__':main()
