#!/usr/bin/env python3
"""Publish already-built, attested artifacts. Never build inside this job."""
import json,os,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'client'))
from worldkeeper import release_io,release_verify
REPO='Stille-Vande/worldkeeper-client'

def command(*args):return subprocess.check_output(args,text=True).strip()
def api(path):return json.loads(command('gh','api',path))
def require(value,message):
 if not value:raise ValueError(message)

def release_notes(version):
 sections=re.split(r'^## ',(ROOT/'CHANGELOG.md').read_text(),flags=re.M)
 matches=[s for s in sections[1:] if re.match(re.escape(version)+r'(?:\s|$)',s)]
 require(len(matches)==1,'Release needs one matching changelog section')
 summary=matches[0].partition('\n')[2].strip()
 require(summary,'Release changelog section is empty')
 base=f'https://github.com/{REPO}/blob/v{version}'
 return (summary+'\n\n## Get started\n\n'
  'New to Worldkeeper? [Follow the installation guide]('+base+'/README.md#get-started) to get your first server running. '
  'Already hosting? Stop your worlds, then open **Client & updates** to install this release.\n\n'
  '[Ask a question](https://github.com/'+REPO+'/discussions) · '
  '[Release verification]('+base+'/docs/RELEASES.md) · [Backup and recovery]('+base+'/docs/RECOVERY.md)\n')

def validate(folder,commit):
 info=release_io.metadata(json.loads((folder/'release.json').read_text()))
 require(info.get('commit')==commit,'Release must match the exact workflow source commit')
 names={info['filename'],'release.json','SHA256SUMS','install.py','uninstall.py',info['filename']+'.sigstore.json'}
 # Previously published releases remain immutable and can still be mirrored.
 if release_io.version(info['version'])<(0,9,3):names.add('install.sh')
 require({p.name for p in folder.iterdir()}==names and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),'Unexpected release assets')
 checks={}
 for line in (folder/'SHA256SUMS').read_text().splitlines():
  match=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.-]+)',line)
  require(match and match[2] not in checks,'Invalid release checksum inventory');checks[match[2]]=match[1]
 require(set(checks)==names-{'SHA256SUMS',info['filename']+'.sigstore.json'},'Incomplete release checksum inventory')
 for name,digest in checks.items():require(release_verify.digest(folder/name)==digest,'Changed release artifact: '+name)
 with tempfile.TemporaryDirectory(prefix='worldkeeper-publish-') as tmp:
  release_verify.verify(folder/info['filename'],info,folder/(info['filename']+'.sigstore.json'),Path(tmp))
  checksums=folder/'SHA256SUMS'
  release_verify.verify(checksums,info|{'sha256':release_verify.digest(checksums),'bytes':checksums.stat().st_size},folder/(info['filename']+'.sigstore.json'),Path(tmp))
 return info,sorted(folder/name for name in names)

def main():
 require(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/main' and os.environ.get('GITHUB_REPOSITORY')==REPO,'Only the official main-branch workflow can publish')
 commit=os.environ.get('GITHUB_SHA','');require(re.fullmatch('[a-f0-9]{40}',commit),'Invalid workflow commit')
 require(command('git','rev-parse','HEAD')==commit,'Publisher checkout differs from its workflow identity')
 request=json.loads((ROOT/'.github/release.json').read_text());require(set(request)=={'version','prerelease'} and type(request['prerelease']) is bool,'Invalid release approval')
 info,files=validate(ROOT/'dist',commit);require(info['version']==request['version'],'Release version differs from approval')
 tag='v'+info['version'];releases=api(f'repos/{REPO}/releases?per_page=100');existing=next((v for v in releases if v['tag_name']==tag),None)
 if existing:
  require(existing['target_commitish']==commit,'Never replace a release from different source')
  assets={a['name']:a for a in existing['assets']}
  for path in files:
   asset=assets.get(path.name)
   if asset:
    # gh fetches private draft assets; public assets use the same scoped downloader.
    if existing['draft']:
     raw=subprocess.check_output(['gh','api','-H','Accept: application/octet-stream',f'repos/{REPO}/releases/assets/'+str(asset['id'])])
    else:raw=release_io.download(asset['browser_download_url'],release_io.MAX_ARCHIVE)
    require(raw==path.read_bytes(),'Never replace published artifact bytes')
   else:
    require(existing['draft'],'Published release is missing an asset; do not mutate it')
    command('gh','release','upload',tag,str(path),'--repo',REPO)
  if not existing['draft']:
   print('Published release already matches; no changes made');return
 else:
  with tempfile.TemporaryDirectory(prefix='worldkeeper-notes-') as tmp:
   notes=Path(tmp)/'notes.md';notes.write_text(release_notes(info['version']))
   command('gh','release','create',tag,*map(str,files),'--repo',REPO,'--draft','--target',commit,'--title','Worldkeeper '+info['version'],'--notes-file',str(notes))
 args=['gh','release','edit',tag,'--repo',REPO,'--draft=false','--prerelease='+str(request['prerelease']).lower()]
 if not request['prerelease']:args+=['--latest']
 command(*args);print('Published '+tag+' from '+commit)
if __name__=='__main__':main()
