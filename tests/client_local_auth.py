"""Access-key setup, local password boundaries and immediate revocation."""
import json,secrets,time,unittest
from unittest.mock import patch
from tests.hosting_client import Client,Web,FIXTURE_PASSWORD,FIXTURE_HASH
from worldkeeper import access,passwords
from worldkeeper.common import Fault,read_json,atomic_json,checksum

class LocalWeb(Web):
 def test_module_defaults_are_authenticated_get_with_the_selected_edition(self):
  from types import SimpleNamespace
  from unittest.mock import Mock
  from worldkeeper import web,library
  key='edition:owned-adventure'
  path='/api/edition_defaults?edition='+key
  self.assertEqual(self.client.get(path,base_url=self.base).status_code,401)
  csrf=self.login();original=web.call.side_effect
  repo=Mock();repo.request.return_value={'id':key,'type':'edition','title':'Owned adventure','downloads':[{'audience':'server','ready':True,'requirements':{'memory_gib':8,'config':{'module':'Original Filename.mod'}}}]}
  def rpc(action,data):
   return library.provisioning_defaults(SimpleNamespace(repo=repo),data) if action=='edition_defaults' else original(action,data)
  with patch.object(web,'call',side_effect=rpc):
   response=self.client.get(path,base_url=self.base)
   self.assertEqual(response.status_code,200)
   self.assertEqual(response.json,{'edition':key,'title':'Owned adventure','name':'Owned adventure','memory_gib':8,'module':'Original Filename.mod'})
   self.assertEqual(self.post('/api/edition_defaults',None,**{'X-CSRF-Token':csrf}).status_code,404)
   self.assertEqual(self.client.get('/api/edition_defaults',base_url=self.base).status_code,400)
  repo.request.assert_called_once_with('/v1/entry?id=edition%3Aowned-adventure')
 def test_key_grants_setup_only_and_cannot_be_reused_after_setup(self):
  self.assertEqual(self.client.get('/api/auth_status',base_url=self.base).json,{'setup_required':True})
  self.assertEqual(self.post('/api/unlock',{'key':'wrong'}).status_code,401)
  grant=self.post('/api/unlock',{'key':'owned-access-key'});self.assertNotIn('actor',grant.json)
  self.assertEqual(self.client.get('/api/overview',base_url=self.base).status_code,401)
  data={'username':'Admin','password':FIXTURE_PASSWORD,'password_confirm':FIXTURE_PASSWORD}
  self.assertEqual(self.post('/api/setup',data).status_code,403)
  self.assertEqual(self.post('/api/setup',data,Origin='http://attacker.invalid').status_code,403)
  result=self.post('/api/setup',data,**{'X-CSRF-Token':grant.json['csrf']});self.assertEqual(result.status_code,200);self.assertEqual(result.json['actor']['username'],'admin')
  self.assertNotIn(FIXTURE_PASSWORD,json.dumps(result.json));self.assertNotIn('password_hash',json.dumps(result.json))
  self.assertEqual(self.post('/api/unlock',{'key':'owned-access-key'}).status_code,409)
  self.assertEqual(self.post('/api/setup',data,**{'X-CSRF-Token':grant.json['csrf']}).status_code,409)
  self.assertEqual(self.post('/api/lock',{},**{'X-CSRF-Token':result.json['csrf']}).status_code,200)
  self.assertEqual(self.post('/api/login',{'username':'admin','password':'wrong'}).status_code,401)
  self.assertEqual(self.post('/api/login',{'username':'no-user','password':'wrong'}).json,self.post('/api/login',{'username':'admin','password':'wrong'}).json)
  signed=self.post('/api/login',{'username':'admin','password':FIXTURE_PASSWORD});self.assertEqual(signed.status_code,200);self.assertIn('HttpOnly',signed.headers['Set-Cookie']);self.assertIn('SameSite=Strict',signed.headers['Set-Cookie'])
  self.assertEqual(self.post('/api/login_start',{}).status_code,404)
 def test_setup_needs_access_key_cookie_and_password_confirmation(self):
  data={'username':'admin','password':FIXTURE_PASSWORD,'password_confirm':FIXTURE_PASSWORD}
  self.assertEqual(self.post('/api/setup',data).status_code,401)
  g=self.post('/api/unlock',{'key':'owned-access-key'}).json
  for bad in ({'password_confirm':'different'},{'password':'short','password_confirm':'short'},{'username':'../escape'}):
   self.assertEqual(self.post('/api/setup',data|bad,**{'X-CSRF-Token':g['csrf']}).status_code,400)
 def test_password_attempts_are_bounded(self):
  self.login()
  for i in range(10):self.assertEqual(self.post('/api/login',{'username':'admin','password':'wrong'}).status_code,401)
  self.assertEqual(self.post('/api/login',{'username':'ADMIN','password':'wrong'}).status_code,429)
  self.assertTrue(read_json(self.worker.root/'login-attempts.json'))

