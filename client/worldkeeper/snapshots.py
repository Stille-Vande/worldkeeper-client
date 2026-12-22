"""Content and ownership checks for private, stopped-service recovery copies."""
import hashlib,json,os,stat,tempfile
from pathlib import Path

def inventory(root):
 root=Path(root);result={}
 if any(p.is_symlink() for p in (root,*root.parents)):raise ValueError('Unsafe recovery snapshot path')
 paths=[root]+(sorted(root.rglob('*')) if root.is_dir() else [])
 for path in paths:
  before=path.lstat();name=str(path.relative_to(root));mode=before.st_mode
  if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):raise ValueError('Unsupported recovery snapshot entry')
  row={'mode':stat.S_IMODE(mode),'uid':before.st_uid,'gid':before.st_gid,'type':'directory' if stat.S_ISDIR(mode) else 'file'}
  if stat.S_ISREG(mode):
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW);digest=hashlib.sha256();count=0
   with os.fdopen(fd,'rb') as source:
    for block in iter(lambda:source.read(1024**2),b''):count+=len(block);digest.update(block)
    after=os.fstat(source.fileno())
   if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns) or count!=before.st_size:raise ValueError('Recovery source changed during verification')
   row.update(bytes=count,sha256=digest.hexdigest())
  result[name]=row
 return result

def verify_copy(source,target):
 expected=inventory(source)
 if inventory(target)!=expected:raise ValueError('Recovery copy content or ownership differs from its source')
 return expected

def verify(path,expected):
 if inventory(path)!=expected:raise ValueError('Recovery snapshot content or ownership verification failed')

def write(path,value):
 fd,temporary=tempfile.mkstemp(prefix='.inventory-',dir=path.parent)
 try:
  with os.fdopen(fd,'w') as out:json.dump(value,out,sort_keys=True);out.flush();os.fsync(out.fileno())
  os.replace(temporary,path)
  directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
  try:os.fsync(directory)
  finally:os.close(directory)
 finally:Path(temporary).unlink(missing_ok=True)
