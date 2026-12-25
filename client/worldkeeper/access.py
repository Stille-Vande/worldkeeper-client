"""Local MariaDB accounts and immediate per-user/per-world authorization."""
import contextvars,hashlib,hmac,re,secrets,time
from . import passwords
from .common import Fault,require,read_json,atomic_json,json_paths,remove_json,checksum
ACTOR=contextvars.ContextVar('worldkeeper_actor',default=None)
PERMISSIONS={
 'host.transfers':'Export and import all private worlds, including game credentials and player data',
 'world.read':'View assigned servers, settings and logs','world.control':'Start, stop and restart assigned servers',
 'world.settings':'Edit settings, NWNX plugins, chapters and resource allocation','world.players':'Save, broadcast to and disconnect players',
 'world.backups':'Create, restore and remove progress backups','world.credentials':'Reveal or change game/database credentials',
 'world.archive':'Archive and restore assigned servers','world.delete':'Permanently delete assigned servers','host.provision':'Provision new servers',
 'host.imports':'Import, review and remove local module packages','host.downloads':'Manage the download cache',
 'host.databases':'View database service/usage and initialize it','host.users':'Manage users and access rights','history.read':'Read permitted administration activity',
 'host.update_install':'Install client updates (host-administrator authority)','host.updates':'Check client updates','host.security':'Manage encryption, certificates and public directories'}
ROLES={'viewer':['world.read'],'operator':['world.read','world.control','world.settings','world.players','world.backups','history.read'],'administrator':list(PERMISSIONS)}
WORLD_ACTIONS={'plugins':'world.read','plugins_save':'world.settings','nwsync_status':'world.read','nwsync_settings':'world.settings','nwsync_build':'world.settings','details':'world.read','logs':'world.read','native_settings':'world.read','settings_history':'world.read','players':'world.read','backups':'world.read','player_download':'world.read',
 **{k:'world.control' for k in ('start','stop','restart')},**{k:'world.settings' for k in ('settings','reset_settings','settings_preview','settings_apply','allocation','chapter')},
 **{k:'world.credentials' for k in ('credentials','dm_password','database','database_connection')},**{k:'world.players' for k in ('broadcast','save_players','kick')},
 **{k:'world.backups' for k in ('backup_create','backup_restore','backup_delete')},**{k:'world.archive' for k in ('archive','restore_preview','restore')},'delete_instance':'world.delete'}
HOST_ACTIONS={'encryption_status':'host.security','encryption_save':'host.security',**{k:'host.provision' for k in ('edition_defaults','plan','provision','retry')},**{k:'host.imports' for k in ('local_list','local_detail','local_create','local_upload_begin','local_upload_check','local_draft','local_preview','local_scan','local_finalize','local_remove','local_favorite','local_drop_upload','local_upload')},
 **{k:'host.downloads' for k in ('downloads','cache_prune')},**{k:'host.databases' for k in ('database_status','database_initialize')},
 **{k:'host.users' for k in ('users','user_save','user_revoke_sessions','management_status')},'update_install':'host.update_install','update_status':'host.updates','updates':'host.updates','history':'history.read'}
OPEN_ACTIONS={'overview','favorites','favorite','password_change'}
HOST_ACTIONS.update({k:'host.transfers' for k in ('transfer_list','transfer_status','transfer_export','transfer_download','transfer_begin','transfer_upload','transfer_review','transfer_import','transfer_remove')})
HOST_ACTIONS['catalogs_save']='host.security'
def digest(v):return hashlib.sha256(v.encode()).hexdigest()
def user_path(agent,subject):
 require(isinstance(subject,str) and re.fullmatch(r'(?:local-[a-f0-9]{32}|[0-9]{17,20})',subject),'Invalid local user.');return agent.root/'users'/(subject+'.json')
def users(agent):return [row for p in json_paths(agent.root/'users','*.json') if (row:=read_json(p))]
def configured(agent):return bool(read_json(agent.root/'authentication.json',{}).get('initialized') or any(r.get('password_hash') and r.get('username') for r in users(agent)))
def username(value):
 require(isinstance(value,str) and re.fullmatch('[A-Za-z][A-Za-z0-9_.-]{2,31}',value),'Use a username of 3–32 letters, numbers, dots, underscores or dashes, starting with a letter.')
 return value.lower()