class LocalAccounts(Client):
 def create(self,actor,**kwargs):
  data={'username':'player','label':'Player','role':'viewer','worlds':[],'enabled':True,'confirm':True,'password':FIXTURE_PASSWORD,'password_confirm':FIXTURE_PASSWORD,'revision':None}|kwargs
  access.save(self.agent,actor,data);return next(r for r in access.users(self.agent) if r['username']==data['username'].lower())
 def test_unique_local_user_hash_and_password_reset(self):
  admin=self.admin_session()['actor'];user=self.create(admin);self.assertNotEqual(user['password_hash'],FIXTURE_HASH);self.assertTrue(passwords.verify(user['password_hash'],FIXTURE_PASSWORD));session=access.new_session(self.agent,access.public_user(user))
  with self.assertRaises(Fault):self.create(admin,username='PLAYER')
  listing=access.listing(self.agent);self.assertNotIn('password_hash',json.dumps(listing));self.assertNotIn(FIXTURE_PASSWORD,json.dumps(listing))
  updated='another owned passphrase';self.create(admin,subject=user['subject'],revision=checksum(user),password=updated,password_confirm=updated)
  with self.assertRaises(Fault):access.session(self.agent,session['token'])
  with self.assertRaises(Fault):access.authenticate(self.agent,'auth_login',{'username':'player','password':FIXTURE_PASSWORD})
  self.assertEqual(access.authenticate(self.agent,'auth_login',{'username':'player','password':updated})['actor']['subject'],user['subject'])
 def test_self_change_requires_current_password_and_revokes_sessions(self):
  first=self.admin_session();actor=first['actor'];second=access.new_session(self.agent,actor);data={'current_password':'wrong','password':'a new owned passphrase','password_confirm':'a new owned passphrase'}
  with self.assertRaises(Fault):access.change_password(self.agent,actor,data)
  access.session(self.agent,first['token']);access.change_password(self.agent,actor,data|{'current_password':FIXTURE_PASSWORD})
  for token in (first['token'],second['token']):
   with self.assertRaises(Fault):access.session(self.agent,token)
 def test_initial_setup_is_once_and_legacy_users_need_explicit_local_credentials(self):
  old={'subject':'200000000000000005','label':'Older identity','role':'administrator','permissions':list(access.ROLES['administrator']),'worlds':'*','enabled':True,'created_at':1,'last_seen':1,'revision':1};atomic_json(access.user_path(self.agent,old['subject']),old)
  grant=access.authenticate(self.agent,'auth_setup_start',{});data={'flow':grant['flow'],'csrf':grant['csrf'],'username':'admin','password':FIXTURE_PASSWORD,'password_confirm':FIXTURE_PASSWORD}
  result=access.authenticate(self.agent,'auth_setup',data);self.assertEqual(result['actor']['role'],'administrator')
  with self.assertRaises(Fault):access.new_session(self.agent,access.public_user(old))
  with self.assertRaises(Fault):access.authenticate(self.agent,'auth_setup',data)
  converted=self.create(result['actor'],subject=old['subject'],username='older',revision=checksum(old));self.assertEqual(converted['subject'],old['subject'])
 def test_disabled_account_and_last_administrator_protection(self):
  session=self.admin_session();admin=session['actor'];row=read_json(access.user_path(self.agent,admin['subject']))
  with self.assertRaises(Fault):access.save(self.agent,access.owner(),{'subject':row['subject'],'username':row['username'],'role':'viewer','enabled':True,'worlds':[],'revision':checksum(row),'confirm':True})
  user=self.create(admin,enabled=False)
  with self.assertRaises(Fault):access.authenticate(self.agent,'auth_login',{'username':'player','password':FIXTURE_PASSWORD})
  self.assertTrue(access.configured(self.agent))

if __name__=='__main__':unittest.main()
