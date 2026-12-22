#!/usr/bin/env python3
"""Read-only CI checks. Security-tool pins are independent of release metadata."""
import os,subprocess,sys,tarfile,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'client'))
from worldkeeper import release_io,release_verify
VERSION='8.30.1'
ARCHIVE='gitleaks_'+VERSION+'_linux_x64.tar.gz'
SHA256='551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb'
BINARY_SHA256='88f91962aa2f93ac6ab281d553b9e125f5197bbbce38f9f2437f7299c32e5509'

def main():
 with tempfile.TemporaryDirectory(prefix='worldkeeper-security-') as tmp:
  work=Path(tmp);archive=work/ARCHIVE
  release_io.download('https://github.com/gitleaks/gitleaks/releases/download/v'+VERSION+'/'+ARCHIVE,8230402,archive,SHA256,8230402,repository='https://github.com/gitleaks/gitleaks')
  with tarfile.open(archive,'r:gz') as tar:
   entry=tar.getmember('gitleaks')
   if not entry.isfile() or entry.sparse or not 0<entry.size<64*1024**2:raise ValueError('Invalid scanner executable')
   scanner=work/'gitleaks';scanner.write_bytes(tar.extractfile(entry).read())
  if release_verify.digest(scanner)!=BINARY_SHA256:raise ValueError('Scanner executable checksum mismatch')
  scanner.chmod(0o700)
  for mode in ('git','dir'):
   subprocess.run([str(scanner),mode,str(ROOT),'--redact','--no-banner'],check=True)
 subprocess.run([sys.executable,'-m','pip_audit','-r',str(ROOT/'client/requirements.txt')],check=True)
 # High-confidence manual review accompanies this gate; lower-severity heuristic
 # findings are documented in docs/AUDIT.md, not represented as confirmed flaws.
 subprocess.run([sys.executable,'-m','bandit','-r',str(ROOT/'client'),str(ROOT/'scripts'),'--severity-level','high','--quiet'],check=True)
if __name__=='__main__':main()
