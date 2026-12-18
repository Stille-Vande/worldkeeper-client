"""Regression checks for the dated client security review."""
import json,threading,time
from types import SimpleNamespace
from unittest.mock import patch
from tests.hosting_client import Client
from worldkeeper import updates
from worldkeeper.agent import validate_plugins
from worldkeeper.common import Fault

class Security(Client):
 def test_slow_release_check_does_not_hold_management_lock(self):
  session=self.admin_session();entered=threading.Event();finish=threading.Event();errors=[]
  def delayed(*args):entered.set();finish.wait(3);return {'available':False}
  def request():
   try:self.agent.authorized('updates',{},session['token'])
   except Exception as error:errors.append(error)
  with patch.object(updates,'check',side_effect=delayed):
   worker=threading.Thread(target=request);worker.start();self.assertTrue(entered.wait(2))
   try:
    self.assertTrue(self.agent.lock.acquire(timeout=.5),'Release fetch blocked all management requests');self.agent.lock.release()
    self.assertEqual(self.agent.authorized('users',{},session['token'])['users'][0]['username'],'admin')
   finally:finish.set();worker.join(3)
  self.assertEqual(errors,[])
 def test_failed_release_checks_are_cached_and_concurrent_checks_rejected(self):
  with patch.object(updates.requests,'Session',side_effect=updates.requests.RequestException) as http:
   for _ in range(3):self.assertTrue(updates.check(self.agent,'0.6.4',True)['error'])
   self.assertEqual(http.call_count,1)
  self.agent.update_lock.acquire()
  try:
   with self.assertRaises(Fault):updates.check(self.agent,'0.6.4')
  finally:self.agent.update_lock.release()
 def test_release_response_is_bounded_while_streaming_and_closed(self):
  class Response:
   status_code=200;closed=False;reads=0
   def __enter__(self):return self
   def __exit__(self,*args):self.closed=True
   def iter_content(self,size):
    assert size==4096
    for _ in range(1000):self.reads+=1;yield b'x'*size
  response=Response()
  class HTTP:
   trust_env=True
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def get(self,url,**options):
    assert not self.trust_env and options['stream'] and not options['allow_redirects'];return response
  with patch.object(updates.requests,'Session',return_value=HTTP()):result=updates.check(self.agent,'0.6.3')
  self.assertTrue(result['error']);self.assertEqual(response.reads,5);self.assertTrue(response.closed)
 def test_interpreter_plugins_are_rejected_before_game_mutation(self):
  w=self.world()
  for plugin in ('Ruby','RUBY','DotNET','SWIG_DotNET'):
   w['plugins']=[plugin]
   with self.assertRaises(Fault):self.agent.start(w)
   self.assertIsNone(self.docker.body)
  validate_plugins(['Administration','SQL'])
