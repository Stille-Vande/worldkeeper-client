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
 def test_prepared_lan_downloads_stay_private_until_explicitly_enabled(self):
  w,h=self.ready();self.agent.config.update(nwsync_image='owned-builder',nwsync_origin='http://host.example:5121')
  manifest=b'owned-manifest';sha=hashlib.sha1(manifest).hexdigest()
  def builder(method,path,body=None,**kw):
   if '/create?' in path:
    from pathlib import Path
    output=Path(next(b.split(':')[0] for b in body['HostConfig']['Binds'] if b.endswith(':/output:rw')));(output/'manifests').mkdir();(output/'manifests'/sha).write_bytes(manifest)
   return {}
  def build():
   with patch.object(self.docker,'call',side_effect=builder),patch.object(self.docker,'inspect',return_value={'State':{'Running':False,'ExitCode':0}}):nwsync.build(self.agent,w)
  build();self.assertFalse(nwsync.status(self.agent,w)['enabled']);self.assertEqual(w['nwsync']['hash'],sha)
  self.assertFalse((nwsync.public(self.agent,w)/'enabled.json').exists())
  with self.assertRaises(Fault):nwsync.public_file(self.root/'public-nwsync',w['id'],'manifests/'+sha)
  env={};nwsync.environment(self.agent,w,env);self.assertEqual(env,{})
  for enabled in (True,False):
   nwsync.configure(self.agent,w,{'enabled':enabled,'origin':'http://host.example:5121','revision':checksum(w['nwsync']),'confirm':True});build();self.assertEqual(w['nwsync']['enabled'],enabled)
   env={};nwsync.environment(self.agent,w,env);self.assertEqual('NWN_NWSYNCURL' in env,enabled);self.assertEqual((nwsync.public(self.agent,w)/'enabled.json').exists(),enabled)
 def test_plain_module_also_defaults_to_disabled_with_a_lan_origin(self):
  w,h=self.ready();(h/'modules/Owned.mod').write_bytes(module_bytes([]));self.agent.config.update(nwsync_image='owned-builder',nwsync_origin='http://host.example:5121')
  nwsync.build(self.agent,w);self.assertFalse(w['nwsync']['enabled']);self.assertEqual(w['nwsync']['state'],'not-needed')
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
