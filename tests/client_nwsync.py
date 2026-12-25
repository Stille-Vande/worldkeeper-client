"""Same-port policy, authorization and safe NWSync publication boundaries."""
import hashlib,json,unittest
from types import SimpleNamespace
from unittest.mock import patch
from tests.hosting_client import Client,Web as BaseWeb
from worldkeeper import nwsync,security,access,library
from worldkeeper.common import Fault,atomic_json,checksum
from tests.client_local_modules import module_bytes,archive_bytes

class Sync(Client):
 def ready(self):
  w=self.world();h=self.root/'instances'/w['id']/'home';(h/'modules').mkdir();(h/'hak').mkdir();(h/'modules/Owned.mod').write_bytes(module_bytes(['owned']));(h/'hak/owned.hak').write_bytes(archive_bytes(b'HAK ',[('data',2017,b'2DA V2.0\n\nLABEL\n0 TEST\n')]))
  self.agent.config.update(console_port=5121,console_listen='192.168.1.20',single_game_port=True);w['port']=5121;self.agent.write(w);return w,h
 def test_urls_use_one_port_and_encryption_policy(self):
  self.assertEqual(nwsync.origin(self.agent,'http://host.example:5121'),'http://host.example:5121')
  atomic_json(self.root/'encryption.json',{'admin_https':False,'nwsync_https':True});self.assertEqual(nwsync.origin(self.agent,'http://host.example:5121'),'https://host.example:5121')
  for v in ('http://127.0.0.1:5121','http://0.0.0.0:5121','http://localhost:5121','http://host.example:5122','https://host.example','http://user:password@host.example:5121','http://host.example:5121/path','file:///etc/passwd'):
   with self.subTest(v=v),self.assertRaises(Fault):nwsync.origin(self.agent,v)
 def test_public_tree_has_no_private_paths_and_archive_withdraws_access(self):
  w,h=self.ready();w['nwsync']={'enabled':True,'hash':'a'*40};self.agent.write(w);root=nwsync.public(self.agent,w);(root/'manifests').mkdir(parents=True);(root/'manifests'/('a'*40)).write_text('test');nwsync.publish_access(self.agent,w)
  self.assertTrue(nwsync.public_file(self.root/'public-nwsync',w['id'],'manifests/'+'a'*40).exists())
  for v in ('enabled.json','../installation.json','latest','data/sha1/aa/aa/'+'b'*40):
   with self.assertRaises(Fault):nwsync.public_file(self.root/'public-nwsync',w['id'],v)
  library.archive(self.agent,w,{'confirm':True})
  with self.assertRaises(Fault):nwsync.public_file(self.root/'public-nwsync',w['id'],'manifests/'+'a'*40)
 def test_stale_missing_hash_and_missing_dependencies_fail_closed(self):
  w,h=self.ready();w['nwsync']={'enabled':True,'origin':'http://host.example:5121'}
  with self.assertRaises(Fault):nwsync.environment(self.agent,w,{})
  (h/'hak/owned.hak').unlink()
  with self.assertRaises(Fault):nwsync.sources(self.agent,w)
 def test_enabling_prepares_downloads_and_reuses_them_after_disabling(self):
  w,h=self.ready();self.agent.config.update(nwsync_image='owned-builder',nwsync_origin='http://host.example:5121')
  manifest=b'owned-manifest';sha=hashlib.sha1(manifest).hexdigest()
  def builder(method,path,body=None,**kw):
   if '/create?' in path:
    from pathlib import Path
    output=Path(next(b.split(':')[0] for b in body['HostConfig']['Binds'] if b.endswith(':/output:rw')));(output/'manifests').mkdir();(output/'manifests'/sha).write_bytes(manifest)
   return {}
  with patch.object(nwsync.threading,'Thread') as thread:
   result=nwsync.configure(self.agent,w,{'enabled':True,'origin':'http://host.example:5121','revision':checksum({}),'confirm':True})
   thread.assert_called_once();self.assertTrue(self.agent.busy)
  job=json.loads((self.root/'jobs'/(result['job']+'.json')).read_text())
  with patch.object(self.docker,'call',side_effect=builder),patch.object(self.docker,'inspect',return_value={'State':{'Running':False,'ExitCode':0}}):nwsync.run_job(self.agent,job)
  w=self.agent.world(w['id']);self.assertEqual(job['state'],'complete');self.assertFalse(self.agent.busy);self.assertEqual(w['nwsync']['hash'],sha)
  for enabled in (False,True):
   with patch.object(nwsync.threading,'Thread') as thread:
    nwsync.configure(self.agent,w,{'enabled':enabled,'origin':'http://host.example:5121','revision':checksum(w['nwsync']),'confirm':True});thread.assert_not_called()
   env={};nwsync.environment(self.agent,w,env);self.assertEqual('NWN_NWSYNCURL' in env,enabled);self.assertEqual((nwsync.public(self.agent,w)/'enabled.json').exists(),enabled)
  (nwsync.public(self.agent,w)/'manifests'/sha).unlink()
  with patch.object(nwsync.threading,'Thread') as thread:
   nwsync.configure(self.agent,w,{'enabled':True,'origin':'http://host.example:5121','revision':checksum(w['nwsync']),'confirm':True});thread.assert_called_once()
 def test_plain_module_enables_without_a_builder(self):
  w,h=self.ready();(h/'modules/Owned.mod').write_bytes(module_bytes([]))
  with patch.object(nwsync.threading,'Thread') as thread,patch.object(self.docker,'call') as docker:
   nwsync.configure(self.agent,w,{'enabled':True,'origin':'http://host.example:5121','revision':checksum({}),'confirm':True});thread.assert_not_called();docker.assert_not_called()
  self.assertTrue(w['nwsync']['enabled']);self.assertEqual(w['nwsync']['state'],'not-needed');self.assertNotIn('hash',w['nwsync'])
 def test_disabled_builds_and_retries_do_not_run(self):
  w,h=self.ready();self.agent.config['nwsync_image']='owned-builder'
  with patch.object(nwsync.threading,'Thread') as thread,patch.object(self.docker,'call') as docker:
   for fn in (lambda:nwsync.build(self.agent,w),lambda:nwsync.queue(self.agent,w,{'confirm':True,'revision':checksum({})})):
    with self.assertRaisesRegex(Fault,'Enable NWSync'):fn()
   job={'id':'a'*32,'world':w['id'],'kind':'nwsync','state':'failed'};atomic_json(self.root/'jobs'/(job['id']+'.json'),job)
   with self.assertRaisesRegex(Fault,'Enable NWSync'):self.agent.retry({'job':job['id']})
   thread.assert_not_called();docker.assert_not_called()
  self.assertFalse(self.agent.busy)
 def test_failed_enable_build_can_retry_without_failing_provisioning(self):
  w,h=self.ready();self.agent.config['nwsync_image']='owned-builder'
  with patch.object(nwsync.threading,'Thread'):
   result=nwsync.configure(self.agent,w,{'enabled':True,'origin':'http://host.example:5121','revision':checksum({}),'confirm':True})
  job=json.loads((self.root/'jobs'/(result['job']+'.json')).read_text())
  with patch.object(nwsync,'build',side_effect=Fault('Owned build failure')):nwsync.run_job(self.agent,job)
  w=self.agent.world(w['id']);self.assertEqual(w['phase'],'ready');self.assertEqual(job['state'],'failed');self.assertFalse(self.agent.busy)
  with self.assertRaises(Fault):nwsync.environment(self.agent,w,{})
  with patch.object(nwsync.threading,'Thread') as thread:
   self.agent.retry({'job':job['id']});thread.assert_called_once()
 def test_enabling_requires_ready_world_and_current_settings(self):
  w,h=self.ready();self.agent.config['nwsync_image']='owned-builder'
  data={'enabled':True,'origin':'http://host.example:5121','revision':checksum({}),'confirm':True}
  with patch.object(nwsync.threading,'Thread') as thread:
   with self.assertRaises(Fault):nwsync.configure(self.agent,w,dict(data,revision='stale'))
   w['phase']='preparing'
   with self.assertRaises(Fault):nwsync.configure(self.agent,w,data)
   thread.assert_not_called()
  self.assertNotIn('nwsync',w)
 def test_provisioning_never_prepares_nwsync(self):
  w,h=self.ready();self.agent.config['nwsync_image']='owned-builder'
  files=[{'path':'modules/Owned.mod'},{'path':'hak/owned.hak'}];original={f['path']:(h/f['path']).read_bytes() for f in files}
  manifest={'files':files,'requirements':{}}
  for edition in ('edition:owned','local:'+'a'*32):
   w.update(phase='preparing',job='a'*32);self.agent.write(w)
   job={'id':w['job'],'world':w['id'],'plan':{'id':w['id'],'edition':edition,'manifest':{}}}
   with patch('worldkeeper.agent.validate_manifest',return_value=manifest),patch.object(self.agent.repo,'fetch',side_effect=lambda f:h/f['path']),patch('worldkeeper.agent.local_modules.asset',side_effect=lambda agent,f:h/f['path']),patch.object(nwsync,'build') as build:
    self.agent.install(job);build.assert_not_called()
   saved=self.agent.world(w['id']);self.assertEqual(saved['phase'],'ready');self.assertEqual(job['state'],'complete');self.assertFalse(saved.get('nwsync',{}).get('enabled',False))
   for name,content in original.items():self.assertEqual((h/name).read_bytes(),content)
 def test_a_second_running_world_cannot_claim_udp_5121(self):
  w,h=self.ready();containers=[{'State':'running','Labels':{'worldkeeper.installation':self.agent.config['id'],'worldkeeper.world':'other-world'},'Ports':[{'Type':'udp','PublicPort':5121}]}]
  with patch.object(self.docker,'call',return_value=containers),self.assertRaisesRegex(Fault,'Stop the active world'):self.agent.start(w)
  w['port']=5122
  with self.assertRaisesRegex(Fault,'5121 only'):self.agent.start(w)
 def test_network_policy_not_available_to_viewers_or_scoped_operators(self):
  viewer={'role':'viewer','permissions':['world.read'],'worlds':['owned-world']};operator={'role':'operator','permissions':access.ROLES['operator'],'worlds':['owned-world']}
  for actor in (viewer,operator):
   with self.assertRaises(Fault):access.check(self.agent,actor,'encryption_save',{})
  with self.assertRaises(Fault):access.check(self.agent,viewer,'nwsync_build',{'id':'owned-world'})
  access.check(self.agent,operator,'nwsync_build',{'id':'owned-world'})
  with self.assertRaises(Fault):access.check(self.agent,operator,'nwsync_build',{'id':'another-world'})
 def test_gateway_has_one_external_listener_and_no_server_data_mount(self):
  conf=security.configuration({'admin_https':True,'nwsync_https':False});self.assertEqual(conf.count('listen 8080;'),1);self.assertIn('listen 127.0.0.1:8443 ssl',conf);self.assertIn('location /nwsync/ { return 404; }',conf);self.assertIn('disable_symlinks on',conf);self.assertIn('proxy_set_header X-Forwarded-Proto $scheme',conf)
  self.assertEqual(conf.count('return 308 https://$http_host$request_uri;'),1)

