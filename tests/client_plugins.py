"""Official plugin controls: owned worlds, simulated Docker and no community assets."""
import copy,json
from pathlib import Path
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import plugins,access,transfers
from worldkeeper.common import Fault

class Plugins(Client):
 def change(self,w,**data):
  return plugins.change(self.agent,w,{'revision':plugins.revision(self.agent,w),'confirm':True,**data})
 def test_default_catalog_and_legacy_manifest_profile_preserved(self):
  w=self.world();w['plugins']={'Administration':{'log_level':3},'Ruby':{'log_level':4}}
  self.agent.profiles['owned']={'NWNX_CHAT_SKIP':'n'};w['runtime_profile']='owned'
  v=plugins.listing(self.agent,w);self.assertEqual(len(v['plugins']),47)
  self.assertTrue(all(r['url'].startswith('https://github.com/nwnxee/unified/tree/'+plugins.CATALOG['source_commit']) for r in v['plugins']))
  self.assertEqual({r['name'] for r in v['plugins'] if r['enabled']},{'Administration','Ruby','Chat','ServerLogRedirector'})
  self.agent.start(w);env=self.docker.body['Env'];self.assertIn('NWNX_RUBY_SKIP=n',env);self.assertIn('NWNX_ADMINISTRATION_LOG_LEVEL=3',env)
  self.assertEqual(w['plugins'],{'Administration':{'log_level':3},'Ruby':{'log_level':4}})
 def test_save_disable_restore_stale_revision_and_running_guard(self):
  w=self.world();before=copy.deepcopy(w['plugins']);revision=plugins.revision(self.agent,w)
  self.change(w,plugins={'Administration':False,'Experimental':True,'ServerLogRedirector':False});w=self.agent.world(w['id'])
  with self.assertRaises(Fault):plugins.change(self.agent,w,{'revision':revision,'confirm':True,'plugins':{}})
  self.agent.start(w);env=self.docker.body['Env'];self.assertIn('NWNX_ADMINISTRATION_SKIP=y',env);self.assertIn('NWNX_SERVERLOGREDIRECTOR_SKIP=y',env);self.assertIn('NWNX_CORE_LOAD_EXPERIMENTAL_PLUGIN=y',env)
  with self.assertRaises(Fault):self.change(w,plugins={'Chat':True})
  self.agent.stop(w);self.change(w,reset=True);w=self.agent.world(w['id']);self.assertEqual(w['plugins'],before);self.assertEqual(w['plugin_overrides'],{})
  self.change(w,enabled=False);w=self.agent.world(w['id']);self.agent.start(w);self.assertIn('NWNX_ENABLED=false',self.docker.body['Env'])
 def test_reject_unlisted_parameters_non_booleans_and_database_disable(self):
  w=self.world()
  for data in ({'plugins':{'LD_PRELOAD':True}},{'plugins':{'SQL':'false'}},{'enabled':1},{'dotnet_new_bootstrap':'yes'},{'env':{'PATH':'bad'}},{'dotnet_assembly':'../../host'},{'dotnet_assembly':'/host/code'},{'dotnet_assembly':'dotnet/a.dll'}):
   with self.subTest(data=data),self.assertRaises(Fault):self.change(w,**data)
  w['database']='mariadb'
  for data in ({'enabled':False},{'plugins':{'SQL':False}}):
   with self.assertRaises(Fault):self.change(w,**data)
  self.assertTrue(next(r for r in plugins.listing(self.agent,w)['plugins'] if r['name']=='SQL')['locked'])
 def test_dotnet_requires_world_local_assembly_and_rejects_symlink(self):
  w=self.world();self.change(w,plugins={'DotNET':True},dotnet_assembly='dotnet/NWN');w=self.agent.world(w['id'])
  with self.assertRaises(Fault):self.agent.start(w)
  home=self.root/'instances'/w['id']/'home';(home/'dotnet').mkdir();(home/'dotnet/NWN.runtimeconfig.json').write_text('{}')
  (home/'dotnet/NWN.dll').symlink_to(self.root/'installation.json')
  with self.assertRaises(Fault):self.agent.start(w)
  (home/'dotnet/NWN.dll').unlink();(home/'dotnet/NWN.dll').write_bytes(b'fixture-not-executed')
  self.agent.start(w);self.assertIn('NWNX_DOTNET_ASSEMBLY=/nwn/home/dotnet/NWN',self.docker.body['Env']);self.assertIn('NWNX_SWIG_DOTNET_SKIP=y',self.docker.body['Env']);self.assertIn('NWNX_DOTNET_NEW_BOOTSTRAP=true',self.docker.body['Env'])
 def test_scoped_server_authorization_and_no_secret_values_in_listing(self):
  w=self.world();actor={'subject':'owned','role':'operator','permissions':['world.read','world.settings'],'worlds':[w['id']]}
  access.check(self.agent,actor,'plugins_save',{'id':w['id']})
  with self.assertRaises(Fault):access.check(self.agent,actor,'plugins_save',{'id':'other-world'})
  actor['permissions']=['world.read']
  with self.assertRaises(Fault):access.check(self.agent,actor,'plugins_save',{'id':w['id']})
  self.assertNotIn('synthetic',json.dumps(plugins.listing(self.agent,w)))
 def test_release_contains_all_upstream_plugin_libraries(self):
  dockerfile=(Path(__file__).resolve().parents[1]/'client/runtime/Dockerfile').read_text()
  self.assertIn('COPY --from=upstream /nwn/nwnx /nwn/nwnx',dockerfile);self.assertNotIn('rm -f /nwn/nwnx',dockerfile)
