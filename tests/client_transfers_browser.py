from browser_navigation import navigate
"""Transfer UI coverage with isolated responses; never uses a live installation."""
import os,json,mimetypes
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]/'client/worldkeeper/static';OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);out=[]
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  browser=getattr(p,engine).launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];rows=[]
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
  actor={'role':'administrator','permissions':['host.transfers','world.read'],'label':'Fixture admin','username':'fixture','worlds':'*'}
  def route(r):
   path=urlsplit(r.request.url).path
   if not path.startswith('/api/'):
    f=ROOT/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain');return
   action=path[5:];v={}
   if action=='session':v={'csrf':'fixture','actor':actor}
   elif action=='overview':v={'actor':actor,'capacity':{'core_slots':[[1]],'memory_available_gib':4},'worlds':[],'jobs':[],'busy':False}
   elif action=='favorites':v={'entries':[]}
   elif action=='transfer_list':v={'entries':rows,'busy':False}
   elif action=='transfer_export':
    writes.append(action);rows.append({'id':'a'*32,'kind':'export','state':'complete','created_at':1,'message':'Export verified.','exports':[{'filename':'owned-world.zip','name':'Fixture world','files':9,'bytes':4096,'sha256':'a'*64}]});v={'id':'a'*32}
   elif action=='transfer_begin':writes.append(action);v={'id':'b'*32}
   elif action.startswith('transfer-upload/'):
    assert r.request.headers['x-csrf-token']=='fixture';assert r.request.headers['x-upload-offset']=='0';assert r.request.post_data_buffer==b'fixture ZIP';writes.append('upload');v={'uploaded':11}
   elif action=='transfer_review':
    writes.append(action);rows.append({'id':'b'*32,'kind':'import','state':'review','created_at':2,'message':'Checksums verified.','name':'Fixture world','database':'sqlite','files':9});v={'id':'b'*32}
   elif action=='transfer_import':
    writes.append(action);assert r.request.post_data_json['confirm'] is True;rows[-1].update(state='complete',world='imported-fixture',message='World imported and archived.');v={'id':'b'*32}
   elif action=='transfer_remove':writes.append(action);rows[:]=[x for x in rows if x['id']!=r.request.post_data_json['id']];v={'ok':True}
   else:raise AssertionError(path)
   r.fulfill(json=v)
  page.route('**/*',route);page.goto('https://localhost:5121/',wait_until='networkidle');navigate(page, 'transfers');expect(page.get_by_role('heading',name='Export & import',exact=True)).to_be_visible()
  page.get_by_role('button',name='Export all worlds',exact=True).click();expect(page.get_by_role('link',name='Download ZIP',exact=True)).to_have_attribute('href','/api/transfer-download/'+'a'*32+'/owned-world.zip')
  page.get_by_role('button',name='Import world ZIP',exact=True).click();page.get_by_label('World export ZIP').set_input_files({'name':'world.zip','mimeType':'application/zip','buffer':b'fixture ZIP'});page.get_by_role('button',name='Upload and review',exact=True).click();page.get_by_role('button',name='Review import',exact=True).click();page.get_by_label('New server name').fill('Restored world');page.get_by_role('button',name='Import as archived server',exact=True).click();expect(page.get_by_role('button',name='Open imported world',exact=True)).to_be_visible()
  for width in (1440,390):
   page.set_viewport_size({'width':width,'height':1000});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width);page.screenshot(path=str(OUT/('transfers-'+engine+'-'+str(width)+'.png')),full_page=True)
  page.get_by_role('button',name='Remove transfer files',exact=True).last.click();assert not errors,errors
  assert {'transfer_export','transfer_begin','upload','transfer_review','transfer_import','transfer_remove'}<=set(writes)
  out.append({'browser':engine,'passed':True,'private_export_download':True,'chunked_import_review_confirm':True,'responsive':True});browser.close()
(OUT/'transfer-browser.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