class Web(BaseWeb):
 def test_sync_and_encryption_writes_need_current_session_and_csrf(self):
  for action in ('nwsync_build','nwsync_settings','encryption_save'):self.assertEqual(self.post('/api/'+action,{}).status_code,401)
  csrf=self.login()
  for action in ('nwsync_build','nwsync_settings','encryption_save'):
   self.assertEqual(self.post('/api/'+action,{}).status_code,403);self.assertEqual(self.post('/api/'+action,{},**{'X-CSRF-Token':csrf}).status_code,200)

class Encryption(Client):
 def fixtures(self):
  edge=security.root(self.agent);edge.mkdir()
  for name in ('certificate.pem','private-key.pem','nginx.conf'):(edge/name).write_text('owned-old-'+name)
  self.context=patch.object(security.ssl,'SSLContext');self.context.start();self.addCleanup(self.context.stop)
  self.cert=patch.object(security,'certificate',return_value={'available':True,'expired':False,'kind':'custom certificate'});self.cert.start();self.addCleanup(self.cert.stop)
  return {'revision':checksum(security.DEFAULT),'admin_https':True,'nwsync_https':False,'confirm':True}
 def test_administration_policy_revokes_sessions_and_requests_new_signin(self):
  data=self.fixtures();session=self.admin_session()
  previous={'admin_https':False,'nwsync_https':False};atomic_json(self.root/'encryption.json',previous);data['revision']=checksum(previous)
  with patch.object(security,'edge_command') as command:result=security.change(self.agent,data)
  self.assertTrue(result['reauthenticate']);self.assertTrue(security.policy(self.agent)['admin_https']);self.assertEqual(command.call_count,2)
  with self.assertRaises(Fault):access.session(self.agent,session['token'])
 def test_gateway_rejection_restores_files_policy_and_session(self):
  data=self.fixtures();session=self.admin_session();edge=security.root(self.agent);before={p.name:p.read_bytes() for p in edge.iterdir()}
  with patch.object(security,'edge_command',side_effect=Fault('owned invalid config')),self.assertRaises(Fault):security.change(self.agent,data)
  self.assertEqual(security.policy(self.agent),security.DEFAULT);self.assertEqual({p.name:p.read_bytes() for p in edge.iterdir()},before);access.session(self.agent,session['token'])
if __name__=='__main__':unittest.main()