def public_user(row):
 result={k:row[k] for k in ('subject','label','role','permissions','worlds','enabled','created_at','last_seen','revision')}
 result.update(username=row.get('username',''),has_password=bool(row.get('password_hash')))
 if row['role']=='administrator':result['permissions']=list(ROLES['administrator'])
 return result
def owner():return {'subject':'local-owner','label':'Local administrator','role':'owner','permissions':list(PERMISSIONS),'worlds':'*','enabled':True,'revision':1}
def all_worlds(actor):return actor['worlds']=='*'
def can_world(actor,key):return all_worlds(actor) or key in actor['worlds']
def has(actor,permission):return permission in actor['permissions']
def prune(agent,directory):
 now=time.time()
 for path in json_paths(agent.root/directory,'*.json'):
  if read_json(path,{}).get('expires',0)<=now:remove_json(path)
def new_session(agent,actor):
 prune(agent,'sessions');require(len(json_paths(agent.root/'sessions','*.json'))<500,'Too many local sessions.',429)
 user=read_json(user_path(agent,actor['subject']),{});require(user.get('password_hash') and user.get('enabled'),'Local account is unavailable.',403)
 token=secrets.token_urlsafe(32);row={'subject':actor['subject'],'csrf':secrets.token_urlsafe(24),'expires':time.time()+12*3600,'created_at':time.time(),'method':'local-password','credential_revision':user.get('credential_revision',1)};atomic_json(agent.root/'sessions'/(digest(token)+'.json'),row)
 return {'token':token,'csrf':row['csrf'],'actor':public_user(user)}
def session(agent,token):
 require(isinstance(token,str) and re.fullmatch('[A-Za-z0-9_-]{43}',token),'Sign in to the local console.',401)
 path=agent.root/'sessions'/(digest(token)+'.json');row=read_json(path);require(row and row['expires']>time.time() and row.get('method')=='local-password','Your local session expired. Sign in again.',401)
 actor=read_json(user_path(agent,row['subject']));require(actor and actor['enabled'] and actor.get('password_hash') and actor.get('username'),'This account is disabled. Contact the local administrator.',403)
 require(row.get('credential_revision')==actor.get('credential_revision',1),'Your password changed. Sign in again.',401)
 return row,public_user(actor)
def throttle(agent,data,login):
 now=time.time();path=agent.root/'login-attempts.json';records={k:v for k,v in read_json(path,{}).items() if v['expires']>now}
 keys=[('global',100),('ip:'+digest(str(data.get('ip','unknown'))[:64]),20),('user:'+digest(login),10)]
 for key,limit in keys:require(records.get(key,{}).get('count',0)<limit,'Too many sign-in attempts. Wait ten minutes.',429)
 require(len(records)<2000,'Too many sign-in attempts. Wait ten minutes.',429)
 for key,_ in keys:
  item=records.setdefault(key,{'expires':now+600,'count':0});item['count']+=1
 atomic_json(path,records)
