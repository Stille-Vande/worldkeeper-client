import hashlib,json,os,re,secrets
from pathlib import Path
class Fault(Exception):
 def __init__(self,message,status=400):super().__init__(message);self.status=status

def require(value,message,status=400):
 if not value:raise Fault(message,status)

def atomic_json(path,value):
 from .state_store import bound
 store,key=bound(path)
 if store:return store.put(key,value)
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name('.'+path.name+'-'+secrets.token_hex(8))
 try:
  with tmp.open('x') as f:os.chmod(tmp,0o600);json.dump(value,f,indent=2);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:tmp.unlink(missing_ok=True)

def read_json(path,default=None):
 from .state_store import bound
 store,key=bound(path)
 if store:return store.get(key,default)
 path=Path(path)
 if not path.exists():return default
 require(not path.is_symlink() and path.stat().st_size<=16*1024**2,'Invalid local state.')
 return json.loads(path.read_text())

def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def checksum(value):return hashlib.sha256(encoded(value).encode()).hexdigest()
def ident(value):
 require(isinstance(value,str) and re.fullmatch('[a-z][a-z0-9-]{1,45}',value),'Invalid server identifier.');return value

def safe(root,name):
 require(isinstance(name,str) and 0<len(name)<=512 and not name.startswith('/') and '\\' not in name and not any(p in ('','.','..') for p in name.split('/')) and all(ord(c)>=32 for c in name),'Invalid installation path.')
 path=Path(root)/name;require(not any(p.is_symlink() for p in (path,*path.parents)),'Installation paths cannot contain symlinks.');return path


def json_paths(root,pattern):
 from .state_store import STORES,bound
 root=Path(root)
 for base,store in list(STORES.items()):
  try:prefix=root.relative_to(base).as_posix()
  except ValueError:continue
  if prefix=='.':prefix=''
  paths=store.paths(prefix,pattern)
  return paths+[p for p in root.glob(pattern) if bound(p)[0] is None]
 return list(root.glob(pattern))

def remove_json(path,missing_ok=True):
 from .state_store import bound
 store,key=bound(path)
 if store:store.delete(key)
 else:Path(path).unlink(missing_ok=missing_ok)

def json_exists(path):return read_json(path) is not None

def json_mtime(path):
 from .state_store import bound
 store,key=bound(path)
 return store.mtime(key) if store else Path(path).stat().st_mtime

def purge_json(root):
 from .state_store import STORES
 root=Path(root)
 for base,store in list(STORES.items()):
  try:prefix=root.relative_to(base).as_posix()
  except ValueError:continue
  require(prefix not in ('','.'),'Cannot purge the entire management database.')
  store.purge(prefix)
