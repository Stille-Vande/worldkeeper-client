"""Local appearance and account controls; synthetic data and no network services."""
import json,mimetypes,os,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True)
CSP=re.search(r"'Content-Security-Policy':\"([^\"]+)\"",(ROOT/'client/worldkeeper/web.py').read_text())[1]
results=[]
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  browser=getattr(p,engine).launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];state={'signed_in':False};requests=[]
  actor={'role':'owner','username':'admin','label':'Local administrator with a long display name','permissions':[],'worlds':'*'}
  page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   u=urlsplit(r.request.url);path=u.path;requests.append((u.hostname,path));status=200
   if u.hostname in ('worlds.dungeon-master.ai','adventures.dungeon-master.ai'):
    assert parse_qs(u.query)['theme']==['underdark'];r.fulfill(body='<html><body>Owned catalog fixture</body></html>',content_type='text/html');return
   assert u.hostname=='127.0.0.1',u.hostname
   if not path.startswith('/api/'):
    f=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain',headers={'Content-Security-Policy':CSP});return
   action=path[5:]
   if action=='auth_status':value={'setup_required':False}
   elif action=='session':value={'csrf':'fixture','actor':actor} if state['signed_in'] else {'error':'Sign in'};status=200 if state['signed_in'] else 401
   elif action=='login':state['signed_in']=True;value={'csrf':'fixture','actor':actor}
   elif action=='lock':state['signed_in']=False;value={'ok':True}
   elif action=='overview':value={'actor':actor,'worlds':[{'id':'owned','name':'Owned module','state':'stopped','phase':'ready','port':5121,'memory_gib':2,'cpus':[0],'config':{'module':'Owned.mod'}}],'jobs':[],'capacity':{'core_slots':[[0]],'memory_available_gib':8},'busy':False}
   elif action=='favorites':value={'entries':[]}
   else:raise AssertionError(action)
   r.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('http://127.0.0.1:5121/');picker=page.locator('#theme')
  expect(picker).to_have_value('verdant');assert picker.locator('option').all_text_contents()==['Dungeon crawl','Ember','Forest','Moonlit','Parchment','Underdark']
  assert all(host=='127.0.0.1' for host,_ in requests)
  for value in ('dungeon','ember','verdant','moonlit','parchment','underdark'):
   picker.select_option(value);expect(page.locator('html')).to_have_attribute('data-theme',value)
  page.reload();expect(picker).to_have_value('underdark')
  page.fill('#login-username','admin');page.fill('#login-password','owned fixture passphrase');page.locator('#login-form button').click();expect(page.locator('#identity')).to_have_text(actor['label']);expect(page.locator('#signin')).to_be_hidden()
  page.locator('#account').click();expect(page.locator('#dialog-title')).to_have_text('My account');page.locator('#close').click()
  for width in (1440,1024,760,640,390,320):
   page.set_viewport_size({'width':width,'height':900})
   boxes={name:page.locator('#'+name).bounding_box() for name in ('theme','account','lock')}
   assert boxes['theme']['x']+boxes['theme']['width']<=boxes['account']['x']+1,boxes
   assert boxes['account']['x']+boxes['account']['width']<=boxes['lock']['x']+1,boxes
   assert page.evaluate('document.documentElement.scrollWidth')<=width, (width,boxes)
   assert page.locator('main').bounding_box()['y']>=page.locator('header').bounding_box()['height']
   if width in (1440,320):page.screenshot(path=str(OUT/(engine+'-theme-'+str(width)+'.png')))
  page.set_viewport_size({'width':1440,'height':1000});picker.select_option('parchment');cell=page.locator('tbody td').first;cell.hover()
  colors=cell.evaluate("e=>({bg:getComputedStyle(e).backgroundColor,text:getComputedStyle(e).color})");assert colors=={'bg':'rgb(232, 215, 184)','text':'rgb(48, 40, 31)'},colors
  picker.select_option('underdark');page.evaluate("Worldkeeper.selectView('adventures')");expect(page.locator('#catalog')).to_have_attribute('src',re.compile(r'theme=underdark'))
  page.locator('#lock').click();expect(page.locator('#login-form')).to_be_visible();expect(picker).to_have_value('underdark');expect(page.locator('#account')).to_be_hidden()
  page.evaluate("localStorage.setItem('worldkeeper.appearance','untrusted')");page.reload();expect(picker).to_have_value('verdant')
  page.add_init_script("Storage.prototype.getItem=()=>{throw Error('disabled')};Storage.prototype.setItem=()=>{throw Error('disabled')}");page.reload();picker.select_option('parchment');expect(page.locator('html')).to_have_attribute('data-theme','parchment')
  assert not errors,errors
  results.append({'browser':engine,'six_themes':True,'local_persistence':True,'header_order':True,'widths':[1440,1024,760,640,390,320],'account_and_logout':True,'no_theme_network':True,'parchment_hover':colors,'disabled_storage':True});browser.close()
(OUT/'client-themes-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
