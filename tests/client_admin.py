"""Owned portable-admin fixtures: no existing containers or external databases."""
import hashlib,json,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import settings,library,admin,updates
from worldkeeper.common import Fault,atomic_json,checksum

class Administration(Client):
 def prepared(self):
  w=self.world();w['baseline']=dict(w['config']);self.agent.write(w)
  home=self.root/'instances'/w['id']/'home';(home/'settings.tml').write_text('# retained comment\n[ruleset.combat]\nsticky-modes = true\n[custom]\nkeep = "yes"\n')
  module=b'owned-module';sha=hashlib.sha256(module).hexdigest();cache=self.root/'cache'/sha[:2]/sha;cache.parent.mkdir(parents=True);cache.write_bytes(module)
  manifest={'manifest':{'requirements':{'memory_gib':1},'files':[{'path':'modules/Owned.mod','sha256':sha,'bytes':len(module)}],'bytes':len(module)}}
  raw=(home/'settings.tml').read_bytes();sha=hashlib.sha256(raw).hexdigest();cache=self.root/'cache'/sha[:2]/sha;cache.parent.mkdir(parents=True,exist_ok=True);cache.write_bytes(raw);manifest['manifest']['files'].append({'path':'settings.tml','sha256':sha,'bytes':len(raw)})
  atomic_json(self.root/'instances'/w['id']/'manifest.json',manifest);self.agent.prepare_settings(w);return self.agent.world(w['id'])
 def edit(self,w,**kw):return {'revision':settings.listing(self.agent,w)['revision'],**kw}
 def test_native_policy_rejects_infrastructure_unknown_types_and_running_mutations(self):
  w=self.prepared();original=(self.root/'instances/owned-world/home/settings.tml').read_bytes()
  for native in ({'net.serverport':1234},{'server.vault.mode':0},{'taskmanager.threadpool.max-size':99},{'ruleset.combat.sticky-modes':'true'},{settings.SLEEP:0},{'server.tweaks.2da-engine-cache-size':999999}):
   with self.subTest(native=native),self.assertRaises(Fault):settings.change(self.agent,w,self.edit(w,native=native,confirm=True),True)
  self.assertEqual(original,(self.root/'instances/owned-world/home/settings.tml').read_bytes());self.agent.start(w)
  with self.assertRaises(Fault):settings.change(self.agent,w,self.edit(w,native={'ruleset.combat.sticky-modes':False}),True)
 def test_review_save_restart_and_reset_use_edition_baseline(self):
  w=self.prepared();request=self.edit(w,native={'ruleset.combat.sticky-modes':False,'server.allow-player-pausing':True,settings.SLEEP:20},confirm=True)
  self.assertEqual(len(settings.change(self.agent,w,request)['changes']),3)
  settings.change(self.agent,w,request,True);w=self.agent.world(w['id']);raw=(self.root/'instances/owned-world/home/settings.tml').read_text();self.assertIn('# retained comment',raw);self.assertIn('keep = "yes"',raw)
  self.agent.start(w);env=self.docker.body['Env'];self.assertIn('NWN_PAUSEANDPLAY=1',env);self.agent.stop(w)
  rows={r['key']:r for r in settings.listing(self.agent,w)['settings']};self.assertFalse(rows['ruleset.combat.sticky-modes']['value']);self.assertTrue(rows['ruleset.combat.sticky-modes']['default'])
  settings.change(self.agent,w,self.edit(w,reset=True,confirm=True),True);w=self.agent.world(w['id']);self.assertTrue(next(r for r in settings.listing(self.agent,w)['settings'] if r['key']=='ruleset.combat.sticky-modes')['value']);self.assertEqual(w['config']['dm_password'],'synthetic-dm')
 def test_stale_review_does_not_overwrite_and_recovery_history_can_undo(self):
  w=self.prepared();request=self.edit(w,native={'ruleset.combat.sticky-modes':False},confirm=True);settings.change(self.agent,w,request,True)
  with self.assertRaises(Fault):settings.change(self.agent,self.agent.world(w['id']),request,True)
  w=self.agent.world(w['id']);history=settings.history(self.agent,w);self.assertEqual(len(history['entries']),1)
  self.assertNotIn('synthetic',json.dumps(history));settings.change(self.agent,w,self.edit(w,snapshot=history['entries'][0]['id'],confirm=True),True)
  self.assertTrue(self.agent.world(w['id'])['native_options']['ruleset.combat.sticky-modes'])
 def test_invalid_file_can_be_repaired_without_resetting_access(self):
  w=self.prepared();(self.root/'instances/owned-world/home/settings.tml').write_text('invalid [')
  self.assertTrue(settings.listing(self.agent,w)['file_error']);settings.change(self.agent,w,self.edit(w,reset=True,confirm=True),True)
  w=self.agent.world(w['id']);self.assertFalse(settings.listing(self.agent,w)['file_error']);self.assertEqual(w['config']['dm_password'],'synthetic-dm')
 def test_interrupted_settings_commit_recovers_complete_revision(self):
  w=self.prepared();request=self.edit(w,native={'ruleset.combat.sticky-modes':False},confirm=True)
  with patch.object(self.agent,'write',side_effect=OSError('owned crash')):
   with self.assertRaises(OSError):settings.change(self.agent,w,request,True)
  self.assertTrue((self.root/'instances/owned-world/settings-pending.json').exists());w=self.agent.world(w['id']);self.assertFalse(w['native_options']['ruleset.combat.sticky-modes']);self.assertFalse((self.root/'instances/owned-world/settings-pending.json').exists())
 def test_archive_restore_and_delete_preserve_shared_downloads(self):
  w=self.prepared();self.agent.start(w)
  with self.assertRaises(Fault):library.archive(self.agent,w,{'confirm':True})
  self.agent.stop(w);library.archive(self.agent,w,{'confirm':True});w=self.agent.world(w['id']);self.assertEqual(w['phase'],'archived');self.assertIsNone(self.docker.value)
  cap={'core_slots':[[6,26]],'memory_available_gib':4,'next_port':5400,'used_ports':[]}
  with patch.object(self.agent,'capacity',return_value=cap):
   plan=library.restore_preview(self.agent,w,{});library.restore(self.agent,w,{'proof':plan['proof'],'confirm':True})
  w=self.agent.world(w['id']);self.assertEqual(w['port'],5400);self.assertEqual(w['phase'],'ready');self.assertIsNone(self.docker.value)
  cache=list((self.root/'cache').glob('*/*'))
  with self.assertRaises(Fault):library.delete(self.agent,w,{'confirm':True,'name':'wrong'})
  library.delete(self.agent,w,{'confirm':True,'name':w['name']});self.assertFalse((self.root/'instances'/w['id']).exists());self.assertTrue(all(p.exists() for p in cache))
 def test_deletion_prevents_failed_job_retry_and_leaves_external_database_alone(self):
  w=self.prepared();atomic_json(self.root/'jobs'/('a'*32+'.json'),{'id':'a'*32,'world':w['id'],'state':'failed','plan':{'id':w['id']}})
  library.delete(self.agent,w,{'name':w['name'],'confirm':True})
  with self.assertRaises(Fault):self.agent.retry({'job':'a'*32})
 def test_cleanup_retains_archived_and_queued_references(self):
  w=self.prepared();library.archive(self.agent,w,{'confirm':True});extra='a'*64;root=self.root/'cache'/'aa';root.mkdir();(root/extra).write_bytes(b'unused')
  report=library.cache_inventory(self.agent)[0];self.assertEqual(report['unused_files'],1);self.assertEqual(len(report['instances']),1)
  result=library.prune(self.agent,{'confirm':True});self.assertEqual(result['bytes_removed'],6);self.assertEqual(library.cache_inventory(self.agent)[0]['files'],2)
  link=root/('b'*64);link.symlink_to(self.root/'installation.json')
  with self.assertRaises(Fault):library.cache_inventory(self.agent)
 def test_favorites_validate_public_edition_and_can_remove_offline(self):
  row={'id':'edition:owned','type':'edition','status':'ready','title':'Owned','category':'adventure','release':'1'}
  with patch.object(self.agent.repo,'request',return_value=row) as call:library.favorite(self.agent,{'edition':row['id'],'saved':True});call.assert_called_once()
  self.assertEqual(len(library.favorite_list(self.agent)['entries']),1)
  with patch.object(self.agent.repo,'request',side_effect=AssertionError('No network for removal')):library.favorite(self.agent,{'edition':row['id'],'saved':False})
  self.assertFalse(library.favorite_list(self.agent)['entries'])
 def test_progress_backup_restore_is_verified_and_keeps_pre_restore_copy(self):
  w=self.prepared();home=self.root/'instances'/w['id']/'home';(home/'servervault/user').mkdir(parents=True);(home/'servervault/user/hero.bic').write_bytes(b'original-progress')
  key=admin.backup_create(self.agent,w,{})['id'];(home/'servervault/user/hero.bic').write_bytes(b'new-progress');(home/'servervault/user/new.bic').write_bytes(b'new')
  admin.backup_restore(self.agent,w,{'backup':key,'confirm':True});self.assertEqual((home/'servervault/user/hero.bic').read_bytes(),b'original-progress');self.assertFalse((home/'servervault/user/new.bic').exists());self.assertEqual(len(admin.backup_list(self.agent,w)['entries']),2)
  (self.root/'instances'/w['id']/'progress-backups'/key/'files/servervault/user/hero.bic').write_bytes(b'corrupt')
  with self.assertRaises(Fault):admin.backup_restore(self.agent,w,{'backup':key,'confirm':True})
 def test_progress_restore_recovers_after_process_death(self):
  w=self.prepared();home=self.root/'instances'/w['id']/'home';(home/'servervault').mkdir();hero=home/'servervault/hero.bic';hero.write_bytes(b'old')
  backup=admin.backup_create(self.agent,w,{})['id'];hero.write_bytes(b'current')
  settings.change(self.agent,w,self.edit(w,native={'ruleset.combat.sticky-modes':False},confirm=True),True);w=self.agent.world(w['id']);before=(home/'settings.tml').read_bytes()
  original=admin.os.replace
  def crash(source,target):
   if str(source).endswith('/new/database'):raise SystemExit('owned simulated process death')
   return original(source,target)
  with patch.object(admin.os,'replace',side_effect=crash),self.assertRaises(SystemExit):admin.backup_restore(self.agent,w,{'backup':backup,'confirm':True})
  self.assertTrue((self.root/'instances'/w['id']/'progress-restore.json').exists());self.agent.world(w['id'])
  self.assertEqual(hero.read_bytes(),b'current');self.assertEqual((home/'settings.tml').read_bytes(),before);self.assertFalse((self.root/'instances'/w['id']/'progress-restore.json').exists())
 def test_archived_resources_are_released_and_allocation_is_rechecked(self):
  w=self.prepared()
  from unittest.mock import Mock
  with patch.object(self.agent,'capacity',return_value={'core_slots':[[7,27]],'memory_available_gib':3,'used_ports':[5399]}) as cap:
   with self.assertRaises(Fault):admin.allocation(self.agent,w,{'revision':checksum(w),'memory_gib':2,'cpus':[7,27],'port':5399,'confirm':True})
   admin.allocation(self.agent,w,{'revision':checksum(w),'memory_gib':2,'cpus':[7,27],'port':5400,'confirm':True});cap.assert_called_with(excluding=w['id'])
  w=self.agent.world(w['id']);self.assertIn(5400,self.agent.capacity()['used_ports']);library.archive(self.agent,w,{'confirm':True});self.assertNotIn(5400,self.agent.capacity()['used_ports'])
 def test_player_kick_requires_same_connection_and_never_returns_cd_key(self):
  w=self.prepared();self.agent.start(w);row={'id':'00000001','name':'Hero','player':'User','key':'private-fixture-key','dm':False}
  with patch.object(self.docker,'bridge',return_value={'players':[row]}) as bridge:
   result=admin.players(self.agent,w);self.assertNotIn('private-fixture-key',json.dumps(result));player=result['players'][0]
   with self.assertRaises(Fault):admin.player_action(self.agent,w,'kick',{'player':row['id'],'token':'old','confirm':True})
   admin.player_action(self.agent,w,'kick',{'player':row['id'],'token':player['token'],'confirm':True});self.assertEqual(bridge.call_args.args[1:4],('kick',row['id'],row['key']))
 def test_docker_cpu_rejection_updates_capacity_with_actionable_error(self):
  from worldkeeper.docker_api import Docker,UnixHTTP
  from unittest.mock import Mock
  response=Mock(status=400);response.read.return_value=json.dumps({'message':'Requested CPUs are not available - requested 19,39, available: 0-16,20-36'}).encode()
  connection=Mock();connection.getresponse.return_value=response
  with patch('worldkeeper.docker_api.UnixHTTP',return_value=connection):
   with self.assertRaises(Fault) as caught:Docker().call('POST','/containers/create',{})
  self.assertIn('Overview & access',str(caught.exception));self.assertNotIn(19,caught.exception.available_cpus)
  w=self.prepared()
  with patch.object(self.docker,'call',side_effect=caught.exception),self.assertRaises(Fault):self.agent.start(w)
  report=json.loads((self.root/'engine-cpus.json').read_text());self.assertNotIn(39,report['cpus'])
 def test_updates_are_fixed_origin_bounded_and_report_stale_failures(self):
  class Response:
   status_code=200
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def iter_content(self,size):yield json.dumps({'version':'99.0.0','filename':'worldkeeper-client-99.0.0.tar.gz','sha256':'a'*64,'bytes':3000,'platform':'linux-x86_64','notes':['Owned release']}).encode()
  with patch.object(updates.requests.Session,'get',return_value=Response()) as get:
   result=updates.check(self.agent,'0.2.0',True);self.assertTrue(result['available']);self.assertEqual(get.call_args.args[0],updates.URL);self.assertFalse(get.call_args.kwargs['allow_redirects'])
   self.assertIn('sudo python3 install.py',result['command']);self.assertNotIn('install.sh',result['command'])
  with patch.object(updates.requests.Session,'get',side_effect=updates.requests.RequestException()),patch.object(updates.time,'time',return_value=time.time()+4000):
   result=updates.check(self.agent,'0.2.0',True);self.assertTrue(result['error']);self.assertEqual(result['latest'],'99.0.0')

if __name__=='__main__':unittest.main()
