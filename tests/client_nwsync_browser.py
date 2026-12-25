from browser_navigation import navigate
import os,json,mimetypes,re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);results=[]
CSP=re.search(r"'Content-Security-Policy':\"([^\"]+)\"",(ROOT/'client/worldkeeper/web.py').read_text())[1]
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  browser=getattr(p,engine).launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  actor={'subject':'local-owner','role':'owner','label':'Administrator','permissions':[],'worlds':'*'};config={'module':'Owned.mod','max_players':8,'pvp':1,'difficulty':3,'min_level':1,'max_level':40,'public_server':False,'enforce_legal':False,'item_level':False};w={'id':'owned-world','name':'Owned world','edition':'edition:owned','phase':'ready','state':'stopped','cpus':[1,2],'port':5121,'memory_gib':2,'config':config};cap={'core_slots':[[1,2]],'memory_available_gib':8,'next_port':5121,'used_ports':[]};state={'unlocked':False,'enabled':False,'admin_https':False,'nwsync_https':False,'built':False}
  def route(r):
   path=urlsplit(r.request.url).path;action=path.removeprefix('/api/');data=r.request.post_data_json if r.request.method=='POST' else {};status=200
   if not path.startswith('/api/'):
    f=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain',headers={'Content-Security-Policy':CSP});return
   if r.request.method=='POST':writes.append((action,data))
   if action=='session':value={'csrf':'fixture','actor':actor} if state['unlocked'] else {'error':'Sign in'};status=200 if state['unlocked'] else 401
   elif action=='auth_status':value={'setup_required':False}
   elif action=='login':state['unlocked']=True;value={'csrf':'fixture','actor':actor}
   elif action=='overview':value={'actor':actor,'worlds':[w],'jobs':[],'capacity':cap,'repository':{'connected':True},'busy':False}
   elif action=='favorites':value={'entries':[]}
   elif action=='details':value={'world':w,'revision':'rev','modules':['Owned.mod'],'players':0,'player_files':'/api/local-player-files/owned-world','database':'sqlite','database_configured':False,'player_password_set':False,'plugins':[],'capacity':cap,'minimum_memory_gib':1,'restart_policy':'unless-stopped'}
   elif action=='nwsync_status':value={'state':'ready' if state['built'] else 'not-built','enabled':state['enabled'],'needed':True,'origin':'http://192.168.1.20:5121','url':'http://192.168.1.20:5121/nwsync/owned-world/','hash':'a'*40 if state['built'] else '', 'built_at':1,'bytes':1024,'changed':not state['built'],'error':'','live':{},'revision':'ns-rev','busy':False,'port':5121,'listen':'192.168.1.20','note':'Player resources use the administration port.'}
   elif action=='nwsync_settings':assert data['revision']=='ns-rev';state['enabled']=data['enabled'];state['built']=state['built'] or data['enabled'];value={'message':'Download settings saved.'}
   elif action=='nwsync_build':assert data['confirm'];state['built']=True;value={'message':'Player downloads prepared.'}
   elif action=='encryption_status':value={'admin_https':state['admin_https'],'nwsync_https':state['nwsync_https'],'revision':'enc-rev','certificate':{'available':True,'kind':'locally generated','names':['localhost','192.168.1.20'],'expires_at':1800000000,'sha256':'a'*64},'listen':'192.168.1.20','port':5121,'note':'Independent encryption controls on TCP 5121.'}
   elif action=='encryption_save':assert data['revision']=='enc-rev';state.update({k:data[k] for k in ('admin_https','nwsync_https')});value={'message':'Encryption settings saved.','admin_https':data['admin_https']}
   else:raise AssertionError(action)
   r.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('https://127.0.0.1:5121/');page.fill('#login-username','admin');page.fill('#login-password','owned fixture passphrase');page.locator('#login-form button').click();page.get_by_role('button',name='Manage',exact=True).click();page.get_by_role('button',name='NWSync',exact=True).click();page.get_by_label('Host address (same administration port)').wait_for();expect(page.get_by_role('button',name='Build player downloads',exact=True)).to_be_disabled();assert not any(a=='nwsync_build' for a,d in writes);page.get_by_label('Enable NWSync',exact=True).check();page.get_by_role('button',name='Save NWSync settings',exact=True).click();page.get_by_text('Manifest: '+'a'*40,exact=True).wait_for();page.get_by_role('button',name='Build player downloads',exact=True).click();page.get_by_label('Enable NWSync',exact=True).uncheck();page.get_by_role('button',name='Save NWSync settings',exact=True).click();page.get_by_text('ready · Disabled · HAK/TLK content',exact=True).wait_for();expect(page.get_by_role('button',name='Build player downloads',exact=True)).to_be_disabled()
  navigate(page, 'security');page.get_by_label('Require HTTPS for administration',exact=True).check();page.get_by_role('button',name='Save encryption settings',exact=True).click();page.get_by_text('Encryption settings saved.',exact=True).wait_for();assert state['admin_https'] and not state['nwsync_https'];page.get_by_label('Require HTTPS for NWSync',exact=True).check();page.get_by_role('button',name='Save encryption settings',exact=True).click();expect(page.get_by_role('button',name='Save encryption settings',exact=True)).to_be_enabled();assert state['admin_https'] and state['nwsync_https'];page.get_by_text('Certificate · locally generated',exact=True).click();page.get_by_text('NWSync clients need a trusted certificate chain instead.',exact=False).wait_for()
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width);page.screenshot(path=str(OUT/(engine+'-encryption-'+str(width)+'.png')))
  assert not errors,errors;results.append({'browser':engine,'nwsync_build_and_disable':True,'independent_encryption_settings':True,'certificate_information':True,'widths':[1440,390,320]});browser.close()
(OUT/'client-nwsync-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
