"""Idempotent local installer; only this installation's management services change."""
import argparse,ipaddress,json,os,pathlib,re,secrets,shutil,socket,subprocess,sys,time,tarfile
VERSION='0.8.1';SOURCE=pathlib.Path(__file__).resolve().parent

def run(*args):
 env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock')
 p=subprocess.run(args,env=env,check=True,stdout=subprocess.PIPE,text=True);return p.stdout.strip()
def write(path,value,mode=0o600,uid=0):
 tmp=path.with_name('.'+path.name+'.new');tmp.write_text(json.dumps(value,indent=2)+'\n' if not isinstance(value,str) else value);tmp.chmod(mode);os.chown(tmp,uid,uid);os.replace(tmp,path)
def wait_worker(path):
 from worldkeeper.docker_api import UnixHTTP
 deadline=time.monotonic()+180
 while time.monotonic()<deadline:
  connection=None
  try:
   connection=UnixHTTP(path,timeout=3);connection.request('POST','/',json.dumps({'action':'auth_session','data':{},'session':''}),{'Content-Type':'application/json'});response=connection.getresponse();value=json.loads(response.read(16384))
   if response.status==401 and value.get('error'):return
  except (OSError,ValueError):pass
  finally:
   if connection:connection.close()
  time.sleep(1)
 raise RuntimeError('The management worker did not become ready; installation is being rolled back.')
def restore_legacy(data):
 from worldkeeper.state_store import managed_key
 archives=sorted((data/'state-migration').glob('legacy-json-*.tar.gz'))
 if not archives:return
 with tarfile.open(archives[-1],'r:gz') as archive:
  for member in archive:
   name=member.name;path=data/name
   if not member.isfile() or member.size>16*1024**2 or name.startswith('/') or '..' in pathlib.PurePosixPath(name).parts or not managed_key(name):raise RuntimeError('Invalid migration rollback archive.')
   if any(p.is_symlink() for p in (path,*path.parents)):raise RuntimeError('Unsafe migration rollback path.')
   value=json.loads(archive.extractfile(member).read());path.parent.mkdir(parents=True,exist_ok=True);write(path,value,uid=1000)
 write(data/'state-migration/reimport-required.json',{'required':True},uid=1000)
def wait_console(url,certificate=None):
 import http.client,ssl,hashlib
 from urllib.parse import urlsplit
 target=urlsplit(url);deadline=time.monotonic()+30
 while time.monotonic()<deadline:
  plain=tls=None
  try:
   plain=http.client.HTTPConnection(target.hostname,target.port,timeout=3);plain.request('GET','/api/session');response=plain.getresponse();code=response.status;response.read(16384)
   if code not in (401,308):raise OSError('Console is not ready')
   if certificate:
    # Verify the exact installed certificate before sending HTTP. This local
    # health check also supports certificates issued for a public DNS name.
    first=re.search(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----',certificate.read_text(),re.S)
    expected=hashlib.sha256(ssl.PEM_cert_to_DER_cert(first[0] if first else '')).digest()
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);context.check_hostname=False;context.verify_mode=ssl.CERT_NONE
    tls=http.client.HTTPSConnection(target.hostname,target.port,timeout=3,context=context);tls.connect()
    if hashlib.sha256(tls.sock.getpeercert(binary_form=True)).digest()!=expected:raise OSError('HTTPS certificate pin differs')
    tls.request('GET','/api/session');response=tls.getresponse();code=response.status;response.read(16384)
   if code==401:
    connection=tls or plain
    for path,marker in (('/',b'Worldkeeper'),('/assets/client.js',b'Worldkeeper'),('/assets/updates.js',b'WorldUpdates')):
     connection.request('GET',path);response=connection.getresponse();body=response.read(1024*1024)
     if response.status!=200 or marker not in body:raise OSError('Console assets are not ready')
    return
  except (OSError,http.client.HTTPException,ValueError):pass
  finally:
   if plain:plain.close()
   if tls:tls.close()
  time.sleep(.5)
 raise RuntimeError('The local console did not become ready; installation is being rolled back.')
