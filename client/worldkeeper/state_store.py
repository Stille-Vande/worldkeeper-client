"""Private MariaDB management metadata; game files and persistence stay on disk."""
import fnmatch,hashlib,json,os,re,secrets,tarfile,threading,time
from pathlib import Path
from .common import Fault,require,encoded
ROOT_KEYS={'catalog-settings.json','authentication.json','login-attempts.json','repository.json','connection-pending.json','favorites.json','release-check.json','engine-cpus.json','encryption.json'}
PATTERNS=('transfers/*.json','worlds/*.json','jobs/*.json','plans/*.json','history/*.json','local-modules/*/record.json','instances/*/manifest.json','instances/*/database.json','instances/*/database-seed-receipt.json','instances/*/settings-pending.json','instances/*/progress-restore.json','instances/*/settings-history/*.json','users/*.json','sessions/*.json','login-flows/*.json','user-favorites/*.json')
STORES={}
def matches(key,pattern):return len(key.split('/'))==len(pattern.split('/')) and fnmatch.fnmatchcase(key,pattern)
def managed_key(key):return key in ROOT_KEYS or any(matches(key,p) for p in PATTERNS)
def bound(path):
 path=Path(path)
 for root,store in list(STORES.items()):
  try:key=path.relative_to(root).as_posix()
  except ValueError:continue
  if managed_key(key):return store,key
 return None,None

def install(agent):
 from . import managed_database as db
 from .common import atomic_json,read_json
 db.ensure(agent);path=db.root(agent)/'management-credential.json';credential=read_json(path)
 name='wkc'+agent.config['id'];user='wkm'+agent.config['id'];require(re.fullmatch('wkc[a-f0-9]{12}',name),'Invalid management database identity.',409)
 if credential is None:
  credential={'database':name,'username':user,'password':secrets.token_urlsafe(40)};atomic_json(path,credential)
 require(credential['database']==name and credential['username']==user,'Management database credential does not match this installation.',409)
 with db.connect(agent) as conn:
  with conn.cursor() as cur:
   cur.execute('CREATE DATABASE IF NOT EXISTS `'+name+'` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin')
   cur.execute("CREATE USER IF NOT EXISTS %s@'localhost' IDENTIFIED BY %s",(user,credential['password']))
   cur.execute("ALTER USER %s@'localhost' IDENTIFIED BY %s WITH MAX_USER_CONNECTIONS 12",(user,credential['password']))
   cur.execute("GRANT ALL PRIVILEGES ON `"+name+"`.* TO %s@'localhost'",(user,))
 store=Store(agent,credential);store.migrate();STORES[agent.root]=store;return store