def authenticate(agent,action,data,token=''):
 if action=='auth_status':return {'setup_required':not configured(agent)}
 if action=='auth_session':
  row,actor=session(agent,token);return {'csrf':row['csrf'],'actor':actor}
 if action=='auth_logout':session(agent,token);remove_json(agent.root/'sessions'/(digest(token)+'.json'));return {'ok':True}
 if action=='auth_setup_start':
  require(not configured(agent),'Initial setup is complete. Sign in with your local account.',409)
  prune(agent,'login-flows');require(len(json_paths(agent.root/'login-flows','*.json'))<50,'Too many setup attempts. Wait ten minutes.',429)
  key=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(24);atomic_json(agent.root/'login-flows'/(digest(key)+'.json'),{'kind':'local-setup','csrf':csrf,'expires':time.time()+600})
  return {'flow':key,'csrf':csrf,'setup_required':True}
 if action=='auth_setup':
  require(not configured(agent),'Initial setup is complete. Sign in with your local account.',409)
  flow=data.get('flow','');require(isinstance(flow,str) and re.fullmatch('[A-Za-z0-9_-]{43}',flow),'Enter the access key first.',401)
  path=agent.root/'login-flows'/(digest(flow)+'.json');grant=read_json(path,{})
  require(grant.get('kind')=='local-setup' and grant['expires']>time.time(),'Setup expired. Enter the access key again.',401)
  require(isinstance(data.get('csrf'),str) and hmac.compare_digest(grant['csrf'],data['csrf']),'Session check failed.',403)
  login=username(data.get('username'));require(not any(r.get('username')==login for r in users(agent)),'That username is already in use.',409)
  hashed=passwords.create(data.get('password'),data.get('password_confirm'));subject='local-'+secrets.token_hex(16)
  row={'subject':subject,'username':login,'label':login,'role':'administrator','permissions':list(ROLES['administrator']),'worlds':'*','enabled':True,'created_at':time.time(),'last_seen':time.time(),'revision':1,'credential_revision':1,'password_hash':hashed}
  atomic_json(user_path(agent,subject),row);atomic_json(agent.root/'authentication.json',{'initialized':True,'method':'local-password','created_at':time.time()})
  for p in json_paths(agent.root/'login-flows','*.json')+json_paths(agent.root/'sessions','*.json'):remove_json(p)
  agent.audit(None,'Local administrator created',login);return new_session(agent,public_user(row))
 require(action=='auth_login','Unknown sign-in operation.',404)
 require(configured(agent),'Use the access key to create the first administrator.',409)
 login=data.get('username','');login=login.lower() if isinstance(login,str) and len(login)<=32 else '';throttle(agent,data,login)
 row=next((r for r in users(agent) if r.get('username')==login and login),None)
 valid=passwords.verify((row or {}).get('password_hash'),data.get('password'))
 require(valid and row and row.get('enabled'),'Incorrect username or password.',401)
 row['last_seen']=time.time();atomic_json(user_path(agent,row['subject']),row)
 # Successful credentials clear this user's failure bucket only. IP/global bounds remain.
 path=agent.root/'login-attempts.json';limits=read_json(path,{});limits.pop('user:'+digest(login),None);atomic_json(path,limits)
 agent.audit(None,'Local sign-in',login);return new_session(agent,public_user(row))

def change_password(agent,actor,data):
 path=user_path(agent,actor['subject']);row=read_json(path);throttle(agent,data,'password:'+actor['subject'])
 require(passwords.verify(row.get('password_hash'),data.get('current_password')),'Current password is incorrect.',401)
 row['password_hash']=passwords.create(data.get('password'),data.get('password_confirm'));row['credential_revision']=row.get('credential_revision',1)+1;row['revision']+=1;atomic_json(path,row)
 revoke(agent,{'subject':actor['subject'],'confirm':True});agent.audit(None,'Local password changed',row['username']);return {'ok':True,'reauthenticate':True}

def check(agent,actor,action,data):
 if action in OPEN_ACTIONS:return
 if action in WORLD_ACTIONS:
  require(has(actor,WORLD_ACTIONS[action]) and can_world(actor,data.get('id')),'You do not have permission for this server action.',403);return
 permission=HOST_ACTIONS.get(action);require(permission and has(actor,permission),'Your account does not have permission for this action.',403)
 if action=='retry':
  require(isinstance(data.get('job'),str) and re.fullmatch('[a-f0-9]{32}',data['job']),'Invalid job.')
  job=read_json(agent.root/'jobs'/(str(data.get('job'))+'.json'),{});require(can_world(actor,job.get('world')),'You cannot retry another user’s server.',403)
 if action=='provision':
  require(isinstance(data.get('proof'),str) and re.fullmatch('[a-f0-9]{32}',data['proof']),'Invalid review.')
  plan=read_json(agent.root/'plans'/(str(data.get('proof'))+'.json'),{});require(actor['role'] in ('owner','administrator') or plan.get('actor')==actor['subject'],'This provisioning review belongs to another user.',403)

def listing(agent):
 rows=[public_user(row)|{'edit_revision':checksum(row)} for p in json_paths(agent.root/'users','*.json') if (row:=read_json(p))]
 return {'users':rows,'permissions':PERMISSIONS,'roles':ROLES,'worlds':[{'id':w['id'],'name':w['name']} for p in json_paths(agent.root/'worlds','*.json') if (w:=read_json(p))], 'note':'Local accounts and password hashes are stored in this installation’s MariaDB. Create accounts and assign server access here. Older identities need a local username and password before they can sign in.'}