def main():
 p=argparse.ArgumentParser(description='Install Worldkeeper Linux hosting');p.add_argument('--prefix',default='/opt/worldkeeper');p.add_argument('--listen');p.add_argument('--hostname',help='Optional DNS name used to reach this host');p.add_argument('--port',type=int);p.add_argument('--maintenance-lock-fd',type=int,help=argparse.SUPPRESS);p.add_argument('--prepared-images',action='store_true',help=argparse.SUPPRESS);args=p.parse_args()
 if os.geteuid()!=0:raise SystemExit('Run this installer with sudo.')
 if sys.platform!='linux' or os.uname().machine not in ('x86_64','amd64'):raise SystemExit('This release requires Linux x86-64.')
 root=pathlib.Path(args.prefix)
 if not root.is_absolute() or root in (pathlib.Path('/'),pathlib.Path('/usr'),pathlib.Path('/etc'),pathlib.Path('/var'),pathlib.Path('/home')) or '..' in root.parts or any(c in str(root) for c in '\n\r\0') or any(v.is_symlink() for v in (root,*root.parents)):raise SystemExit('Choose a dedicated absolute installation directory without symlinks.')
 run('docker','info','--format','{{.OSType}}');run('docker','compose','version')
 existing=root/'data/installation.json'
 if root.exists() and any(root.iterdir()) and not existing.exists():raise SystemExit('The installation directory is not empty and is not a Worldkeeper installation.')
 previous=json.loads(existing.read_text()) if existing.exists() else None
 previous_binding=json.loads((root/'auth/web.json').read_text()) if previous and (root/'auth/web.json').is_file() else {}
 args.listen=args.listen or (previous or {}).get('console_listen') or previous_binding.get('hosts',['127.0.0.1'])[-1]
 args.port=args.port if args.port is not None else 5121
 args.hostname=args.hostname or (previous or {}).get('console_hostname','')
 if args.hostname and (len(args.hostname)>253 or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?',args.hostname)):raise SystemExit('Use a DNS hostname without a scheme, port or path.')
 address=ipaddress.ip_address(args.listen)
 if address.version!=4 or not address.is_private or address.is_unspecified or address.is_multicast or args.port!=5121:raise SystemExit('Use a loopback or private LAN IPv4 address. This client uses only TCP/UDP port 5121.')
 install_id=previous['id'] if previous else secrets.token_hex(6)
 if not re.fullmatch('[a-f0-9]{12}',install_id):raise SystemExit('Invalid existing installation identity.')
 for name in run('docker','ps','--filter','label=worldkeeper.installation='+install_id,'--filter','label=worldkeeper.world','--format','{{.Names}}').splitlines():
  bindings=json.loads(run('docker','inspect','--format','{{json .HostConfig.PortBindings}}',name)) or {}
  if any(k!='5121/udp' or any(b['HostPort']!='5121' for b in v) for k,v in bindings.items()):raise SystemExit('Stop existing game servers before upgrading to the single-port client. Their files and databases will be retained.')
 root.mkdir(parents=True,exist_ok=True)
 from maintenance_lock import acquire
 maintenance_fd=acquire(root,args.maintenance_lock_fd)
 data=root/'data';auth=root/'auth';runpath=root/'run';release=root/'releases'/VERSION
 for child in (data,auth,runpath,root/'releases',release,existing,auth/'admin.key',auth/'web.json',root/'compose.json',root/'access.txt'):
  if child.is_symlink():raise SystemExit('Installation paths must not be symbolic links.')
 for folder in (data,auth,runpath):folder.mkdir(exist_ok=True);folder.chmod(0o700);os.chown(folder,1000,1000)
 if SOURCE!=release:
  if release.exists():shutil.rmtree(release)
  release.parent.mkdir(exist_ok=True);shutil.copytree(SOURCE,release,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 image='worldkeeper-client:'+VERSION;engine='worldkeeper-engine:'+VERSION;database_image='worldkeeper-database:'+VERSION;nwsync_image='worldkeeper-nwsync:'+VERSION;edge_image='worldkeeper-edge:'+VERSION;updater_image='worldkeeper-updater:'+VERSION
 if not args.prepared_images:
  subprocess.run(['docker','build','--pull','--no-cache','-t',image,str(release)],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
  subprocess.run(['docker','build','--pull','--no-cache','-t',engine,str(release/'runtime')],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
  subprocess.run(['docker','build','--pull','--no-cache','-t',database_image,str(release/'database')],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
  subprocess.run(['docker','build','--pull','--no-cache','-t',nwsync_image,str(release/'nwsync')],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
  subprocess.run(['docker','build','--pull','--no-cache','-t',edge_image,str(release/'edge')],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
  subprocess.run(['docker','build','--pull','--no-cache','-f',str(release/'updater/Dockerfile'),'-t',updater_image,str(release)],check=True,env=dict(os.environ,DOCKER_HOST='unix:///var/run/docker.sock'))
 updater_id=run('docker','image','inspect','--format','{{.Id}}',updater_image)
 nwsync_id=run('docker','image','inspect','--format','{{.Id}}',nwsync_image);edge_id=run('docker','image','inspect','--format','{{.Id}}',edge_image)
 database_id=run('docker','image','inspect','--format','{{.Id}}',database_image)
 engine_id=run('docker','image','inspect','--format','{{.Id}}',engine);console_id=run('docker','image','inspect','--format','{{.Id}}',image)
 network='wkc-'+install_id+'-games'
 networks=json.loads(run('docker','network','ls','--filter','name=^'+network+'$','--format','json') or '{}')
 if networks:
  labels=json.loads(run('docker','network','inspect','--format','{{json .Labels}}',network))
  if labels.get('worldkeeper.installation')!=install_id:raise SystemExit('Existing network belongs to another owner')
 else:run('docker','network','create','--label','worldkeeper.installation='+install_id,network)
 previous_web=(auth/'web.json').read_text() if (auth/'web.json').exists() else None
 edge=data/'web-edge';public=data/'public-nwsync'
 for folder in (edge,public):
  if folder.is_symlink():raise SystemExit('Unsafe web delivery directory.')
  folder.mkdir(exist_ok=True);folder.chmod(0o700);os.chown(folder,1000,1000)
 if not (edge/'certificate.pem').exists():
  run('docker','run','--rm','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges','--user','1000:1000','--entrypoint','openssl','-v',str(edge)+':/edge:rw',edge_id,'req','-x509','-newkey','rsa:3072','-sha256','-nodes','-days','365','-keyout','/edge/private-key.pem','-out','/edge/certificate.pem','-subj','/CN=Worldkeeper local host','-addext','basicConstraints=critical,CA:FALSE','-addext','keyUsage=critical,digitalSignature,keyEncipherment','-addext','extendedKeyUsage=serverAuth','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1'+(',IP:'+args.listen if args.listen!='127.0.0.1' else '')+(',DNS:'+args.hostname if args.hostname else ''))
 for file in (edge/'certificate.pem',edge/'private-key.pem'):file.chmod(0o600)
 cfg={'version':VERSION,'id':install_id,'host_data':str(data),'engine_image':engine_id,'database_image':database_id,'nwsync_image':nwsync_id,'edge_image':edge_id,'updater_image':updater_id,'console_port':args.port,'single_game_port':True,'console_listen':args.listen,'console_hostname':args.hostname,'nwsync_origin':'' if address.is_loopback else 'http://'+(args.hostname or args.listen)+':'+str(args.port),'state_backend':'mariadb','network':network};write(existing,cfg,uid=1000)
 key=auth/'admin.key'
 if not key.exists():write(key,secrets.token_urlsafe(32)+'\n',uid=1000)
 web={'hosts':list(dict.fromkeys(['localhost','127.0.0.1',args.listen]+([args.hostname] if args.hostname else []))),'port':args.port};write(auth/'web.json',web,uid=1000)
 common={'image':console_id,'restart':'unless-stopped','read_only':True,'user':'1000:1000','cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],'tmpfs':['/tmp:rw,noexec,nosuid,size=64m,uid=1000,gid=1000'],'pids_limit':128,'mem_limit':'512m','logging':{'driver':'json-file','options':{'max-size':'10m','max-file':'3'}},'labels':{'worldkeeper.installation':install_id}}
 services={'agent':dict(common,container_name='wkc-'+install_id+'-agent',command=['python','-m','worldkeeper.agent'],group_add=[str(os.stat('/var/run/docker.sock').st_gid)],volumes=[str(data)+':/data:rw',str(runpath)+':/run/worldkeeper:rw','/var/run/docker.sock:/var/run/docker.sock']),
 'console':dict(common,container_name='wkc-'+install_id+'-console',command=['python','-m','worldkeeper.web'],environment={'WORLDKEEPER_TRUST_EDGE':'1'},networks=['console'],volumes=[str(auth)+':/auth:ro',str(runpath)+':/run/worldkeeper:ro']),
 'edge':dict(common,image=edge_id,container_name='wkc-'+install_id+'-edge',networks=['default','console'],volumes=[str(edge)+':/edge:ro',str(public)+':/public:ro'],ports=[host+':'+str(args.port)+':8080' for host in dict.fromkeys(['127.0.0.1',args.listen])])}
 compose=root/'compose.json';backup=compose.read_bytes() if compose.exists() else None
 write(compose,{'name':'worldkeeper-'+install_id,'services':services,'networks':{'console':{'internal':True}}})
 from installer_database import upgrade,rollback
 database_receipt=None
 try:
  database_receipt=upgrade(root,cfg,run,write)
  run('docker','compose','-f',str(compose),'up','-d','--no-deps','agent');wait_worker(runpath/'agent.sock')
  run('docker','compose','-f',str(compose),'up','-d','--no-deps','console')
  run('docker','compose','-f',str(compose),'up','-d','--no-deps','edge')
  wait_console('http://127.0.0.1:'+str(args.port),edge/'certificate.pem')
 except Exception:
  run('docker','compose','-f',str(compose),'stop','agent','edge')
  if database_receipt:rollback(database_receipt,run)
  if previous and previous.get('state_backend')!='mariadb':restore_legacy(data)
  if previous:write(existing,previous,uid=1000)
  if previous_web:write(auth/'web.json',previous_web,uid=1000)
  if backup:
   compose.write_bytes(backup);names=['agent','console']+(['edge'] if 'edge' in json.loads(backup)['services'] else []);run('docker','compose','-f',str(compose),'up','-d','--no-deps',*names)
  raise
 if database_receipt:run('docker','rm',database_receipt['old_name'])
 write(root/'access.txt','Local console: https://'+args.listen+':'+str(args.port)+'\nAccess key: '+key.read_text().strip()+'\nKeep this file private. Use the access key once to create your local administrator username and password.\n')
 print('Worldkeeper installed. Open https://'+args.listen+':'+str(args.port))
 print('Read your local access key with: sudo cat '+str(root/'access.txt'))
 print('Existing game containers, firewall rules and router settings were not changed.')
if __name__=='__main__':main()
