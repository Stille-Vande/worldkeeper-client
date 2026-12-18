"""One networkless MariaDB per installation; world-specific socket/account pinholes."""
import hashlib,json,os,secrets,threading,time
from .common import json_paths,remove_json,json_exists,json_mtime,purge_json,Fault,require,safe,read_json,atomic_json,checksum
from . import mariadb_relay
LABEL='worldkeeper.installation'

def name(agent):return 'wkc-'+agent.config['id']+'-mariadb'
def root(agent):return safe(agent.root,'managed-database')
def socket(agent):return safe(root(agent),'run/mysqld.sock')
def identity(w):
 suffix=hashlib.sha256(w['id'].encode()).hexdigest()[:24];return 'wk'+suffix,'wk'+suffix

def engine(agent):
 e=agent.docker.inspect(name(agent))
 if e:require(e.get('Config',{}).get('Labels',{}).get(LABEL)==agent.config['id'] and e['Config']['Labels'].get('worldkeeper.service')=='mariadb','Database container ownership does not match this installation.',409)
 return e

def body(agent):
 base=root(agent);host=agent.config['host_data']+'/managed-database'
 return {'Image':agent.config['database_image'],'User':'1000:1000','Env':['MARIADB_ROOT_PASSWORD_FILE=/run/secrets/root-password','MARIADB_ROOT_HOST=localhost','MARIADB_INITDB_SKIP_TZINFO=1'],
  'Cmd':['mariadbd','--user=worldkeeperdb','--skip-networking','--skip-name-resolve','--skip-ssl','--skip-log-bin','--local-infile=0','--symbolic-links=0','--secure-file-priv=/var/lib/mysql-files','--socket=/run/mysqld/mysqld.sock','--pid-file=/run/mysqld/mysqld.pid','--max-connections=96','--innodb-buffer-pool-size=256M','--performance-schema=OFF','--max-allowed-packet=64M'],
  'Labels':{LABEL:agent.config['id'],'worldkeeper.service':'mariadb'},'NetworkDisabled':True,
  'HostConfig':{'NetworkMode':'none','ReadonlyRootfs':True,'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges'],'Memory':1024**3,'MemorySwap':1024**3,'PidsLimit':128,'NanoCpus':2000000000,'Binds':[host+'/data:/var/lib/mysql:rw',host+'/run:/run/mysqld:rw',host+'/root-password:/run/secrets/root-password:ro'],'Tmpfs':{'/tmp':'rw,nosuid,noexec,size=128m,uid=1000,gid=1000'},'RestartPolicy':{'Name':'unless-stopped'},'LogConfig':{'Type':'json-file','Config':{'max-size':'10m','max-file':'3'}}}}

def connect(agent,user='root',password=None,database=None):
 import pymysql
 if password is None:password=safe(root(agent),'root-password').read_text().strip()
 return pymysql.connect(unix_socket=str(socket(agent)),user=user,password=password,database=database,autocommit=True,charset='utf8mb4',connect_timeout=5,read_timeout=30,write_timeout=30,local_infile=False)

def ensure(agent):
 require(agent.config.get('database_image'),'Update the client installation to enable its private MariaDB server.',409)
 with agent.database_lock:
  base=root(agent);base.mkdir(mode=0o700,exist_ok=True)
  for part in ('data','run'):safe(base,part).mkdir(mode=0o700,exist_ok=True)
  password=safe(base,'root-password')
  if not password.exists():
   require(not any((base/'data').iterdir()),'The existing database needs its original administrator credential.',409)
   with password.open('x') as f:os.chmod(password,0o600);f.write(secrets.token_urlsafe(40)+'\n')
  e=engine(agent)
  if not e:agent.docker.call('POST','/containers/create?name='+name(agent),body(agent));e=engine(agent)
  require(e['HostConfig']['NetworkMode']=='none' and not e['HostConfig'].get('PortBindings'),'The managed database must have no network or published ports.',409)
  if not e['State']['Running']:agent.docker.call('POST','/containers/'+name(agent)+'/start')
  deadline=time.monotonic()+120
  while time.monotonic()<deadline:
   try:
    with connect(agent) as conn:
     with conn.cursor() as cur:
      cur.execute('SELECT @@skip_networking,@@local_infile');values=cur.fetchone();require(values==(1,0),'Private database settings did not apply.',409)
    atomic_json(base/'status.json',{'state':'ready','message':'Private MariaDB is ready.'});return
   except Fault:raise
   except Exception:
    current=engine(agent)
    require(current and current['State']['Running'],'Private MariaDB could not start. Review its local container log.',409);time.sleep(.5)
  raise Fault('Private MariaDB is still initializing. Retry provisioning shortly.',503)

def start_async(agent):
 require(not agent.busy,'Wait for the current import or provisioning job.',409);agent.busy=True
 root(agent).mkdir(mode=0o700,exist_ok=True);atomic_json(root(agent)/'status.json',{'state':'starting','message':'Initializing the private MariaDB server…'})
 def work():
  try:ensure(agent)
  except Exception as error:atomic_json(root(agent)/'status.json',{'state':'failed','message':str(error) if isinstance(error,Fault) else 'Database initialization failed. Check its local container log.'})
  finally:agent.busy=False
 threading.Thread(target=work,daemon=True).start();return {'ok':True}

