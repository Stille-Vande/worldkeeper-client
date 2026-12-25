from browser_navigation import navigate
"""Update approval, reconnect progress and installation permission in owned UI fixtures."""
import json,mimetypes,os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]/'client/worldkeeper/static';OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);results=[]
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  for installer in (True,False):
   browser=getattr(p,engine).launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];state={'active':False,'polls':0,'installed':'0.7.2','blockers':['Stop every running world before updating.']}
   actor={'role':'custom','permissions':['host.updates']+(['host.update_install'] if installer else []),'label':'Owned operator','worlds':'*'}
   page.on('pageerror',lambda e:errors.append(str(e)))
   def route(r):
    u=urlsplit(r.request.url)
    if u.hostname!='localhost':r.abort();return
    if not u.path.startswith('/api/'):
     file=ROOT/('index.html' if u.path=='/' else u.path.removeprefix('/assets/'));r.fulfill(body=file.read_bytes(),content_type=mimetypes.guess_type(str(file))[0] or 'text/plain');return
    action=u.path[5:];v={}
    if action=='session':v={'csrf':'fixture','actor':actor}
    elif action=='overview':v={'actor':actor,'capacity':{'core_slots':[],'memory_available_gib':4},'worlds':[],'jobs':[],'busy':False}
    elif action=='favorites':v={'entries':[]}
    elif action=='updates':
     if u.query:state['blockers']=[]
     v={'installed':state['installed'],'latest':'0.8.0','available':state['installed']!='0.8.0','artifact':{'sha256':'a'*64},'blockers':state['blockers'],'notes':['Owned published release'],'active':False,'job':None,'checked_at':1}
    elif action=='update_install':
     assert installer and r.request.headers['x-csrf-token']=='fixture';assert r.request.post_data_json=={'confirm':True,'version':'0.8.0','sha256':'a'*64};writes.append(action);state['active']=True;v={'active':True,'job':{'version':'0.8.0','state':'downloading','message':'Downloading verified release.'}}
    elif action=='update_status':
     state['polls']+=1
     if state['polls']==1:r.fulfill(status=503,json={'error':'Owned restart interval'});return
     state['installed']='0.8.0';v={'active':False,'job':{'version':'0.8.0','state':'complete','message':'Updated. Worlds remain stopped.'}}
    else:raise AssertionError(action)
    r.fulfill(json=v)
   page.route('**/*',route);page.goto('https://localhost:5121/');navigate(page, 'updates');expect(page.get_by_role('link',name='GitHub source',exact=True)).to_have_attribute('href','https://github.com/Stille-Vande/worldkeeper-client')
   if installer:
    expect(page.get_by_role('button',name='Review update',exact=True)).to_be_disabled();page.get_by_role('button',name='Check for updates',exact=True).click();page.get_by_role('button',name='Review update',exact=True).click();expect(page.get_by_text('Release SHA-256: '+'a'*64,exact=True)).to_be_visible();assert not writes
    page.get_by_role('button',name='Install update',exact=True).click();expect(page.get_by_text('Management services are restarting. Waiting to reconnect…',exact=True)).to_be_visible(timeout=10000);expect(page.get_by_text('No newer release was found at the last check.',exact=True)).to_be_visible(timeout=10000);assert writes==['update_install']
   else:expect(page.get_by_role('button',name='Review update',exact=True)).to_have_count(0)
   for width in (1440,390,320):
    page.set_viewport_size({'width':width,'height':1000});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=str(OUT/(engine+'-update-'+str(installer)+'-'+str(width)+'.png')))
   assert not errors,errors;results.append({'browser':engine,'installation_permission':installer,'passed':True});browser.close()
(OUT/'updates-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
