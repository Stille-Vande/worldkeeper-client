"""Owned update fixtures: never deploy a game or mount a Docker socket."""
import hashlib,io,json,os,tarfile,time,unittest,tempfile,shutil
from unittest.mock import Mock
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import update_jobs,release_io,access,updates
from worldkeeper.common import Fault,atomic_json

INFO={'version':'0.8.0','filename':'worldkeeper-client-0.8.0.tar.gz','sha256':'b'*64,'bytes':123,'platform':'linux-x86_64','notes':['Owned fixture']}
class Updates(Client):
 def prepare(self):
  self.agent.config.update(version='0.7.2',updater_image='sha256:'+'a'*64,host_data=str(self.root/'host/data'))
  atomic_json(self.root/'release-check.json',{'artifact':INFO,'latest':INFO['version'],'checked_at':time.time(),'error':None})
 def begin(self,**changes):
  self.prepare()
  with patch.object(update_jobs.shutil,'disk_usage',return_value=SimpleNamespace(free=20*1024**3)):
   return update_jobs.begin(self.agent,{'confirm':True,'version':INFO['version'],'sha256':INFO['sha256']}|changes)
 def test_helper_mounts_only_owned_installation_and_has_no_listener(self):
  result=self.begin();body=self.docker.body
  self.assertTrue(result['active']);self.assertEqual(body['Image'],self.agent.config['updater_image'])
  self.assertEqual(body['HostConfig']['Binds'],[str(self.root/'host')+':'+str(self.root/'host')+':rw','/var/run/docker.sock:/var/run/docker.sock:rw'])
  self.assertNotIn('PortBindings',body['HostConfig']);self.assertTrue(body['HostConfig']['ReadonlyRootfs']);self.assertEqual(body['HostConfig']['RestartPolicy'],{'Name':'no'})
  self.assertEqual(body['Labels']['worldkeeper.service'],'updater');self.assertEqual(body['Cmd'][:3],['python','-m','updater.runner'])
 def test_unknown_fields_and_changed_release_never_launch_helper(self):
  for data in ({'url':'https://attacker.invalid'},{'sha256':'c'*64},{'version':'99.0.0'},{'confirm':False}):
   with self.assertRaises(Fault):self.begin(**data)
   self.assertIsNone(self.docker.body)
 def test_old_or_missing_manifest_and_downgrades_are_rejected(self):
  self.prepare()
  for value in ({},{'checked_at':0,'artifact':INFO},{'checked_at':time.time(),'error':'Unavailable','artifact':INFO}):
   atomic_json(self.root/'release-check.json',value)
   with self.assertRaises(Fault):update_jobs.begin(self.agent,{'confirm':True,'version':INFO['version'],'sha256':INFO['sha256']})
  self.prepare();self.agent.config['version']='0.8.0'
  with self.assertRaises(Fault):update_jobs.begin(self.agent,{'confirm':True,'version':INFO['version'],'sha256':INFO['sha256']})
 def test_running_games_and_busy_jobs_prevent_update(self):
  self.prepare()
  with patch.object(self.docker,'call',return_value=[{'Id':'owned-running-world'}]):
   with self.assertRaises(Fault):self.begin()
  self.agent.busy=True
  with self.assertRaises(Fault):self.begin()
  self.agent.busy=False;self.agent.transfer_active=True
  with self.assertRaises(Fault):self.begin()
 def test_check_permission_does_not_grant_installation_permission(self):
  self.prepare();actor={'permissions':['host.updates'],'worlds':'*','role':'custom'}
  access.check(self.agent,actor,'updates',{})
  with self.assertRaises(Fault):access.check(self.agent,actor,'update_install',{})
 def test_active_update_blocks_mutations_and_second_start(self):
  self.begin()
  for action in ('start','provision','user_save','local_upload','transfer_upload','removal'):
   with self.assertRaises(Fault):update_jobs.guard(self.agent,action)
  update_jobs.guard(self.agent,'update_status')
  with self.assertRaises(Fault):self.begin()
 def test_stopped_helper_after_apply_requires_recovery(self):
  self.begin();v=update_jobs.record(self.agent);v.update(state='installing',updated_at=time.time()-30);update_jobs.write(update_jobs.root(self.agent)/'current.json',v);self.docker.value['State']['Running']=False
  self.assertEqual(update_jobs.status(self.agent)['job']['state'],'recovery_required')
  with self.assertRaises(Fault):update_jobs.guard(self.agent,'start')
 def test_unsafe_download_hosts_and_incomplete_artifacts_rejected(self):
  for url in ('http://github.com/Stille-Vande/worldkeeper-client/releases/x','https://github.com/attacker/repo/releases/x','https://127.0.0.1/x','https://github.com@attacker.invalid/x','https://github.com:8443/Stille-Vande/worldkeeper-client/releases/x'):
   with self.assertRaises(ValueError):release_io.allowed_url(url)
  with self.assertRaises(ValueError):release_io.metadata(INFO|{'filename':'../../install.py'})
  self.assertTrue(release_io.url(INFO).endswith('/v0.8.0/worldkeeper-client-0.8.0.tar.gz'))
 def test_release_redirects_validated_before_second_request(self):
  class Response:
   status_code=302;headers={'Location':'http://127.0.0.1/private'}
   def __enter__(self):return self
   def __exit__(self,*args):pass
  with patch.object(release_io.requests.Session,'get',return_value=Response()) as get:
   with self.assertRaises(ValueError):release_io.download(release_io.LATEST,100)
   self.assertEqual(get.call_count,1)
 def test_checksum_and_size_fail_before_archive_execution(self):
  class Response:
   status_code=200
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def iter_content(self,*args):yield b'owned'
  with patch.object(release_io.requests.Session,'get',return_value=Response()):
   for sha,size in [('0'*64,5),(hashlib.sha256(b'owned').hexdigest(),6)]:
    with self.assertRaises(ValueError):release_io.download(release_io.url(INFO),20,expected_sha=sha,expected_bytes=size)
 def test_unsafe_tar_members_rejected_without_external_writes(self):
  for i,name in enumerate(('worldkeeper-client/../../outside','/absolute','worldkeeper-client/../outside')):
   p=self.root/(str(i)+'.tar.gz')
   with tarfile.open(p,'w:gz') as t:
    m=tarfile.TarInfo(name);m.size=1;t.addfile(m,io.BytesIO(b'x'))
   with self.assertRaises(ValueError):release_io.extract(p,self.root/('out'+str(i)))
 def test_extraction_modes_are_safe_under_private_helper_umask(self):
  archive=self.root/'source.tar.gz'
  with tarfile.open(archive,'w:gz') as t:
   for name in ('install.py','worldkeeper/static/updates.js','runtime/start.sh'):
    m=tarfile.TarInfo('worldkeeper-client/'+name);m.size=1;t.addfile(m,io.BytesIO(b'x'))
  previous=os.umask(0o077)
  try:source=release_io.extract(archive,self.root/'extracted')
  finally:os.umask(previous)
  self.assertEqual((source/'worldkeeper/static').stat().st_mode&0o777,0o755)
  self.assertEqual((source/'worldkeeper/static/updates.js').stat().st_mode&0o777,0o644)
  self.assertEqual((source/'runtime/start.sh').stat().st_mode&0o777,0o755)
 def test_update_state_stays_outside_database_during_restart(self):
  from worldkeeper.state_store import managed_key
  self.assertFalse(managed_key('client-updates/current.json'))
  self.assertFalse(managed_key('client-updates/'+'a'*32+'/request.json'))
