"""Independent HTTPS policy on one HTTP/TLS multiplexed administration port."""
import hashlib,os,re,ssl,time
from pathlib import Path
from .common import Fault,require,read_json,atomic_json,checksum,safe,json_paths,remove_json

DEFAULT={'admin_https':True,'nwsync_https':False}
def policy(agent):return read_json(agent.root/'encryption.json',DEFAULT.copy())
def root(agent):return safe(agent.root,'web-edge')
def certificate(agent):
 p=root(agent)/'certificate.pem'
 if not p.exists():return {'available':False,'kind':'missing'}
 try:
  value=ssl._ssl._test_decode_cert(str(p));first=re.search(r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----',p.read_text(),re.S);der=ssl.PEM_cert_to_DER_cert(first[0] if first else '');expires=ssl.cert_time_to_seconds(value['notAfter'])
  return {'available':True,'kind':'locally generated' if value['issuer']==value['subject'] else 'custom certificate','subject':dict(x for row in value['subject'] for x in row).get('commonName',''),'names':[v for k,v in value.get('subjectAltName',())],'expires_at':expires,'expired':expires<time.time(),'sha256':hashlib.sha256(der).hexdigest()}
 except (OSError,ValueError,ssl.SSLError):return {'available':False,'kind':'invalid'}
def status(agent):
 value=policy(agent);return value|{'revision':checksum(value),'certificate':certificate(agent),'port':agent.config.get('console_port',5121),'listen':agent.config.get('console_listen','127.0.0.1'),'note':'Each switch requires HTTPS for that service. When off, HTTP and HTTPS are both accepted. Both protocols use the same TCP port. NWSync HTTPS requires a certificate trusted by players’ game clients.'}

def configuration(value):
 admin='return 308 https://$http_host$request_uri;' if value['admin_https'] else ''
 sync='return 308 https://$http_host$request_uri;' if value['nwsync_https'] else ''
 def server(tls):
  return '''server {
 listen 127.0.0.1:'''+('8443 ssl' if tls else '8081')+''' proxy_protocol;
 set_real_ip_from 127.0.0.1; real_ip_header proxy_protocol;
 ssl_certificate /edge/certificate.pem;
 ssl_certificate_key /edge/private-key.pem;
 ssl_protocols TLSv1.2 TLSv1.3;
 ssl_session_cache shared:TLS:2m;
 ssl_session_tickets off;
 client_max_body_size 4m;
 add_header Content-Security-Policy $response_csp always;
 add_header X-Content-Type-Options nosniff always;
 add_header X-Frame-Options DENY always;
 location ~ "^/nwsync/([a-z][a-z0-9-]{1,45})/(manifests/[a-f0-9]{40}|data/sha1/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{40})$" {
  '''+('' if tls else sync)+'''
  limit_except GET { deny all; }
  if (!-f /public/$1/enabled.json) { return 404; }
  alias /public/$1/$2;
  disable_symlinks on;
  default_type application/octet-stream;
  add_header X-Content-Type-Options nosniff always;
  add_header Content-Security-Policy $response_csp always;
  add_header X-Frame-Options DENY always;
  add_header Cache-Control "public, max-age=3600";
  max_ranges 1;
 }
 location /nwsync/ { return 404; }
 location / {
  '''+('' if tls else admin)+'''
  proxy_pass http://console:8080;
  proxy_hide_header Content-Security-Policy;
  proxy_hide_header X-Content-Type-Options;
  proxy_hide_header X-Frame-Options;
  proxy_set_header Host $http_host;
  proxy_set_header X-Forwarded-Proto $scheme;
  proxy_set_header X-Forwarded-For $remote_addr;
  proxy_set_header X-Forwarded-Host "";
  proxy_set_header X-Forwarded-Port "";
  proxy_read_timeout 90s;
  proxy_buffering off;
 }
}'''
 return '''load_module /usr/lib/nginx/modules/ngx_stream_module.so;
pid /tmp/nginx.pid;
error_log /dev/stderr warn;
worker_processes 2;
events { worker_connections 512; }
stream {
 map $ssl_preread_protocol $destination { "" 127.0.0.1:8081; default 127.0.0.1:8443; }
 server { listen 8080; ssl_preread on; proxy_protocol on; proxy_pass $destination; proxy_connect_timeout 5s; proxy_timeout 60s; }
}
http {
 map $upstream_http_content_security_policy $response_csp {
  "" "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";
  default $upstream_http_content_security_policy;
 }
 access_log off;
 server_tokens off;
 sendfile on;
 client_body_temp_path /tmp/client;
 proxy_temp_path /tmp/proxy;
 fastcgi_temp_path /tmp/fastcgi;
 uwsgi_temp_path /tmp/uwsgi;
 scgi_temp_path /tmp/scgi;
 client_header_timeout 15s;
 client_body_timeout 30s;
 keepalive_timeout 30s;
 '''+server(False)+'\n'+server(True)+'\n}\n'

def write(path,raw):
 tmp=path.with_name('.'+path.name+'.new');require(not tmp.is_symlink(),'Unsafe certificate path.',409)
 with tmp.open('w') as f:os.chmod(tmp,0o600);f.write(raw);f.flush();os.fsync(f.fileno())
 os.replace(tmp,path)
def edge_command(agent,cmd):
 name='wkc-'+agent.config['id']+'-edge';info=agent.docker.inspect(name)
 require(info and info.get('Config',{}).get('Labels',{}).get('worldkeeper.installation')==agent.config['id'],'The HTTPS gateway is unavailable. Run the latest installer.',409)
 result=agent.docker.call('POST','/containers/'+name+'/exec',{'Cmd':cmd,'AttachStdout':True,'AttachStderr':True,'User':'1000:1000'})
 agent.docker.call('POST','/exec/'+result['Id']+'/start',{'Detach':False,'Tty':False},raw=True)
 info=agent.docker.call('GET','/exec/'+result['Id']+'/json');require(info.get('ExitCode')==0,'The HTTPS configuration was rejected; previous settings are retained.',409)

def change(agent,data):
 require(data.get('confirm') is True,'Confirm the encryption change.');old=policy(agent);require(data.get('revision')==checksum(old),'Encryption settings changed. Refresh first.',409)
 require(not agent.busy,'Wait for the current provisioning job to finish.',409)
 new={k:data.get(k) for k in DEFAULT};require(all(type(v) is bool for v in new.values()),'Choose both encryption settings.')
 pem=data.get('certificate','');key=data.get('private_key','');require(isinstance(pem,str) and isinstance(key,str) and len(pem)<=32768 and len(key)<=16384 and bool(pem)==bool(key),'Provide both the certificate chain and its unencrypted private key.')
 require(set(data)<={'revision','confirm','admin_https','nwsync_https','certificate','private_key'},'Unknown encryption option.')
 if new['nwsync_https']!=old['nwsync_https'] or pem:
  for p in json_paths(agent.root/'worlds','*.json'):
   w=read_json(p);engine=agent.engine(w) if w.get('nwsync',{}).get('enabled') else None
   require(not engine or not engine['State']['Running'],'Stop NWSync-enabled servers before changing their encryption or certificate.',409)
 directory=root(agent);directory.mkdir(parents=True,exist_ok=True);paths=[directory/n for n in ('certificate.pem','private-key.pem','nginx.conf')];before={p:p.read_text() if p.exists() else None for p in paths}
 try:
  if pem:
   require('-----BEGIN CERTIFICATE-----' in pem and 'PRIVATE KEY-----' in key and 'ENCRYPTED' not in key,'Use a PEM certificate chain and unencrypted PEM private key.')
   write(paths[0],pem);write(paths[1],key)
  context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
  try:context.load_cert_chain(str(paths[0]),str(paths[1]))
  except (ssl.SSLError,OSError):raise Fault('Certificate and key could not be loaded or do not match.') from None
  cert=certificate(agent);require(cert.get('available') and not cert.get('expired'),'The certificate is invalid or expired.')
  if new['nwsync_https']:require(cert['kind']!='locally generated','NWN clients do not automatically trust the locally generated certificate. Install a trusted certificate chain before requiring NWSync HTTPS.')
  write(paths[2],configuration(new));edge_command(agent,['nginx','-t','-c','/edge/nginx.conf']);edge_command(agent,['nginx','-s','reload','-c','/edge/nginx.conf']);atomic_json(agent.root/'encryption.json',new)
 except Exception:
  for p,raw in before.items():
   if raw is None:p.unlink(missing_ok=True)
   else:write(p,raw)
  try:edge_command(agent,['nginx','-s','reload','-c','/edge/nginx.conf'])
  except Fault:pass
  raise
 agent.audit(None,'Encryption updated','Administration HTTPS '+str(new['admin_https'])+'; NWSync HTTPS '+str(new['nwsync_https'])+('; certificate replaced' if pem else ''))
 if new['admin_https']!=old['admin_https']:
  for p in json_paths(agent.root/'sessions','*.json'):remove_json(p)
 return {'ok':True,'message':'Encryption settings saved. Start stopped servers to advertise the selected NWSync protocol.','admin_https':new['admin_https'],'reauthenticate':new['admin_https']!=old['admin_https']}
