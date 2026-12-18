"""Host-root maintenance adapter; uses the same exporter as the local console."""
import json,os,secrets,sys,time
from .docker_api import UnixHTTP

def call(data):
 c=UnixHTTP(os.environ.get('WORLDKEEPER_SOCKET','/run/worldkeeper/agent.sock'),timeout=60)
 try:
  c.request('POST','/maintenance',json.dumps(data),{'Content-Type':'application/json'});r=c.getresponse();v=json.loads(r.read())
  if r.status!=200:raise RuntimeError(v.get('error','Export failed.'))
  return v
 finally:c.close()

def main():
 if os.geteuid()!=0 or sys.argv[1:]!=['export-all']:raise SystemExit('Run as host root: python -m worldkeeper.transfer_cli export-all')
 lease=secrets.token_hex(16)
 try:
  job=call({'action':'export_all','lease':lease});last=None
  while True:
   row=call({'action':'status','id':job['id']})
   if row['message']!=last:print(row['message'],file=sys.stderr,flush=True);last=row['message']
   if row['state']=='complete':print(json.dumps(row));return
   if row['state']=='failed':raise RuntimeError(row['message'])
   time.sleep(2)
 except Exception as e:raise SystemExit(str(e)) from None
 finally:
  try:call({'action':'cancel','lease':lease})
  except Exception:pass

if __name__=='__main__':main()