def relay_root(agent,w):return safe(agent.root,'db-links/'+w['id'])
def relay(agent,w):
 c=read_json(safe(agent.root,'instances/'+w['id']+'/database.json'));require(c and c.get('provider')=='managed','Private database connection is not prepared.',409)
 db,user=identity(w);require(c['database']==db and c['username']==user,'Database assignment is invalid.',409)
 r=mariadb_relay.get(relay_root(agent,w),{'unix_socket':str(socket(agent))},lambda key:key==w['id'],lambda key,login:key==w['id'] and login==user);r.ensure(w['id']);return c

def seed(agent,w,c):
 from .database_seed import validate_seed
 path=safe(agent.root,'instances/'+w['id']+'/home/worldkeeper/database-seed.json')
 if not path.exists():return
 m=read_json(safe(agent.root,'instances/'+w['id']+'/manifest.json'))['manifest'];expected=next((f for f in m['files'] if f['path']=='worldkeeper/database-seed.json'),None)
 require(expected and agent.repo.verified(path,expected),'Template database seed failed verification.',409)
 value=validate_seed(read_json(path));pin=checksum(value);receipt=safe(agent.root,'instances/'+w['id']+'/database-seed-receipt.json');previous=read_json(receipt,{})
 if previous.get('managed_seed')==pin and previous.get('state')=='complete':return
 with connect(agent,c['username'],c['password'],c['database']) as conn:
  with conn.cursor() as cur:
   cur.execute('SHOW TABLES');require(not cur.fetchall() or previous.get('managed_seed')==pin,'The assigned database already contains data; it will not be replaced.',409)
   atomic_json(receipt,{'managed_seed':pin,'state':'initializing'})
   for table in value['tables']:
    cur.execute(table['create'])
    if table['rows']:cur.executemany('INSERT IGNORE INTO `'+table['name']+'` ('+','.join('`'+v+'`' for v in table['columns'])+') VALUES ('+','.join(['%s']*len(table['columns']))+')',table['rows'])
 atomic_json(receipt,{'managed_seed':pin,'state':'complete'})

def prepare(agent,w,initialize=True):
 ensure(agent);db,user=identity(w);path=safe(agent.root,'instances/'+w['id']+'/database.json');c=read_json(path)
 require(not c or c.get('provider')=='managed','An external database assignment is already present.',409)
 if not c:c={'provider':'managed','host':'localhost','port':0,'database':db,'username':user,'password':secrets.token_urlsafe(32),'ca':None};atomic_json(path,c)
 require(c['database']==db and c['username']==user,'Invalid managed database assignment.',409)
 w['database_provider']='managed';agent.write(w)
 try:
  with connect(agent) as conn:
   with conn.cursor() as cur:
    cur.execute('CREATE DATABASE IF NOT EXISTS `'+db+'` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
    cur.execute("CREATE USER IF NOT EXISTS %s@'localhost' IDENTIFIED BY %s",(user,c['password']))
    cur.execute("ALTER USER %s@'localhost' IDENTIFIED BY %s WITH MAX_USER_CONNECTIONS 8 MAX_STATEMENT_TIME 60",(user,c['password']))
    cur.execute("GRANT ALL PRIVILEGES ON `"+db+"`.* TO %s@'localhost'",(user,))
  if initialize:seed(agent,w,c)
 except Fault:raise
 except Exception:raise Fault('Could not prepare the private database. Its credentials were retained for a safe retry.',503) from None
 w.update(database_provider='managed',database_configured=True);agent.write(w);relay(agent,w)

def remove(agent,w):
 if w.get('database_provider')!='managed':return
 ensure(agent);db,user=identity(w)
 with connect(agent) as conn:
  with conn.cursor() as cur:cur.execute('DROP DATABASE IF EXISTS `'+db+'`');cur.execute("DROP USER IF EXISTS %s@'localhost'",(user,))

def credentials(agent,w):
 require(w.get('database_provider')=='managed','This world uses an external database.',409);c=read_json(safe(agent.root,'instances/'+w['id']+'/database.json'))
 return {'provider':'Private MariaDB','host':'localhost','port':0,'socket':'/run/mysqld/mysqld.sock','database':c['database'],'username':c['username'],'password':c['password'],'note':'Available only through this world’s mounted socket. This account cannot access other world databases.'}

def status(agent):
 e=engine(agent);saved=read_json(root(agent)/'status.json',{});value={'state':e['State']['Status'] if e else saved.get('state','not-created'),'message':saved.get('message','Created automatically for the first MariaDB world.'),'network':'Disabled · no TCP listener or published ports','transport':'Private per-world Unix sockets · TLS not used','memory_gib':1,'databases':[]}
 if not e or not e['State']['Running']:return value
 try:
  with connect(agent) as conn:
   with conn.cursor() as cur:
    cur.execute('SELECT VERSION(),@@skip_networking,@@local_infile');version,network,local=cur.fetchone();value.update(version=version,healthy=bool(network and not local))
    for path in json_paths(agent.root/'worlds','*.json'):
     w=read_json(path)
     if w.get('database_provider')!='managed':continue
     db,user=identity(w);cur.execute('SELECT COUNT(*),COALESCE(SUM(data_length+index_length),0) FROM information_schema.tables WHERE table_schema=%s',(db,));count,size=cur.fetchone();value['databases'].append({'id':w['id'],'world':w['name'],'database':db,'tables':count,'bytes':int(size),'phase':w['phase']})
 except Exception:value.update(healthy=False,message='Database is starting or temporarily unavailable.')
 return value
