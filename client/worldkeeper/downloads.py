"""Fixed-origin API client and resumable, verified content-addressed cache."""
import hashlib,os,re
from pathlib import Path
import requests
from .common import Fault,require,safe,checksum
API='https://api.dungeon-master.ai'
ROOTS={'modules','hak','tlk','override','development','database','music','sounds','ambient','portraits','movies'}

def validate_manifest(value):
 require(isinstance(value,dict) and set(value)=={'sha256','manifest'},'Invalid manifest response.')
 m=value['manifest'];require(value['sha256']==checksum(m),'Manifest checksum mismatch.')
 require(m.get('schema')=='worldkeeper.manifest/v1' and m.get('audience')=='server' and not m.get('blockers'),'This edition is not ready for server provisioning.')
 require(isinstance(m.get('files'),list) and len(m['files'])<=20000,'Invalid file inventory.')
 seen=set();total=0
 for f in m['files']:
  require(isinstance(f,dict) and set(f)=={'path','sha256','md5','bytes'},'Invalid file record.');path=f['path'];safe(Path('/worldkeeper-fixture'),path)
  require(path.split('/')[0] in ROOTS or path in ('settings.tml','worldkeeper/database-seed.json'),'Unexpected server file destination.')
  require(path.casefold() not in seen,'Conflicting installation filenames.');seen.add(path.casefold())
  require(re.fullmatch('[a-f0-9]{64}',f['sha256']) and re.fullmatch('[a-f0-9]{32}',f['md5']),'Invalid file hash.')
  require(type(f['bytes']) is int and 0<=f['bytes']<=64*1024**3,'Invalid file size.');total+=f['bytes']
 require(total==m['bytes'] and total<=2*1024**4,'Invalid total size.');require(isinstance(m.get('requirements'),dict),'Missing server requirements.')
 return m

class Repository:
 def __init__(self,cache,catalogs=lambda:{'adventures':True,'worlds':True}):
  self.catalogs=catalogs
  self.cache=Path(cache);self.http=requests.Session();self.http.trust_env=False;self.http.headers["User-Agent"]="Worldkeeper/0.1 (+https://client.dungeon-master.ai)"
 def request(self,path):
  require(path.startswith(('/v1/manifest?','/v1/entry?','/v1/catalog?')) and '://' not in path,'Unsupported public repository request.')
  policy=self.catalogs();require(any(policy.values()),'Public directories are disabled. Use My modules for local imports.',403)
  if not all(policy.values()) and path.startswith('/v1/manifest?'):
   from urllib.parse import parse_qs,urlencode
   key=parse_qs(path.split('?',1)[1]).get('id',[''])[0]
   self.request('/v1/entry?'+urlencode({'id':key}))
  headers={}
  try:
   with self.http.request('GET',API+path,headers=headers,timeout=(10,45),allow_redirects=False,stream=True) as r:
    raw=bytearray()
    for block in r.iter_content(65536):
     raw.extend(block);require(len(raw)<=16*1024**2,'Repository response is too large.')
    import json
    value=json.loads(raw)
    require(r.status_code<300,value.get('error','Repository request failed.'),r.status_code)
    if not all(policy.values()):
     if path.startswith('/v1/entry?'):require(policy.get({'pw':'worlds','adventure':'adventures'}.get(value.get('category')),False),'This public directory is disabled by your administrator.',403)
     if path.startswith('/v1/catalog?'):raise Fault('Browse the enabled directory in the console.',403)
    return value
  except (requests.RequestException,ValueError):raise Fault('Repository connection failed. Retry when the connection is available.',503) from None
 def verified(self,path,info):
  if not path.is_file() or path.is_symlink() or path.stat().st_size!=info['bytes']:return False
  sha=hashlib.sha256();md5=hashlib.md5(usedforsecurity=False)
  with path.open('rb') as f:
   for block in iter(lambda:f.read(1024*1024),b''):sha.update(block);md5.update(block)
  return sha.hexdigest()==info['sha256'] and md5.hexdigest()==info['md5']
 def fetch(self,info,progress=lambda n:None):
  sha=info['sha256'];require(re.fullmatch('[a-f0-9]{64}',sha),'Invalid asset.')
  target=safe(self.cache,sha[:2]+'/'+sha);target.parent.mkdir(parents=True,exist_ok=True)
  if target.exists():require(self.verified(target,info),'Cached file failed verification; remove the damaged cache object before retrying.');return target
  partial=target.with_suffix('.part');require(not partial.is_symlink(),'Invalid partial download.')
  offset=partial.stat().st_size if partial.exists() else 0
  if offset>info['bytes']:partial.unlink();offset=0
  if offset==info['bytes'] and self.verified(partial,info):os.replace(partial,target);return target
  require(any(self.catalogs().values()),'Public directories are disabled; repository downloads are unavailable.',403)
  headers={'Range':'bytes='+str(offset)+'-'} if offset else {}
  try:
   with self.http.get(API+'/v1/files/'+sha,headers=headers,timeout=(10,60),stream=True,allow_redirects=False) as response:
    require(response.status_code in (200,206),'Download could not continue. Check that this edition is still available and retry.',response.status_code)
    if response.status_code==206:
     require(response.headers.get('Content-Range','').startswith('bytes '+str(offset)+'-'),'Resume position changed.')
    else:offset=0
    with partial.open('ab' if offset else 'wb') as f:
     os.chmod(partial,0o600)
     for block in response.iter_content(1024*1024):
      offset+=len(block);require(offset<=info['bytes'],'Download exceeded its declared size.');f.write(block);progress(offset)
     f.flush();os.fsync(f.fileno())
   if not self.verified(partial,info):
    partial.unlink(missing_ok=True);raise Fault('Downloaded file failed checksum verification. Retry the download.')
   os.replace(partial,target);return target
  except requests.RequestException:raise Fault('Download interrupted. Retry will resume the saved partial file.',503) from None
