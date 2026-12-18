"""Setup remains pending across polling ticks until an account is created."""
import os,json,mimetypes
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);results=[]
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  browser=getattr(p,engine).launch();page=browser.new_page();page.clock.install();errors=[];requests=[];state={'setup':True,'actor':None};page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   path=urlsplit(r.request.url).path;action=path.removeprefix('/api/');data=r.request.post_data_json if r.request.method=='POST' else {};status=200;value={}
   if not path.startswith('/api/'):
    f=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain');return
   requests.append((action,bool(state['actor'])))
   if action=='auth_status':value={'setup_required':state['setup']}
   elif action=='unlock':value={'setup_required':True,'csrf':'setup-only-csrf'}
   elif action=='setup':
    assert r.request.headers.get('x-csrf-token')=='setup-only-csrf';assert data['username']=='admin' and data['password']==data['password_confirm'];state['setup']=False;state['actor']={'subject':'local-'+'a'*32,'username':'admin','label':'Administrator','role':'administrator','permissions':['host.users'],'worlds':'*'};value={'authenticated':True,'csrf':'account-csrf','actor':state['actor']}
   elif not state['actor']:status=401;value={'error':'Your local session expired. Sign in again.'}
   elif action=='session':value={'csrf':'account-csrf','actor':state['actor']}
   elif action=='overview':value={'actor':state['actor'],'worlds':[],'jobs':[],'capacity':{'core_slots':[],'memory_available_gib':4},'repository':{'connected':False},'busy':False}
   elif action=='favorites':value={'entries':[]}
   else:raise AssertionError(action)
   r.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('http://127.0.0.1:5121/');page.fill('#access-key','owned fixture key');page.locator('#unlock-form button').click();expect(page.locator('#setup-form')).to_be_visible();page.fill('#setup-password','owned fixture passphrase')
  for _ in range(3):page.clock.fast_forward(6000);page.wait_for_timeout(100)
  expect(page.locator('#setup-form')).to_be_visible();expect(page.locator('#setup-password')).to_have_value('owned fixture passphrase');expect(page.locator('#workspace')).to_be_hidden();expect(page.locator('#error')).to_be_empty();assert not any(action=='overview' and not signed_in for action,signed_in in requests),requests
  page.fill('#setup-confirm','owned fixture passphrase');page.locator('#setup-form button').click();expect(page.locator('#workspace')).to_be_visible();expect(page.locator('#identity')).to_have_text('Administrator');assert any(action=='overview' and signed_in for action,signed_in in requests);assert not errors,errors
  results.append({'browser':engine,'setup_survives_three_poll_intervals':True,'password_input_preserved':True,'no_administration_requests_during_setup':True,'setup_csrf_separate_from_session':True,'polling_resumes_after_account_creation':True});browser.close()
(OUT/'client-setup-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
