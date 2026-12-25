"""Local console with host/origin checks; the Docker socket is never mounted here."""
import hmac,http.client,json,os,time
from pathlib import Path
from flask import Flask,request,jsonify,send_from_directory,Response,stream_with_context
from waitress import serve
from werkzeug.middleware.proxy_fix import ProxyFix
from .common import Fault,require,read_json
from .docker_api import UnixHTTP

app=Flask(__name__,static_folder=None);app.config['MAX_CONTENT_LENGTH']=65536
if os.environ.get('WORLDKEEPER_TRUST_EDGE')=='1':app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1,x_host=0,x_port=0,x_prefix=0)
ROOT=Path(__file__).parent/'static';AUTH=Path(os.environ.get('WORLDKEEPER_AUTH','/auth'));attempts={}
READS={'plugins','edition_defaults','nwsync_status','encryption_status','overview','logs','details','native_settings','settings_history','players','backups','downloads','favorites','history','updates','local_list','local_detail','database_status','users','management_status'}
WRITES={'plugins_save','nwsync_settings','nwsync_build','encryption_save','password_change','plan','provision','retry','start','stop','restart','settings','reset_settings','dm_password','database','settings_preview','settings_apply','credentials','allocation','archive','restore_preview','restore','delete_instance','favorite','cache_prune','chapter','broadcast','save_players','kick','backup_create','backup_restore','backup_delete','local_create','local_upload_begin','local_upload_check','local_draft','local_preview','local_scan','local_finalize','local_remove','local_favorite','local_drop_upload','database_initialize','database_connection','user_save','user_revoke_sessions'}
READS.update(('transfer_list','transfer_status','update_status'))
WRITES.add('update_install')
WRITES.add('catalogs_save')
WRITES.update(('transfer_export','transfer_begin','transfer_review','transfer_import','transfer_remove'))

def config():return read_json(AUTH/'web.json',{'hosts':['localhost','127.0.0.1'],'port':5121})
def session():return call('auth_session',{})

def call(action,data):
 c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('POST','/',json.dumps({'action':action,'data':data,'session':request.cookies.get('worldkeeper','')}),{'Content-Type':'application/json'});r=c.getresponse();v=json.loads(r.read());require(r.status<300,v.get('error','Local operation failed.'),r.status);return v
 except (OSError,http.client.HTTPException,ValueError):raise Fault('Local worker is unavailable. Check docker compose logs agent.',503) from None
 finally:c.close()

@app.before_request
def boundary():
 c=config();allowed={h+':'+str(c['port']) for h in c['hosts']}
 require(request.host in allowed,'Unrecognized local console address.',400)
 require(request.method in ('GET','POST','HEAD'),'Method not allowed.',405)
 if request.path.startswith(('/api/local-upload/','/api/transfer-upload/')):request.max_content_length=4*1024**2
 elif request.path in ('/api/local_finalize','/api/local_draft','/api/local_preview'):request.max_content_length=1024**2
 if request.method=='POST':require(request.headers.get('Origin')==request.scheme+'://'+request.host and request.headers.get('Sec-Fetch-Site') in (None,'same-origin'),'Origin is not allowed.',403)

@app.after_request
def headers(r):
 r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-src https://worlds.dungeon-master.ai https://adventures.dungeon-master.ai; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"});return r
@app.errorhandler(Fault)
def error(e):return jsonify(error=str(e)),e.status
@app.get('/')
def index():return send_from_directory(ROOT,'index.html')
@app.get('/assets/<name>')
def assets(name):
 require(name in ('client.js','updates.js','admin.js','local.js','users.js','security.js','transfers.js','client.css','theme.css','theme.js','mark.svg'),'Not found.',404);return send_from_directory(ROOT,name)
@app.get('/api/session')
def current():return jsonify(session())
@app.get('/api/auth_status')
def auth_status():return jsonify(call('auth_status',{}))
def auth_body():
 require(request.mimetype=='application/json','Send JSON.',415);data=request.get_json(silent=True);require(isinstance(data,dict),'Invalid sign-in request.');return data
def limited(prefix,limit=20):
 now=time.time();key=prefix+str(request.remote_addr)
 for old in list(attempts):
  attempts[old]=[t for t in attempts[old] if t>now-600]
  if not attempts[old]:del attempts[old]
 require(len(attempts)<2000,'Too many sign-in attempts. Wait ten minutes.',429)
 recent=attempts.setdefault(key,[]);require(len(recent)<limit,'Too many sign-in attempts. Wait ten minutes.',429);recent.append(now)
@app.post('/api/unlock')
def unlock():
 limited('setup:',10);data=auth_body();require(set(data)=={'key'} and isinstance(data.get('key'),str) and len(data['key'])<=256,'Enter the local access key.')
 require(call('auth_status',{})['setup_required'],'Initial setup is complete. Sign in with your local account.',409)
 expected=(AUTH/'admin.key').read_text().strip();require(hmac.compare_digest(data['key'].encode(),expected.encode()),'Incorrect local access key.',401)
 value=call('auth_setup_start',{});flow=value.pop('flow');response=jsonify(value);response.set_cookie('worldkeeper_setup',flow,httponly=True,secure=request.is_secure,samesite='Strict',path='/',max_age=600);return response

def signed_in(value):
 response=jsonify(csrf=value['csrf'],actor=value['actor'],authenticated=True);response.set_cookie('worldkeeper',value['token'],httponly=True,secure=request.is_secure,samesite='Strict',path='/',max_age=12*3600);response.delete_cookie('worldkeeper_setup',path='/');response.delete_cookie('worldkeeper_flow',path='/');return response
