from browser_navigation import navigate
"""Owned browser flow for local uploads, offline provisioning and private DB UI."""
import os,json,mimetypes,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);CSP=re.search(r"'Content-Security-Policy':\"([^\"]+)\"",(ROOT/'client/worldkeeper/web.py').read_text())[1];results=[]
with sync_playwright() as p:
 for browser_name in ('chromium','firefox'):
  browser=getattr(p,browser_name).launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];uploads=[];session={'unlocked':False};key='a'*32;ticket='b'*32;record=None;db=False;defaults_failure=False
  page.on('pageerror',lambda error:errors.append(str(error)));page.on('dialog',lambda dialog:dialog.accept())
  overview={'worlds':[],'jobs':[],'capacity':{'core_slots':[[6,26]],'memory_available_gib':8,'next_port':5399},'repository':{'connected':False},'busy':False}
  def route(r):
   nonlocal_placeholder=None
   global record,db
   u=urlsplit(r.request.url);path=u.path;status=200
   if u.hostname!='127.0.0.1':r.abort();return
   if not path.startswith('/api/'):
    f=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain',headers={'Content-Security-Policy':CSP});return
   if path.startswith('/api/local-upload/'):
    offset=int(r.request.headers['x-upload-offset']);body=r.request.post_data_buffer;assert offset==sum(uploads);uploads.append(len(body));value={'offset':offset+len(body),'complete':offset+len(body)==80000}
   else:
    action=path[5:];data=r.request.post_data_json if r.request.method=='POST' else {}
    if r.request.method=='POST':writes.append((action,data))
    if action=='session':value={'csrf':'fixture','actor':{'subject':'local-owner','role':'owner','label':'Local administrator','permissions':[],'worlds':'*'}} if session['unlocked'] else {'error':'Unlock first'};status=200 if session['unlocked'] else 401
    elif action=='auth_status':value={'setup_required':False}
    elif action=='login':session['unlocked']=True;value={'csrf':'fixture','actor':{'subject':'local-owner','role':'owner','label':'Local administrator','permissions':[],'worlds':'*'}}
    elif action=='overview':value=overview
    elif action=='favorites':value={'entries':[]}
    elif action=='local_list':value={'entries':[record] if record else []}
    elif action=='local_create':record={'id':key,'title':data['title'],'state':'uploading','message':'Choose files.','files':[],'uploads':[],'notes':[],'revision':'1','upload_extensions':['mod','hak','tlk','zip'],'favorite':False};value=record
    elif action=='local_detail':
     if record['state']=='processing' and record.get('seen'):record['state']='review'
     elif record['state']=='processing':record['seen']=True
     value=record
    elif action=='local_upload_begin':record['uploads']=[{'id':ticket,'name':data['name'],'bytes':data['bytes'],'complete':False}];value={'upload':ticket,'offset':0,'chunk_bytes':16384}
    elif action=='local_scan':
     record['uploads'][0]['complete']=True;record.update(state='processing',message='Checking files.',file_count=1,bytes=80000,files=[{'id':'0','source':'owned.mod','destination':'modules/owned.mod','bytes':80000,'kind':'game','included':True,'audience':'server'}]);value={'ok':True}
    elif action=='local_finalize':assert data['confirm'] and data['module']=='owned.mod';record.update(state='ready',module=data['module'],database=data['database'],message='Ready to provision.');value=record
    elif action=='local_favorite':record['favorite']=data['saved'];value=record
    elif action=='edition_defaults':
     selected=parse_qs(u.query).get('edition',[''])[0]
     if r.request.method!='GET':value={'error':'Unknown operation.'};status=404
     elif selected not in ('local:'+key,'edition:owned-adventure'):value={'error':'Choose a catalog edition or reviewed local module.'};status=400
     elif defaults_failure:value={'error':'Fixture repository unavailable'};status=503
     else:
      title='Owned local PW' if selected.startswith('local:') else 'Owned catalog adventure'
      value={'edition':selected,'title':title,'name':title,'module':'owned.mod','memory_gib':4 if selected.startswith('local:') else 8}
    elif action=='plan':assert data['edition']=='local:'+key;value={'proof':'c'*32,'name':'Owned local PW','files':2,'bytes':80000,'memory_gib':4,'cpus':[6,26],'port':5399,'public_server':False,'database':'private MariaDB (shared locally)','requirements':['Owned local fixture'],'message':'Use Start separately.'}
    elif action=='provision':overview['jobs']=[{'id':'d'*32,'world':'Owned local PW','state':'complete','message':'Prepared. Use Start when ready.'}];value={'job':'d'*32}
    elif action=='local_remove':assert data['title']=='Owned local PW';record=None;value={'ok':True}
    elif action=='database_status':value={'state':'running' if db else 'not-created','message':'Private database fixture','version':'11.8.6' if db else None,'network':'Disabled · no TCP listener or published ports','memory_gib':1,'databases':[]}
    elif action=='database_initialize':assert data['confirm'];db=True;value={'ok':True}
    else:raise AssertionError(action)
   r.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('http://127.0.0.1:5121/');page.fill('#login-username','admin');page.fill('#login-password','owned fixture passphrase');page.locator('#login-form button').click();navigate(page, 'local');page.get_by_role('button',name='Add your module',exact=True).click();page.get_by_label('Module title').fill('Owned local PW');page.get_by_role('button',name='Choose files',exact=True).click()
  page.get_by_label('Module and supporting files').set_input_files({'name':'owned.mod','mimeType':'application/octet-stream','buffer':b'x'*80000});page.get_by_role('heading',name='Review file placement').wait_for();assert sum(uploads)==80000 and len(uploads)>1
  assert not errors,errors
  page.locator('select[name=database]').select_option('mariadb');page.get_by_role('searchbox',name='Filter imported files').fill('owned')
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(browser_name,width,'review');page.screenshot(path=str(OUT/(browser_name+'-local-review-'+str(width)+'.png')))
  page.set_viewport_size({'width':1440,'height':1000});page.get_by_role('button',name='Save local module',exact=True).click();page.get_by_role('button',name='Provision this module').click();expect(page.get_by_label('Name',exact=True)).to_have_value('Owned local PW');expect(page.locator('#dialog-body')).not_to_contain_text('Loading module details');page.get_by_role('button',name='Review deployment',exact=True).click();page.get_by_role('button',name='Provision this server').click();page.get_by_text('Prepared. Use Start when ready.',exact=False).wait_for();assert not any(a=='connect_start' for a,_ in writes)
  # Failed metadata loads are retryable and preserve names typed while loading.
  defaults_failure=True;page.evaluate("Worldkeeper.deployment('local:"+key+"')");page.get_by_role('button',name='Retry module details').wait_for();expect(page.get_by_role('button',name='Review deployment',exact=True)).to_be_disabled();page.get_by_label('Name',exact=True).fill('My game night');defaults_failure=False;page.get_by_role('button',name='Retry module details').click();expect(page.get_by_role('button',name='Review deployment',exact=True)).to_be_enabled();expect(page.get_by_label('Name',exact=True)).to_have_value('My game night');assert not page.locator('#dialog-body > form > p').filter(has_text='local:').count();page.keyboard.press('Escape')
  page.evaluate("Worldkeeper.deployment('edition:owned-adventure')");expect(page.get_by_label('Name',exact=True)).to_have_value('Owned catalog adventure');expect(page.get_by_label('RAM (GiB)',exact=True)).to_have_value('8');expect(page.get_by_role('button',name='Review deployment',exact=True)).to_be_enabled();assert not any(a=='edition_defaults' for a,_ in writes);page.keyboard.press('Escape')
  navigate(page, 'local');page.get_by_role('button',name='☆',exact=True).click();page.get_by_role('button',name='★',exact=True).wait_for();page.get_by_role('button',name='View',exact=True).click();page.get_by_role('button',name='Delete local import…').click();delete=page.get_by_role('button',name='Delete local import',exact=True);expect(delete).to_be_disabled();page.get_by_label('Type the exact module title').fill('Owned local PW');delete.click();page.get_by_text('No matching local modules.',exact=False).wait_for();assert overview['jobs']
  navigate(page, 'databases');page.get_by_role('button',name='Initialize private MariaDB').click();page.get_by_text('running · MariaDB 11.8.6',exact=True).wait_for();assert page.locator('[data-view=assets]').count()==0
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(browser_name,width,'databases');page.screenshot(path=str(OUT/(browser_name+'-private-db-'+str(width)+'.png')))
  assert not errors,errors;results.append({'browser':browser_name,'chunked_upload_and_review':True,'offline_local_provisioning':True,'local_favorite_and_delete':True,'private_database_ui':True,'no_public_content_packs':True,'widths':[1440,390,320],'errors':errors});browser.close()
(OUT/'client-local-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
