"""Owned database image updates, offline snapshots, and rollback."""
import json,pathlib,re,secrets,subprocess,time
from types import SimpleNamespace

def upgrade(root,cfg,run,write):
 from worldkeeper.docker_api import Docker
 from worldkeeper import managed_database,snapshots
 docker=Docker();name='wkc-'+cfg['id']+'-mariadb';old=docker.inspect(name)
 if not old or old['Image']==cfg['database_image']:return None
 labels=old.get('Config',{}).get('Labels',{})
 if labels.get('worldkeeper.installation')!=cfg['id'] or labels.get('worldkeeper.service')!='mariadb':raise RuntimeError('Database ownership mismatch; upgrade stopped.')
 if old['HostConfig']['NetworkMode']!='none' or old['HostConfig'].get('PortBindings'):raise RuntimeError('The existing database is not network-isolated; upgrade stopped.')
 if run('docker','ps','-q','--filter','label=worldkeeper.installation='+cfg['id'],'--filter','label=worldkeeper.world'):raise RuntimeError('Stop this installation’s game servers before applying the database security update. Data is retained.')
 def series(env):
  value=next((v.split('=',1)[1] for v in env if v.startswith('MARIADB_VERSION=')),None);match=re.search(r'(?:^|:)(\d+)\.(\d+)',value or '')
  if not match:raise RuntimeError('Cannot verify the database release series; upgrade stopped.')
  return match.groups()
 new_env=json.loads(run('docker','image','inspect','--format','{{json .Config.Env}}',cfg['database_image']))
 if series(old['Config'].get('Env',[]))!=series(new_env):raise RuntimeError('A database major-version migration needs a separately reviewed upgrade.')
 data=root/'data/managed-database/data'
 if any(p.is_symlink() for p in (data,*data.parents)):raise RuntimeError('Unsafe database data path.')
 backup=root/'backups'/('database-'+str(time.time_ns()));backup.mkdir(parents=True,mode=0o700)
 oldname=name+'-rollback-'+secrets.token_hex(4);receipt={'name':name,'old_name':oldname,'backup':str(backup),'data':str(data)}
 run('docker','compose','-f',str(root/'compose.json'),'stop','agent','console','edge');run('docker','stop','-t','60',name)
 try:
  run('cp','-a','--reflink=auto','--',str(data),str(backup/'data'))
  snapshots.write(backup/'inventory.json',snapshots.verify_copy(data,backup/'data'));run('docker','rename',name,oldname)
  agent=SimpleNamespace(root=root/'data',config=cfg);docker.call('POST','/containers/create?name='+name,managed_database.body(agent));docker.call('POST','/containers/'+name+'/start')
  deadline=time.monotonic()+120
  while time.monotonic()<deadline:
   try:
    value=run('docker','exec',name,'sh','-c','MYSQL_PWD="$(cat /run/secrets/root-password)" mariadb --skip-ssl --protocol=socket --socket=/run/mysqld/mysqld.sock --connect-timeout=3 --user=root --batch --skip-column-names --execute="SELECT 1"')
    if value!='1':raise RuntimeError('Database authentication check returned an unexpected response.')
    break
   except subprocess.CalledProcessError:time.sleep(1)
  else:raise RuntimeError('Updated database did not become ready.')
  write(backup/'receipt.json',receipt|{'previous_image':old['Image'],'updated_image':cfg['database_image'],'state':'verified'})
  return receipt
 except Exception:
  if docker.inspect(oldname):rollback(receipt,run)
  else:run('docker','start',name)
  raise

def rollback(receipt,run):
 from worldkeeper.docker_api import Docker
 from worldkeeper import snapshots
 docker=Docker();name=receipt['name'];data=pathlib.Path(receipt['data']);backup=pathlib.Path(receipt['backup'])
 expected=json.loads((backup/'inventory.json').read_text());snapshots.verify(backup/'data',expected)
 if docker.inspect(name):run('docker','rm','-f',name)
 data.rename(backup/'failed-data');run('cp','-a','--reflink=auto','--',str(backup/'data'),str(data));snapshots.verify(data,expected);run('docker','rename',receipt['old_name'],name);run('docker','start',name)