class Store:
 def __init__(self,agent,credential):
  self.agent=agent;self.root=agent.root;self.credential=credential;self.lock=threading.RLock();self.connection=None
  self.execute('CREATE TABLE IF NOT EXISTS documents (path VARCHAR(512) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin PRIMARY KEY,payload LONGTEXT NOT NULL CHECK(JSON_VALID(payload)),revision BIGINT NOT NULL DEFAULT 1,updated_at DOUBLE NOT NULL) ENGINE=InnoDB')
  self.execute('CREATE TABLE IF NOT EXISTS metadata (name VARCHAR(80) PRIMARY KEY,value LONGTEXT NOT NULL) ENGINE=InnoDB')
 def connect(self):
  from .managed_database import connect
  if self.connection is None:self.connection=connect(self.agent,self.credential['username'],self.credential['password'],self.credential['database'])
  else:self.connection.ping(reconnect=True)
  return self.connection
 def execute(self,query,args=(),fetch=False):
  with self.lock:
   try:
    with self.connect().cursor() as cur:cur.execute(query,args);return cur.fetchall() if fetch else cur.rowcount
   except Exception:raise Fault('The local management database is unavailable. Your game files are retained; check the database service.',503) from None
 def get(self,key,default=None):
  rows=self.execute('SELECT payload FROM documents WHERE path=%s',(key,),True);return json.loads(rows[0][0]) if rows else default
 def put(self,key,value):
  raw=encoded(value);require(len(raw.encode())<=16*1024**2,'Management record exceeds its size limit.')
  self.execute('INSERT INTO documents(path,payload,updated_at) VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload),revision=revision+1,updated_at=VALUES(updated_at)',(key,raw,time.time()))
 def delete(self,key):self.execute('DELETE FROM documents WHERE path=%s',(key,))
 def paths(self,prefix,pattern):
  prefix=prefix.rstrip('/')+'/' if prefix else '';query=prefix.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
  return [self.root/path for path, in self.execute('SELECT path FROM documents WHERE path LIKE %s ORDER BY path',(query,),True) if matches(path[len(prefix):],pattern)]
 def mtime(self,key):
  rows=self.execute('SELECT updated_at FROM documents WHERE path=%s',(key,),True);return rows[0][0] if rows else 0
 def purge(self,prefix):
  query=prefix.rstrip('/').replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'/%';self.execute('DELETE FROM documents WHERE path LIKE %s',(query,))
 def migrate(self):
  rollback=self.root/'state-migration/reimport-required.json'
  if rollback.exists():
   require(not rollback.is_symlink() and json.loads(rollback.read_text())=={'required':True},'Invalid migration rollback marker.',409)
   self.execute('DELETE FROM documents');self.execute("DELETE FROM metadata WHERE name='json-migration'")
  existing=self.execute("SELECT value FROM metadata WHERE name='json-migration'",fetch=True)
  if existing:
   # A crash after SQL commit may leave obsolete JSON. Never import it again.
   inventory=json.loads(existing[0][0])['files']
  else:
   candidates=set(self.root/k for k in ROOT_KEYS)
   for pattern in PATTERNS:candidates.update(self.root.glob(pattern))
   files=[];inventory={}
   for path in sorted(candidates):
    if not path.exists():continue
    require(not any(p.is_symlink() for p in (path,*path.parents)) and path.stat().st_size<=16*1024**2,'Unsafe legacy management record.',409)
    raw=path.read_bytes();value=json.loads(raw);key=str(path.relative_to(self.root));files.append((key,encoded(value),path.stat().st_mtime));inventory[key]=hashlib.sha256(raw).hexdigest()
   backup=self.root/'state-migration';backup.mkdir(mode=0o700,exist_ok=True);archive=backup/('legacy-json-'+str(time.time_ns())+'.tar.gz')
   with tarfile.open(archive,'w:gz') as tar:
    os.chmod(archive,0o600)
    for key,_,_ in files:tar.add(self.root/key,arcname=key,recursive=False)
   # Re-read the closed archive before committing SQL or deleting legacy JSON.
   recovered={}
   with tarfile.open(archive,'r:gz') as tar:
    for member in tar:
     require(member.isfile() and member.name in inventory and member.name not in recovered and member.size<=16*1024**2,'Invalid migration backup.',409)
     recovered[member.name]=hashlib.sha256(tar.extractfile(member).read()).hexdigest()
   require(recovered==inventory,'Migration backup verification failed; original files are retained.',409)
   with self.lock:
    conn=self.connect();conn.begin()
    try:
     with conn.cursor() as cur:
      for key,raw,modified in files:cur.execute('INSERT INTO documents(path,payload,updated_at) VALUES(%s,%s,%s)',(key,raw,modified))
      cur.execute('INSERT INTO metadata(name,value) VALUES(%s,%s)',('json-migration',encoded({'at':time.time(),'files':inventory,'backup':archive.name})))
     conn.commit()
    except Exception:conn.rollback();raise
  rollback.unlink(missing_ok=True)
  for key,digest in inventory.items():
   path=self.root/key
   if path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:path.unlink()
  self.execute('INSERT INTO metadata(name,value) VALUES(%s,%s) ON DUPLICATE KEY UPDATE value=VALUES(value)',('installation',encoded(self.agent.config)))
 def status(self):
  count=self.execute('SELECT COUNT(*),COALESCE(SUM(OCTET_LENGTH(payload)),0) FROM documents',fetch=True)[0]
  return {'backend':'MariaDB','database':self.credential['database'],'records':count[0],'bytes':int(count[1]),'note':'Game files, HAK/TLK payloads and original module persistence stay on disk. Bootstrap secrets and protected rollback archives remain local files.'}
