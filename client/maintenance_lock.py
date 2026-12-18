"""Cross-process installation/removal lock, inherited by the update helper."""
import fcntl,os
from pathlib import Path

def acquire(root,inherited=None):
 path=Path(root)/'.maintenance.lock'
 if inherited is not None:
  expected=path.stat(follow_symlinks=False);actual=os.fstat(inherited)
  if (actual.st_dev,actual.st_ino)!=(expected.st_dev,expected.st_ino):raise RuntimeError('Invalid maintenance lock')
  fcntl.flock(inherited,fcntl.LOCK_EX|fcntl.LOCK_NB);return inherited
 fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
 try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:
  os.close(fd);raise RuntimeError('Another update, installer or removal operation is running.') from None
 return fd
