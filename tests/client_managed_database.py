"""Networkless DB policy and socket protocol tests; no extra database server is started."""
import asyncio,json,struct,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from tests.hosting_client import Client
from worldkeeper import managed_database as managed,mariadb_relay as relay
from worldkeeper.common import Fault,atomic_json

class Database(Client):
 def test_private_container_has_no_network_ports_or_privileged_mounts(self):
  self.agent.config['database_image']='owned-image';body=managed.body(self.agent);host=body['HostConfig']
  self.assertTrue(body['NetworkDisabled']);self.assertEqual(host['NetworkMode'],'none');self.assertFalse(host.get('PortBindings'));self.assertEqual(body['User'],'1000:1000');self.assertTrue(host['ReadonlyRootfs']);self.assertEqual(host['CapDrop'],['ALL']);self.assertIn('--skip-networking',body['Cmd']);self.assertIn('--skip-ssl',body['Cmd']);self.assertIn('--local-infile=0',body['Cmd']);self.assertTrue(all('/managed-database/' in mount for mount in host['Binds']));self.assertFalse(any('PASSWORD=' in v for v in body['Env']))
 def test_schema_and_account_are_unique_and_grants_are_scoped(self):
  w=self.world();w['database']='mariadb';self.agent.write(w);cursor=Mock();conn=Mock();conn.__enter__=Mock(return_value=conn);conn.__exit__=Mock(return_value=False);conn.cursor.return_value.__enter__=Mock(return_value=cursor);conn.cursor.return_value.__exit__=Mock(return_value=False)
  with patch.object(managed,'ensure'),patch.object(managed,'connect',return_value=conn),patch.object(managed,'seed'),patch.object(managed,'relay'):
   managed.prepare(self.agent,w)
  db,user=managed.identity(w);other=managed.identity(w|{'id':'another-world'});self.assertNotEqual((db,user),other);queries=[call.args[0] for call in cursor.execute.call_args_list];self.assertTrue(any('`'+db+'`.*' in q for q in queries));self.assertFalse(any('ON *.*' in q or 'GRANT OPTION' in q for q in queries));self.assertTrue(any('MAX_USER_CONNECTIONS 8 MAX_STATEMENT_TIME 60' in q for q in queries));self.assertEqual(self.agent.world(w['id'])['database_provider'],'managed')
  data=self.agent.overview();secret=json.loads((self.root/'instances'/w['id']/'database.json').read_text())['password'];self.assertNotIn(secret,json.dumps(data))
 def test_other_installations_database_cannot_be_reused(self):
  self.docker.value={'Config':{'Labels':{'worldkeeper.installation':'someone-else','worldkeeper.service':'mariadb'}},'State':{'Running':True}}
  with self.assertRaises(Fault):managed.engine(self.agent)
 def test_managed_socket_paths_fit_unix_limit_and_master_is_not_world_mounted(self):
  w=self.world();w.update(id='a'*37,database='mariadb',database_provider='managed');self.agent.config['host_data']='/opt/worldkeeper/data'
  path=Path('/data/db-links')/w['id']/w['id']/'mysqld.sock';self.assertLess(len(str(path)),108)
  with patch.object(managed,'ensure'),patch.object(self.agent,'ensure_database_relay',return_value={'database':'owned','username':'owned','password':'synthetic'}):
   env={};binds=[];self.agent.database_environment(w,env,binds)
  self.assertEqual(len(binds),1);self.assertIn('/db-links/',binds[0]);self.assertNotIn('/managed-database/',binds[0]);self.assertTrue(binds[0].endswith(':/run/mysqld:ro'));self.assertEqual(env['NWNX_SQL_HOST'],'localhost');self.assertEqual(env['NWNX_SQL_PORT'],'0')

class Writer:
 def __init__(self):self.data=bytearray()
 def write(self,value):self.data.extend(value)
 async def drain(self):pass

def packet(sequence,value):return len(value).to_bytes(3,'little')+bytes([sequence])+value

def reader(value):
 r=asyncio.StreamReader();r.feed_data(value);r.feed_eof();return r

def hello():return b'\x0a11.8.6\0'+struct.pack('<I',1)+b'12345678\0'+b'\x00\x82'+b'\x21\x02\0\0\0'+b'\0'*20

def auth(user):return (0x8200).to_bytes(4,'little')+b'\0'*28+user.encode()+b'\0\0'

class SocketIsolation(unittest.IsolatedAsyncioTestCase):
 async def test_private_handshake_allows_only_assigned_account(self):
  for user,allowed in [('world-a',True),('world-b',False),('root',False)]:
   client,up=Writer(),Writer();server=reader(packet(0,hello())+packet(2,b'\0'));source=reader(packet(1,auth(user)))
   if allowed:self.assertTrue(await relay.private(source,client,server,up,lambda name:name=='world-a'));self.assertIn(auth(user),up.data)
   else:
    with self.assertRaises(Fault):await relay.private(source,client,server,up,lambda name:name=='world-a')
    self.assertEqual(up.data,b'')
 async def test_change_user_is_blocked_before_forwarding(self):
  up=Writer()
  with self.assertRaises(Fault):await relay.client_packets(reader(packet(0,b'\x11world-b\0secret')),up)
  self.assertEqual(up.data,b'')
 async def test_normal_query_is_forwarded_unchanged(self):
  raw=packet(0,b'\x03SELECT 1');up=Writer()
  with self.assertRaises(asyncio.IncompleteReadError):await relay.client_packets(reader(raw),up)
  self.assertEqual(bytes(up.data),raw)
 async def test_compression_cannot_bypass_account_filter(self):
  for flag in (0x20,1<<26):
   response=(0x8200|flag).to_bytes(4,'little')+auth('world-a')[4:];up=Writer()
   with self.assertRaises(Fault):await relay.private(reader(packet(1,response)),Writer(),reader(packet(0,hello())),up,lambda user:user=='world-a')
   self.assertEqual(up.data,b'')
 async def test_wrong_sequence_cannot_bypass_command_filter(self):
  up=Writer()
  with self.assertRaises(Fault):await relay.client_packets(reader(packet(1,b'\x11world-b\0secret')),up)
  self.assertEqual(up.data,b'')
if __name__=='__main__':unittest.main()