def save(agent,actor,data):
 require(data.get('confirm') is True,'Confirm the access changes.');subject=data.get('subject') or 'local-'+secrets.token_hex(16);path=user_path(agent,subject);previous=read_json(path);require(data.get('revision')==(checksum(previous) if previous else None),'This user changed. Refresh and review again.',409)
 role=data.get('role');require(role in (*ROLES,'custom'),'Choose a supported role.')
 permissions=data.get('permissions',[]) if role=='custom' else ROLES[role];require(isinstance(permissions,list) and len(permissions)<=len(PERMISSIONS) and all(p in PERMISSIONS for p in permissions),'Unknown permission.')
 permissions=sorted(set(permissions));worlds=data.get('worlds',[])
 if role=='administrator':worlds='*'
 require(worlds=='*' or isinstance(worlds,list) and len(worlds)<=2000 and all(isinstance(k,str) and re.fullmatch('[a-z][a-z0-9-]{1,45}',k) for k in worlds),'Choose valid world assignments.')
 enabled=data.get('enabled',True);require(type(enabled) is bool,'Invalid account state.')
 if actor['subject']==subject:require(enabled and 'host.users' in permissions,'Keep your own account enabled with user-management rights. Use another administrator for this change.',409)
 login=username(data.get('username'));require(not any(r.get('username')==login and r['subject']!=subject for r in users(agent)),'That username is already in use.',409)
 require(previous or len(users(agent))<2000,'User directory is full.',409)
 label=data.get('label') or (previous or {}).get('label') or login;require(isinstance(label,str) and 1<=len(label)<=80,'Use a short display label.')
 hashed=(previous or {}).get('password_hash');credential_revision=(previous or {}).get('credential_revision',1);changed=bool(data.get('password'))
 if changed or not hashed:
  require(actor['subject']!=subject,'Use My account to change your own password.')
  hashed=passwords.create(data.get('password'),data.get('password_confirm'));credential_revision+=1
 if previous and previous.get('password_hash') and previous['enabled'] and previous['role']=='administrator' and (not enabled or role!='administrator'):
  require(any(r['subject']!=subject and r['enabled'] and r['role']=='administrator' and r.get('password_hash') for r in users(agent)),'Keep at least one enabled local administrator.',409)
 row={'subject':subject,'username':login,'password_hash':hashed,'credential_revision':credential_revision,'label':label,'role':role,'permissions':permissions,'worlds':worlds,'enabled':enabled,'created_at':(previous or {}).get('created_at',time.time()),'last_seen':(previous or {}).get('last_seen',0),'revision':(previous or {}).get('revision',0)+1};atomic_json(path,row)
 if changed or not enabled:revoke(agent,{'subject':subject,'confirm':True})
 agent.audit(None,'Access rights updated',label+' · '+login+' · '+role+(' · disabled' if not enabled else ''));return {'ok':True}

def revoke(agent,data):
 require(data.get('confirm') is True,'Confirm signing this user out.');subject=data.get('subject');user_path(agent,subject);count=0
 for path in json_paths(agent.root/'sessions','*.json'):
  if read_json(path)['subject']==subject:remove_json(path);count+=1
 agent.audit(None,'User sessions revoked',subject);return {'ok':True,'sessions':count}
def filter_result(agent,actor,action,result):
 if action=='overview':
  result['worlds']=[w for w in result['worlds'] if has(actor,'world.read') and can_world(actor,w['id'])];result['jobs']=[j for j in result['jobs'] if can_world(actor,j['world']) and has(actor,'world.read')];result['actor']=actor
  if not has(actor,'host.provision') and not has(actor,'host.users'):result['capacity']={'core_slots':[],'memory_available_gib':0,'next_port':None,'used_ports':[]}
  if not has(actor,'host.downloads') and not has(actor,'host.provision'):result['repository']={'connected':False}
 if action=='history' and actor['role'] not in ('owner','administrator'):result['entries']=[r for r in result['entries'] if r.get('world') and can_world(actor,r['world']) or r.get('actor')==actor['subject']]
 if action=='plan':
  path=agent.root/'plans'/(result['proof']+'.json');plan=read_json(path);plan['actor']=actor['subject'];atomic_json(path,plan)
  if not all_worlds(actor):
   path=user_path(agent,actor['subject']);row=read_json(path);row['worlds']=list(dict.fromkeys(row['worlds']+[result['id']]));atomic_json(path,row)
 return result