@app.post('/api/setup')
def setup():
 limited('create:',10);data=auth_body();require(set(data)=={'username','password','password_confirm'},'Enter the administrator username and password.')
 return signed_in(call('auth_setup',data|{'flow':request.cookies.get('worldkeeper_setup',''),'csrf':request.headers.get('X-CSRF-Token','')}))
@app.post('/api/login')
def login():
 limited('login:');data=auth_body();require(set(data)=={'username','password'},'Enter your local username and password.')
 return signed_in(call('auth_login',data|{'ip':request.remote_addr}))
@app.post('/api/lock')
def lock():
 s=session();require(hmac.compare_digest(request.headers.get('X-CSRF-Token',''),s['csrf']),'Session check failed.',403);call('auth_logout',{});r=jsonify(ok=True);r.delete_cookie('worldkeeper',path='/');return r
@app.post('/api/local-upload/<key>/<upload>')
def local_upload(key,upload):
 s=session();require(hmac.compare_digest(request.headers.get('X-CSRF-Token',''),s['csrf']),'Session check failed.',403)
 from .local_modules import ident,CHUNK
 ident(key);ident(upload);length=request.content_length;require(length and 0<length<=CHUNK and request.mimetype=='application/octet-stream','Send a bounded binary upload chunk.',415)
 offset=request.headers.get('X-Upload-Offset','');require(offset.isdigit() and len(offset)<=12,'Invalid upload offset.')
 c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('POST','/upload/'+key+'/'+upload,request.get_data(),{'Content-Type':'application/octet-stream','X-Upload-Offset':offset,'X-Local-Session':request.cookies.get('worldkeeper','')});r=c.getresponse();value=json.loads(r.read(65536));require(r.status<300,value.get('error','Upload failed.'),r.status);return jsonify(value)
 except (OSError,http.client.HTTPException,ValueError):raise Fault('Upload connection failed. Retry the import.',503) from None
 finally:c.close()
@app.get('/api/local-player-files/<key>')
def local_player_files(key):
 session();from .common import ident
 ident(key);c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('GET','/player-files/'+key,headers={'X-Local-Session':request.cookies.get('worldkeeper','')});r=c.getresponse()
  if r.status!=200:
   v=json.loads(r.read(65536));raise Fault(v.get('error','Player files are unavailable.'),r.status)
 except Exception:c.close();raise
 def chunks():
  try:
   while block:=r.read(1024**2):yield block
  finally:c.close()
 return Response(stream_with_context(chunks()),mimetype='application/zip',headers={'Content-Disposition':'attachment; filename="'+key+'-player-files.zip"'})

@app.post('/api/transfer-upload/<key>')
def transfer_upload(key):
 from .transfers import key as check_key
 check_key(key);s=session();require(hmac.compare_digest(request.headers.get('X-CSRF-Token',''),s['csrf']),'Session check failed.',403)
 length=request.content_length;require(length and 0<length<=4*1024**2 and request.mimetype=='application/octet-stream','Send a bounded binary upload chunk.',415)
 offset=request.headers.get('X-Upload-Offset','');require(offset.isdigit() and len(offset)<=12,'Invalid upload offset.')
 c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('POST','/transfer-upload/'+key,request.get_data(),{'Content-Type':'application/octet-stream','X-Upload-Offset':offset,'X-Local-Session':request.cookies.get('worldkeeper','')});r=c.getresponse();v=json.loads(r.read(65536));require(r.status<300,v.get('error','Transfer upload failed.'),r.status);return jsonify(v)
 except (OSError,http.client.HTTPException,ValueError):raise Fault('Upload interrupted. Remove the unfinished transfer and retry.',503) from None
 finally:c.close()

@app.get('/api/transfer-download/<key>/<name>')
def transfer_download(key,name):
 from .transfers import key as check_key
 from .common import ident
 check_key(key);require(name.endswith('.zip'),'Invalid archive name.');ident(name[:-4]);session()
 c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('GET','/transfer-download/'+key+'/'+name,headers={'X-Local-Session':request.cookies.get('worldkeeper','')});r=c.getresponse()
  if r.status!=200:
   v=json.loads(r.read(65536));raise Fault(v.get('error','Export is unavailable.'),r.status)
 except Exception:c.close();raise
 def chunks():
  try:
   while block:=r.read(1024**2):yield block
  finally:c.close()
 return Response(stream_with_context(chunks()),mimetype='application/zip',headers={'Content-Disposition':'attachment; filename="'+name+'"','Content-Length':r.getheader('Content-Length')})
@app.route('/api/<action>',methods=['GET','POST'])
def operation(action):
 s=session();require(action in (READS if request.method=='GET' else WRITES),'Unknown operation.',404)
 if request.method=='POST':
  require(hmac.compare_digest(request.headers.get('X-CSRF-Token',''),s['csrf']),'Session check failed.',403);require(request.mimetype=='application/json','Send JSON.',415);data=request.get_json(silent=True)
 else:data=dict(request.args)
 require(isinstance(data,dict),'Invalid request.');return jsonify(call(action,data))
if __name__=='__main__':serve(app,host='0.0.0.0',port=8080,threads=8,max_request_body_size=4*1024**2,channel_timeout=30,clear_untrusted_proxy_headers=os.environ.get('WORLDKEEPER_TRUST_EDGE')!='1')
