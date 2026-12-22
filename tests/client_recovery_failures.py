"""Failure injection against synthetic files and mocked Docker, never a live stack."""
import fcntl,importlib.util,json,os,shutil,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from updater.runner import Updater
from worldkeeper import snapshots,release_io,release_verify
from tests.client_release import payload
from tests.client_updates import Recovery

SPEC=importlib.util.spec_from_file_location('recovery_installer',Path(__file__).resolve().parents[1]/'client/install.py')
installer=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(installer)

class SnapshotFailures(Recovery):
 def test_corrupt_snapshot_is_rejected_before_database_removal(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  (self.u.backup/'database/ibdata1').write_text('damaged');self.calls=[]
  with self.assertRaises(ValueError):self.u.rollback()
  self.assertFalse(any(c[:2]==('docker','rm') for c in self.calls));self.u.docker.call.assert_not_called()
  self.assertEqual((self.root/'data/managed-database/data/ibdata1').read_text(),'original database')
 def test_incorrect_copy_ownership_or_permissions_never_marks_snapshot_ready(self):
  original=self.u.run
  def wrong_mode(*args,**kwargs):
   result=original(*args,**kwargs)
   if args[0]=='cp' and args[-1].endswith('/database'):(Path(args[-1])/'ibdata1').chmod(0o777)
   return result
  self.u.run=wrong_mode
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)),self.assertRaises(ValueError):self.u.snapshot()
  self.assertFalse((self.u.backup/'snapshot.json').exists())
 def test_failed_restore_verification_does_not_start_database(self):
  with patch('updater.runner.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):self.u.snapshot()
  original=self.u.run
  def damaged(*args,**kwargs):
   result=original(*args,**kwargs)
   if args[0]=='cp' and args[-1]==str(self.root/'data/managed-database/data'):(Path(args[-1])/'ibdata1').write_text('bad copy')
   return result
  self.u.run=damaged
  with self.assertRaises(ValueError):self.u.rollback()
  self.u.docker.call.assert_not_called();self.assertTrue((self.u.backup/'failed-database/ibdata1').is_file())
 def test_inventory_checks_uid_gid_and_rejects_links(self):
  source=self.root/'compose.json';expected=snapshots.inventory(source);expected['.']['uid']+=1
  with self.assertRaises(ValueError):snapshots.verify(source,expected)
  (self.root/'link').symlink_to(source)
  with self.assertRaises(ValueError):snapshots.inventory(self.root/'link')

class UpdateExecution(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.archive=self.root/'fixture.gz';self.info=payload(self.archive)
  u=self.u=Updater.__new__(Updater);u.root=self.root;u.info=self.info;u.cfg={'id':'a'*12,'version':'0.8.4'};u.request={'id':'b'*32};u.folder=self.root/'job';u.folder.mkdir()
  u.changed=False;u.backup=None;u.finished=threading.Event();u.heartbeat=lambda:None;u.log=(u.folder/'private.log').open('w');u.games_stopped=Mock();u.stage=Mock();u.build=Mock();u.rollback=Mock()
  (self.root/'data').mkdir();(self.root/'data/installation.json').write_text(json.dumps({'version':'0.8.4'}))
  self.save=self.root/'character.bic';self.save.write_bytes(b'untouched player progress')
  def snapshot():u.changed=True
  u.snapshot=Mock(side_effect=snapshot)
  def install(*args,**kwargs):(self.root/'data/installation.json').write_text(json.dumps({'version':'0.9.0'}))
  u.run=Mock(side_effect=install)
 def tearDown(self):self.u.log.close();self.tmp.cleanup()
 def execute(self,fail=None,rollback_failure=False):
  def download(address,limit,destination=None,*args,**kwargs):
   if fail=='download':raise OSError('interrupted')
   if fail=='checksum':raise ValueError('checksum mismatch')
   if address.endswith('.sigstore.json'):destination.write_text('{}')
   else:shutil.copyfile(self.archive,destination)
  original=tempfile.TemporaryDirectory
  def temporary(*args,**kwargs):kwargs['dir']=str(self.root);return original(*args,**kwargs)
  extract=release_io.extract;validate=release_io.validate_payload
  if fail=='archive':extract=Mock(side_effect=ValueError('invalid archive'))
  if fail=='missing_file':validate=Mock(side_effect=ValueError('missing required file'))
  if fail=='build':self.u.build.side_effect=RuntimeError('image build failed')
  if fail in ('migration','worker','console','javascript'):self.u.run.side_effect=RuntimeError(fail+' failed')
  if rollback_failure:self.u.rollback.side_effect=RuntimeError('restoration failed')
  with patch('updater.runner.tempfile.TemporaryDirectory',side_effect=temporary),patch.object(release_io,'download',side_effect=download),patch.object(release_io,'extract',side_effect=extract),patch.object(release_io,'validate_payload',side_effect=validate),patch.object(release_verify,'verify',side_effect=ValueError('untrusted publisher') if fail=='provenance' else None,return_value={'status':'VERIFIED'}):
   self.u.execute()
  self.assertEqual(self.save.read_bytes(),b'untouched player progress')
  return self.u.stage.call_args.args[0]
 def test_success_requires_installer_health_and_installed_version(self):
  self.assertEqual(self.execute(),'complete');self.u.build.assert_called_once();self.u.snapshot.assert_called_once();self.u.rollback.assert_not_called()
 def test_early_failures_leave_services_and_data_unchanged(self):
  for failure in ('download','checksum','provenance','archive','missing_file','build'):
   with self.subTest(failure=failure):
    if self.u.log.closed:self.u.log=(self.u.folder/'private.log').open('a');self.u.finished.clear()
    self.u.build.reset_mock(side_effect=True)
    self.assertEqual(self.execute(failure),'failed');self.u.snapshot.assert_not_called();self.u.rollback.assert_not_called()
 def test_install_failure_attempts_recovery_and_keeps_world_saves(self):
  for failure in ('migration','worker','console','javascript'):
   with self.subTest(failure=failure):
    if self.u.log.closed:self.u.log=(self.u.folder/'private.log').open('a');self.u.finished.clear()
    self.u.changed=False;self.u.rollback.reset_mock()
    self.assertEqual(self.execute(failure),'failed');self.u.rollback.assert_called_once()
 def test_failed_recovery_blocks_further_mutations(self):
  self.assertEqual(self.execute('migration',rollback_failure=True),'recovery_required')
 def test_concurrent_manual_installation_prevents_all_downloads(self):
  with (self.root/'.maintenance.lock').open('w') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   self.assertEqual(self.execute(),'failed');self.u.build.assert_not_called();self.u.snapshot.assert_not_called()

class InstallerReliability(unittest.TestCase):
 def test_failed_manual_recovery_blocks_future_mutations(self):
  from worldkeeper import update_jobs
  from worldkeeper.common import Fault
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);(root/'data').mkdir()
   with patch.object(installer.os,'chown') as ownership:
    installer.recovery_required(root,{'id':'a'*12,'version':'0.8.4'},'0.9.0')
   ownership.assert_called_once_with(root/'data/client-updates',1000,1000)
   agent=SimpleNamespace(root=root/'data')
   self.assertEqual(update_jobs.status(agent)['job']['state'],'recovery_required')
   with self.assertRaises(Fault):update_jobs.guard(agent,'start')
   with self.assertRaises(Fault):update_jobs.guard(agent,'update_install')
   update_jobs.guard(agent,'overview')
 def test_installer_write_never_follows_preexisting_temporary_link(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);outside=root/'unrelated';outside.write_text('preserve');(root/'.config.new').symlink_to(outside)
   with patch.object(installer.os,'fchown'):installer.write(root/'config',{'fixture':True})
   self.assertEqual(outside.read_text(),'preserve');self.assertEqual(json.loads((root/'config').read_text()),{'fixture':True})
 def test_repeated_source_install_preserves_previous_source(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);source=root/'source';source.mkdir();(source/'install.py').write_text('new');release=root/'releases/0.9.0';release.mkdir(parents=True);(release/'install.py').write_text('old')
   installer.stage_source(source,release);self.assertEqual((release/'install.py').read_text(),'new')
   self.assertEqual(next((root/'releases').glob('0.9.0-previous-*/install.py')).read_text(),'old')
   with patch.object(installer.shutil,'copytree',side_effect=OSError('disk full')),self.assertRaises(OSError):installer.stage_source(source,release)
   self.assertEqual((release/'install.py').read_text(),'new')
 def test_docker_context_cannot_redirect_local_management(self):
  with patch.dict(os.environ,{'DOCKER_CONTEXT':'other','DOCKER_HOST':'tcp://other:2375','COMPOSE_FILE':'other.yml'}):
   env=installer.docker_environment();self.assertNotIn('DOCKER_CONTEXT',env);self.assertNotIn('COMPOSE_FILE',env);self.assertEqual(env['DOCKER_HOST'],'unix:///var/run/docker.sock')
 def test_unhealthy_worker_is_not_success(self):
  from worldkeeper.docker_api import UnixHTTP
  for code in (200,401):
   connection=Mock();connection.getresponse.return_value=SimpleNamespace(status=code,read=lambda _:b'{"error":"Sign in"}')
   with patch('worldkeeper.docker_api.UnixHTTP',return_value=connection),patch.object(installer.time,'monotonic',side_effect=[0,0,181]),patch.object(installer.time,'sleep'):
    if code==401:installer.wait_worker(Path('/fixture'))
    else:
     with self.assertRaises(RuntimeError):installer.wait_worker(Path('/fixture'))
 def test_unhealthy_javascript_is_not_success(self):
  import http.client
  replies=[(401,b'login'),(200,b'Worldkeeper'),(200,b'Worldkeeper'),(404,b'missing')]
  connection=Mock();connection.getresponse.side_effect=[SimpleNamespace(status=c,read=lambda n,b=b:b) for c,b in replies]
  with patch.object(http.client,'HTTPConnection',return_value=connection),patch.object(installer.time,'monotonic',side_effect=[0,0,31]),patch.object(installer.time,'sleep'):
   with self.assertRaises(RuntimeError):installer.wait_console('http://127.0.0.1:5121')

if __name__=='__main__':unittest.main()