class Recovery(unittest.TestCase):
 def setUp(self):
  from updater.runner import Updater
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/'installation';self.root.mkdir()
  self.u=Updater.__new__(Updater);self.u.root=self.root;self.u.cfg={'id':'a'*12,'version':'0.7.2'};self.u.request={'id':'b'*32};self.u.changed=False;self.u.backup=None;self.u.stage=Mock();self.u.games_stopped=Mock()
  self.u.old_db={'Config':{'Labels':{'worldkeeper.installation':'a'*12}},'HostConfig':{'NetworkMode':'none'},'Image':'sha256:'+'c'*64}
  self.u.docker=SimpleNamespace(inspect=Mock(return_value=self.u.old_db),call=Mock());self.calls=[]
  for name,content in [('compose.json','old compose'),('data/installation.json','old config'),('data/managed-database/data/ibdata1','original database')]:
   f=self.root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content)
  self.u.run=self.command
 def tearDown(self):self.tmp.cleanup()
 def command(self,*args,**kwargs):
  self.calls.append(args)
  if args[0]=='cp':
   source=Path(args[-2]);target=Path(args[-1])
   if source.is_dir():shutil.copytree(source,target,dirs_exist_ok=True)
   else:shutil.copy2(source,target)
  return ''
 def test_snapshot_stops_database_before_copy_and_retains_configuration(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  stop=next(i for i,c in enumerate(self.calls) if c[:2]==('docker','stop'))
  copy=next(i for i,c in enumerate(self.calls) if c[0]=='cp' and c[-1]==str(self.u.backup/'database'))
  self.assertLess(stop,copy);self.assertTrue(self.u.changed)
  self.assertEqual((self.u.backup/'database/ibdata1').read_text(),'original database')
  self.assertEqual((self.u.backup/'config/data/installation.json').read_text(),'old config')
  self.assertTrue(json.loads((self.u.backup/'snapshot.json').read_text())['ready'])
 def test_rollback_restores_old_database_image_and_configuration(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  (self.root/'data/managed-database/data/ibdata1').write_text('failed update database')
  (self.root/'compose.json').write_text('new compose');self.calls=[];self.u.rollback()
  self.assertEqual((self.root/'data/managed-database/data/ibdata1').read_text(),'original database')
  self.assertEqual((self.u.backup/'failed-database/ibdata1').read_text(),'failed update database')
  self.assertEqual((self.root/'compose.json').read_text(),'old compose')
  self.assertFalse(any(c[0]=='cp' and c[-1]==str(self.root) for c in self.calls))
  body=self.u.docker.call.call_args_list[0].args[2]
  self.assertEqual(body['Image'],self.u.old_db['Image']);self.assertEqual(body['HostConfig']['NetworkMode'],'none')
  self.assertEqual(self.calls[-1][0],'python')
 def test_incomplete_snapshot_restarts_old_database_without_replacing_data(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  (self.u.backup/'snapshot.json').unlink();self.calls=[];self.u.rollback()
  self.assertIn(('docker','start','wkc-'+'a'*12+'-mariadb'),self.calls);self.u.docker.call.assert_not_called()
  self.assertEqual((self.root/'data/managed-database/data/ibdata1').read_text(),'original database')
 def test_rollback_refuses_database_owned_by_another_installation(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  self.u.docker.inspect.return_value={'Config':{'Labels':{'worldkeeper.installation':'d'*12}}};self.calls=[]
  with self.assertRaises(ValueError):self.u.rollback()
  self.u.docker.call.assert_not_called();self.assertFalse(any(c[:2]==('docker','rm') for c in self.calls))
 def test_low_space_prevents_service_interruption(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=1)):
   with self.assertRaises(RuntimeError):self.u.snapshot()
  self.assertFalse(self.u.changed);self.assertFalse(any(c[0]=='docker' for c in self.calls))
class ConsoleHealth(unittest.TestCase):
 def test_success_requires_page_and_assets_in_addition_to_authentication(self):
  import importlib.util,http.client
  spec=importlib.util.spec_from_file_location('owned_installer',Path(__file__).resolve().parents[1]/'client/install.py');installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
  for broken in (False,True):
   replies=[(401,b'login'),(404 if broken else 200,b'Worldkeeper'),(200,b'Worldkeeper'),(200,b'WorldUpdates')]
   connection=Mock();connection.getresponse.side_effect=[SimpleNamespace(status=status,read=lambda n,body=body:body) for status,body in replies]
   with patch.object(http.client,'HTTPConnection',return_value=connection),patch.object(installer.time,'monotonic',side_effect=[0,0,31]),patch.object(installer.time,'sleep'):
    if broken:
     with self.assertRaises(RuntimeError):installer.wait_console('http://127.0.0.1:5121')
    else:
     installer.wait_console('http://127.0.0.1:5121')
     self.assertEqual([c.args[1] for c in connection.request.call_args_list],['/api/session','/','/assets/client.js','/assets/updates.js'])
if __name__=='__main__':unittest.main()

