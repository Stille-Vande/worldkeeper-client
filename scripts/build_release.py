#!/usr/bin/env python3
"""The sole release builder: deterministic artifacts from a clean Git commit."""
import argparse,gzip,hashlib,io,json,re,subprocess,tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
REPOSITORY='https://github.com/Stille-Vande/worldkeeper-client'

def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args])
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def build(root=ROOT,output=None):
 root=Path(root);out=Path(output) if output else root/'dist'
 commit=git(root,'rev-parse','HEAD').decode().strip()
 if not re.fullmatch('[a-f0-9]{40}',commit):raise ValueError('Invalid source commit')
 if git(root,'diff','--name-only','HEAD','--').strip():raise ValueError('Commit tracked changes before building a release')
 files={}
 for record in git(root,'ls-tree','-rz','HEAD').split(b'\0'):
  if not record:continue
  attributes,encoded=record.split(b'\t',1);mode,kind,oid=attributes.split();name=encoded.decode('utf-8')
  if name.startswith('client/') or name in ('LICENSE','THIRD_PARTY_NOTICES.md'):
   if mode not in (b'100644',b'100755') or kind!=b'blob':raise ValueError('Release source must contain only regular tracked files')
   target=name.removeprefix('client/')
   if any(p in ('','.','..') for p in target.split('/')) or '\\' in target or any(ord(c)<32 for c in target):raise ValueError('Unsafe source path')
   data=git(root,'cat-file','blob',oid.decode())
   if name.startswith('client/'):files[target]=data
   else:files.setdefault(target,data)
 match=re.search(rb"^VERSION\s*=\s*['\"]([0-9]+\.[0-9]+\.[0-9]+)",files['install.py'],re.M)
 if not match:raise ValueError('Missing source version')
 version=match[1].decode()
 for name,constant in (('worldkeeper/agent.py','VERSION'),('worldkeeper/__init__.py','__version__')):
  if not re.search(('^'+constant+r"\s*=\s*['\"]"+re.escape(version)+r"['\"]").encode(),files[name],re.M):raise ValueError('Inconsistent source version: '+name)
 files['release-source.json']=(json.dumps({'repository':REPOSITORY,'commit':commit,'version':version},sort_keys=True)+'\n').encode()
 from bootstrap_source import program,shell
 launcher=program();shell_launcher=shell()
 if (root/'install.sh').read_text()!=shell_launcher:raise ValueError('Regenerate install.sh with scripts/bootstrap_source.py')
 out.mkdir(parents=True,exist_ok=True)
 archive=out/('worldkeeper-client-'+version+'.tar.gz')
 with archive.open('wb') as raw,gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as zipped:
  with tarfile.open(fileobj=zipped,mode='w',format=tarfile.USTAR_FORMAT) as tar:
   for name,data in sorted(files.items()):
    member=tarfile.TarInfo('worldkeeper-client/'+name);member.size=len(data);member.mode=0o755 if name.endswith('.sh') else 0o644;member.mtime=0
    tar.addfile(member,io.BytesIO(data))
 info={'version':version,'filename':archive.name,'sha256':sha(archive),'bytes':archive.stat().st_size,
       'repository':REPOSITORY,'commit':commit,'platform':'linux-x86_64','console_port':5121,
       'notes':['See the versioned changelog for changes and migration guidance.']}
 (out/'release.json').write_text(json.dumps(info,indent=2)+'\n')
 (out/'install.py').write_text(launcher)
 (out/'install.sh').write_text(shell_launcher)
 (out/'uninstall.py').write_bytes(files['uninstall.py'])
 assets=[archive,out/'release.json',out/'install.py',out/'install.sh',out/'uninstall.py']
 (out/'SHA256SUMS').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in assets))
 return info

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path);args=parser.parse_args()
 info=build(output=args.output);print(info['filename'],info['sha256'],info['commit'])
if __name__=='__main__':main()
