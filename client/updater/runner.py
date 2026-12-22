"""Short-lived updater. No listener, arbitrary command input or remote shell."""
import argparse,fcntl,json,os,re,shutil,subprocess,tempfile,threading,time
from pathlib import Path
from worldkeeper import release_io,release_verify,snapshots
from worldkeeper.update_jobs import write
from worldkeeper.docker_api import Docker

CONFIG_PATHS=('compose.json','access.txt','auth','data/installation.json','data/web-edge','provenance/installation.json')

class Updater:
 def __init__(self,prefix,job):
  self.root=Path(prefix)
  if not self.root.is_absolute() or str(self.root) in ('/','/usr','/etc','/var','/home') or '..' in self.root.parts or not re.fullmatch('[a-f0-9]{32}',job):raise ValueError('Invalid update target')
  self.folder=self.root/'data/client-updates'/job
  if any(p.is_symlink() for p in (self.folder,*self.folder.parents)):raise ValueError('Unsafe update target')
  self.request=json.loads((self.folder/'request.json').read_text());self.cfg=json.loads((self.root/'data/installation.json').read_text())
  if self.request['installation']!=self.cfg['id'] or not re.fullmatch('[a-f0-9]{12}',self.cfg['id']) or self.request['id']!=job:raise ValueError('Installation mismatch')
  self.info=release_io.metadata(self.request['release'])
  if self.cfg['version']!=self.request['from_version'] or release_io.version(self.info['version'])<=release_io.version(self.cfg['version']):raise ValueError('Release no longer applies')
  self.state_path=self.root/'data/client-updates/current.json';self.state=json.loads(self.state_path.read_text())
  if self.state['id']!=job:raise ValueError('Update record mismatch')
  self.docker=Docker();self.backup=None;self.changed=False;self.state_lock=threading.Lock();self.finished=threading.Event()
  self.log=(self.folder/'private.log').open('x');os.chmod(self.folder/'private.log',0o600)
 def stage(self,state,message):
  with self.state_lock:
   self.state.update(state=state,message=message,updated_at=time.time());write(self.state_path,self.state);write(self.folder/'status.json',self.state)
 def heartbeat(self):
  while not self.finished.wait(3):
   with self.state_lock:
    self.state['updated_at']=time.time();write(self.state_path,self.state)
 def environment(self):
  return dict({k:v for k,v in os.environ.items() if not k.startswith(('DOCKER_','COMPOSE_'))},DOCKER_HOST='unix:///var/run/docker.sock')
 def run(self,*args,timeout=1800,capture=False,pass_fds=()):
  # Arguments are generated from the validated installation/release, never browser commands.
  if capture:return subprocess.check_output(args,timeout=timeout,text=True,env=self.environment()).strip()
  with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=self.environment(),pass_fds=pass_fds) as proc:
   deadline=time.monotonic()+timeout
   def timeout_stop():
    if proc.poll() is None:proc.kill()
   timer=threading.Timer(timeout,timeout_stop);timer.start()
   try:
    for block in iter(lambda:proc.stdout.read(65536),b''):
     if self.log.tell()<10*1024**2:self.log.write(block.decode('utf-8','replace'));self.log.flush()
    code=proc.wait()
    if code:raise RuntimeError('Update command failed')
    if time.monotonic()>deadline:raise RuntimeError('Update command timed out')
   finally:timer.cancel()
 def games_stopped(self):
  ids=self.run('docker','ps','-q','--filter','label=worldkeeper.installation='+self.cfg['id'],'--filter','label=worldkeeper.world',capture=True)
  if ids:raise RuntimeError('A world is running; update stopped')
 def build(self,source):
  for role,folder in (('client',source),('engine',source/'runtime'),('database',source/'database'),('nwsync',source/'nwsync'),('edge',source/'edge'),('updater',source)):
   self.stage('building','Building the '+role+' image for '+self.info['version']+'. Your existing services remain available.')
   args=['docker','build','--pull','--no-cache','-t','worldkeeper-'+role+':'+self.info['version']]
   if role=='updater':args+=['-f',str(source/'updater/Dockerfile')]
   self.run(*args,str(folder))
 def snapshot(self):
  self.games_stopped();self.stage('backing_up','Pausing management and making a private recovery snapshot. The console will reconnect automatically.')
  self.backup=self.root/'backups'/('client-update-'+self.request['id']);self.backup.mkdir(mode=0o700,parents=True)
  config=self.backup/'config';config.mkdir(mode=0o700)
  for name in CONFIG_PATHS:
   source=self.root/name
   if any(p.is_symlink() for p in (source,*source.parents)):raise ValueError('Unsafe configuration path')
   if source.exists():
    dest=config/name;dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True);self.run('cp','-a','--',str(source),str(dest));snapshots.verify_copy(source,dest)
  name='wkc-'+self.cfg['id']+'-mariadb';old=self.docker.inspect(name)
  if not old or old['Config'].get('Labels',{}).get('worldkeeper.installation')!=self.cfg['id'] or old['HostConfig']['NetworkMode']!='none':raise ValueError('Database ownership/isolation mismatch')
  self.old_db=old;write(self.backup/'database-container.json',old)
  data=self.root/'data/managed-database/data'
  if any(p.is_symlink() for p in (data,*data.parents)):raise ValueError('Unsafe database directory')
  size=sum(p.stat().st_size for p in data.rglob('*') if p.is_file() and not p.is_symlink())
  if shutil.disk_usage(self.root).free<size+2*1024**3:raise RuntimeError('Insufficient space for the database recovery snapshot')
  self.changed=True
  self.run('docker','compose','-f',str(self.root/'compose.json'),'stop','agent','console','edge',timeout=120)
  self.run('docker','stop','-t','60',name,timeout=90)
  self.run('cp','-a','--reflink=auto','--',str(data),str(self.backup/'database'),timeout=1800)
  verified=snapshots.verify_copy(data,self.backup/'database')
  snapshots.write(self.backup/'inventory.json',{'database':verified,'config':snapshots.inventory(config)})
  write(self.backup/'snapshot.json',{'ready':True,'verification':'SHA256_CONTENT_AND_OWNERSHIP','restore_tested':False,'version':self.cfg['version'],'id':self.request['id']})
  self.state['recovery_snapshot']={'created_at':time.time(),'verified':True,'restored_at':None}
 def rollback(self):
  self.stage('rolling_back','Update failed. Restoring the previous management services and database snapshot.')
  self.run('docker','compose','-f',str(self.root/'compose.json'),'stop','agent','console','edge',timeout=120)
  name='wkc-'+self.cfg['id']+'-mariadb'
  if not (self.backup/'snapshot.json').exists():
   # Snapshot did not finish; the old database has not been modified by the installer.
   self.run('docker','start',name)
  else:
   expected=json.loads((self.backup/'inventory.json').read_text())
   snapshots.verify(self.backup/'database',expected['database']);snapshots.verify(self.backup/'config',expected['config'])
   current=self.docker.inspect(name)
   if current:
    if current['Config'].get('Labels',{}).get('worldkeeper.installation')!=self.cfg['id']:raise ValueError('Rollback ownership mismatch')
    self.run('docker','rm','-f',name,timeout=90)
   data=self.root/'data/managed-database/data';data.rename(self.backup/'failed-database');self.run('cp','-a','--reflink=auto','--',str(self.backup/'database'),str(data));snapshots.verify(data,expected['database'])
   body=dict(self.old_db['Config']);body['Image']=self.old_db['Image'];body['HostConfig']=self.old_db['HostConfig']
   self.docker.call('POST','/containers/create?name='+name,body);self.docker.call('POST','/containers/'+name+'/start')
  # Restore selected paths individually. Backup-only intermediate directories
  # have private root ownership and must never overwrite live data-directory metadata.
  for name in CONFIG_PATHS:
   source=self.backup/'config'/name;dest=self.root/name
   if source.exists():
    if source.is_dir():
     dest.mkdir(parents=True,exist_ok=True);self.run('cp','-a','--',str(source)+'/.',str(dest))
    else:self.run('cp','-a','--',str(source),str(dest))
    snapshots.verify_copy(source,dest)
   elif name=='provenance/installation.json':dest.unlink(missing_ok=True)
  self.run('docker','compose','-f',str(self.root/'compose.json'),'up','-d','--no-deps','agent','console','edge')
  # Use the retained previous installer for its pinned HTTPS and worker checks.
  old=self.root/'releases'/self.cfg['version']
  code="import sys;sys.path.insert(0,sys.argv[1]);from pathlib import Path;import install;install.wait_worker(Path(sys.argv[2])/'run/agent.sock');install.wait_console('http://127.0.0.1:5121',Path(sys.argv[2])/'data/web-edge/certificate.pem')"
  self.run('python','-c',code,str(old),str(self.root),timeout=240)
  if self.state.get('recovery_snapshot'):self.state['recovery_snapshot']['restored_at']=time.time()
 def execute(self):
  # The inherited lock also prevents a manual install/removal during the operation.
  lock_path=self.root/'.maintenance.lock';fd=os.open(lock_path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
  try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:os.close(fd);self.stage('failed','Another installer or removal operation holds the host maintenance lock.');self.log.close();return
  heartbeat=threading.Thread(target=self.heartbeat,daemon=True);heartbeat.start()
  temporary=None;verifier_work=None
  try:
   self.games_stopped();self.stage('downloading','Downloading the published GitHub release.')
   # Root-private container staging prevents a writable job folder from changing
   # verified source before the privileged installer executes it.
   temporary=tempfile.TemporaryDirectory(prefix='worldkeeper-update-');work=Path(temporary.name)
   verifier_work=tempfile.TemporaryDirectory(prefix='verify-',dir='/run/worldkeeper-verifier')
   archive=work/'release.tar.gz';release_io.download(release_io.url(self.info),self.info['bytes'],archive,self.info['sha256'],self.info['bytes'])
   bundle=work/'attestation.json';release_io.download(release_io.url(self.info)+'.sigstore.json',release_verify.MAX_BUNDLE,bundle)
   self.stage('verifying','Checking GitHub build provenance, source identity and archive paths.')
   receipt=release_verify.verify(archive,self.info,bundle,Path(verifier_work.name))
   (work/'release.json').write_text(json.dumps(self.info));(work/'verification.json').write_text(json.dumps(receipt))
   source=release_io.extract(archive,work/'source');release_io.validate_payload(source,self.info)
   self.build(source);self.snapshot();self.stage('installing','Installing verified images and checking management health. The console will reconnect.')
   self.run('python',str(source/'install.py'),'--prefix',str(self.root),'--prepared-images','--release-evidence',str(work),'--maintenance-lock-fd',str(fd),timeout=900,pass_fds=(fd,))
   cfg=json.loads((self.root/'data/installation.json').read_text())
   if cfg['version']!=self.info['version']:raise RuntimeError('Installed version verification failed')
   self.stage('complete','Updated to '+self.info['version']+'. Worlds remain stopped. The private recovery snapshot is retained.')
  except Exception as error:
   self.log.write('\nUpdate failure: '+type(error).__name__+'\n');self.log.flush()
   if self.changed:
    try:self.rollback();self.stage('failed','The update failed. Previous management services and database were restored; worlds remain stopped.')
    except Exception:
     self.stage('recovery_required','Automatic recovery could not finish. Keep worlds stopped and use the private recovery snapshot with a host administrator.')
   else:self.stage('failed','The update stopped before changing your installation. Check the private updater log and retry after resolving the cause.')
  finally:
   self.finished.set();heartbeat.join(5);self.log.close();os.close(fd)
   if temporary:temporary.cleanup()
   if verifier_work:verifier_work.cleanup()

def main():
 p=argparse.ArgumentParser();p.add_argument('--prefix',required=True);p.add_argument('--job',required=True);args=p.parse_args()
 if os.geteuid()!=0:raise SystemExit('The updater must run as its installation helper.')
 os.umask(0o077);Updater(args.prefix,args.job).execute()
if __name__=='__main__':main()
