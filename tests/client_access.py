"""Owned identities: authorization, immediate revocation, scopes and local sign-in."""
import secrets,time,unittest
from unittest.mock import patch
from tests.hosting_client import Client,FIXTURE_HASH,FIXTURE_PASSWORD
from worldkeeper import access
from worldkeeper.common import atomic_json,read_json,Fault,checksum
class Access(Client):
 def setUp(self):
  super().setUp();self.subject='200000000000000001';self.other='200000000000000002'
 def user(self,role='viewer',worlds=None,permissions=None):
  row={'subject':self.subject,'label':'Owned local fixture','username':'fixture','password_hash':FIXTURE_HASH,'credential_revision':1,'role':role,'permissions':access.ROLES.get(role,permissions or []),'worlds':worlds or [],'enabled':True,'created_at':1,'last_seen':1,'revision':1};atomic_json(access.user_path(self.agent,self.subject),row);return row
 def test_local_login_and_legacy_external_sessions_denied(self):
  row=self.user();result=access.authenticate(self.agent,'auth_login',{'username':'FIXTURE','password':FIXTURE_PASSWORD,'ip':'owned-ip'});self.assertEqual(result['actor']['role'],'viewer');self.assertEqual(result['actor']['worlds'],[]);self.assertNotIn('password_hash',result['actor'])
  self.assertNotIn(result['token'],str(read_json(self.root/'sessions'/(access.digest(result['token'])+'.json'))))
  for action in ('auth_login_start','auth_login_poll','auth_bootstrap'):
   with self.assertRaises(Fault):access.authenticate(self.agent,action,{})
  token=secrets.token_urlsafe(32);atomic_json(self.root/'sessions'/(access.digest(token)+'.json'),{'subject':'local-owner','expires':time.time()+300})
  with self.assertRaises(Fault):access.session(self.agent,token)
 def test_assigned_viewer_cannot_call_mutations_or_other_worlds(self):
  w=self.world();actor=self.user(worlds=[w['id']]);token=access.new_session(self.agent,actor)['token']
  for action in access.WORLD_ACTIONS:
   if access.WORLD_ACTIONS[action]!='world.read':
    with self.subTest(action=action),self.assertRaises(Fault):self.agent.authorized(action,{'id':w['id']},token)
  for action in access.HOST_ACTIONS:
   with self.subTest(action=action),self.assertRaises(Fault):self.agent.authorized(action,{},token)
  access.check(self.agent,actor,'details',{'id':w['id']})
  with self.assertRaises(Fault):access.check(self.agent,actor,'details',{'id':'another-world'})
  with self.assertRaises(Fault):self.agent.authorize_stream('local_upload',{},token)
  with self.assertRaises(Fault):self.agent.authorize_stream('player_download',{'id':'another-world'},token)
 def test_operator_scopes_and_credential_deletion_denials(self):
  actor=self.user('operator',['owned-world']);access.check(self.agent,actor,'start',{'id':'owned-world'});access.check(self.agent,actor,'settings_apply',{'id':'owned-world'})
  for action in ('dm_password','database_connection','delete_instance','archive'):
   with self.assertRaises(Fault):access.check(self.agent,actor,action,{'id':'owned-world'})
  with self.assertRaises(Fault):access.check(self.agent,actor,'start',{'id':'not-assigned'})
 def test_existing_session_uses_current_permissions_and_disabled_state(self):
  row=self.user('operator',['owned-world']);token=access.new_session(self.agent,row)['token'];access.check(self.agent,access.session(self.agent,token)[1],'start',{'id':'owned-world'})
  row['permissions']=['world.read'];atomic_json(access.user_path(self.agent,self.subject),row)
  with self.assertRaises(Fault):access.check(self.agent,access.session(self.agent,token)[1],'start',{'id':'owned-world'})
  row['enabled']=False;atomic_json(access.user_path(self.agent,self.subject),row)
  with self.assertRaises(Fault):access.session(self.agent,token)
 def test_admin_edits_are_revision_checked_and_cannot_lock_self_out(self):
  row=self.user('administrator','*');data={'subject':self.subject,'username':'fixture','label':row['label'],'role':'viewer','worlds':[],'enabled':True,'revision':checksum(row),'confirm':True}
  with self.assertRaises(Fault):access.save(self.agent,row,data)
  with self.assertRaises(Fault):access.save(self.agent,access.owner(),data|{'revision':'stale'})
  self.admin_session();access.save(self.agent,access.owner(),data);self.assertEqual(read_json(access.user_path(self.agent,self.subject))['role'],'viewer')
 def test_favorites_are_individual_and_sessions_can_be_revoked(self):
  row=self.user();token=access.new_session(self.agent,row)['token'];actor=access.ACTOR.set(row)
  try:
   from worldkeeper import library
   self.assertEqual(library.favorite_path(self.agent),self.root/'user-favorites'/(self.subject+'.json'))
  finally:access.ACTOR.reset(actor)
  access.revoke(self.agent,{'subject':self.subject,'confirm':True})
  with self.assertRaises(Fault):access.session(self.agent,token)
 def test_overview_and_history_do_not_expose_unassigned_worlds(self):
  actor=self.user(worlds=['owned-world']);data={'worlds':[{'id':'owned-world'},{'id':'private-world'}],'jobs':[{'world':'owned-world'},{'world':'private-world'}],'capacity':{'secret':True},'repository':{'connected':True}}
  result=access.filter_result(self.agent,actor,'overview',data);self.assertEqual([r['id'] for r in result['worlds']],['owned-world']);self.assertEqual(len(result['jobs']),1);self.assertNotIn('secret',result['capacity'])
  result=access.filter_result(self.agent,actor,'history',{'entries':[{'world':'private-world','actor':self.other},{'world':None,'actor':self.other},{'world':'owned-world','actor':self.other}]});self.assertEqual(len(result['entries']),1)
if __name__=='__main__':unittest.main()
