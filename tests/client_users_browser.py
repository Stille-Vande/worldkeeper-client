from browser_navigation import navigate
import os,json,mimetypes,re
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);results=[]
CSP=re.search(r"'Content-Security-Policy':\"([^\"]+)\"",(ROOT/'client/worldkeeper/web.py').read_text())[1]
PERMS={'world.read':'View assigned servers, settings and logs','world.control':'Start, stop and restart assigned servers','host.users':'Manage users and access rights','host.provision':'Provision new servers'}
roles={'viewer':['world.read'],'operator':['world.read','world.control'],'administrator':list(PERMS)}
with sync_playwright() as p:
 for engine in ('chromium','firefox'):
  browser=getattr(p,engine).launch();page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept());state={'actor':None,'setup':True};user={'subject':'200000000000000009','username':'player','has_password':True,'label':'Owned local user','role':'viewer','permissions':['world.read'],'worlds':[],'enabled':True,'created_at':1,'last_seen':1,'revision':1,'edit_revision':'owned-revision'}
  def route(r):
   u=urlsplit(r.request.url);path=u.path;action=path.removeprefix('/api/');data=r.request.post_data_json if r.request.method=='POST' else {};status=200;value={}
   if not path.startswith('/api/'):
    f=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));r.fulfill(body=f.read_bytes(),content_type=mimetypes.guess_type(str(f))[0] or 'text/plain',headers={'Content-Security-Policy':CSP});return
   if r.request.method=='POST':writes.append((action,data))
   if action=='session':value={'csrf':'fixture','actor':state['actor']} if state['actor'] else {'error':'Sign in'};status=200 if state['actor'] else 401
   elif action=='auth_status':value={'setup_required':state['setup']}
   elif action=='unlock':value={'csrf':'setup-csrf','setup_required':True}
   elif action=='setup':state['setup']=False;assert data['username']=='admin' and data['password']==data['password_confirm'];state['actor']={'role':'owner','label':'Local recovery administrator','subject':'local-owner','username':'admin','permissions':list(PERMS),'worlds':'*'};value={'csrf':'fixture','actor':state['actor']}
   elif action=='overview':value={'actor':state['actor'],'worlds':[],'jobs':[],'capacity':{'core_slots':[],'memory_available_gib':4,'next_port':5121},'repository':{'connected':True},'busy':False}
   elif action=='favorites':value={'entries':[]}
   elif action=='users':value={'users':[user],'permissions':PERMS,'roles':roles,'worlds':[{'id':'owned-world','name':'Owned world'}],'note':'New users have no assigned servers.'}
   elif action=='management_status':value={'backend':'MariaDB','records':42,'bytes':1024,'note':'Payload files and game persistence stay local.'}
   elif action=='user_save':
    assert data['revision']==user['edit_revision'];user.update(role=data['role'],permissions=roles[data['role']] if data['role']!='custom' else data['permissions'],worlds=data['worlds'],enabled=data['enabled']);value={'ok':True}
   elif action=='user_revoke_sessions':value={'ok':True,'sessions':2}
   elif action=='lock':state['actor']=None;value={'ok':True}
   elif action=='login':assert data['username']=='player';state['actor']=dict(user);value={'authenticated':True,'csrf':'viewer-csrf','actor':state['actor']}
   elif action=='password_change':assert data['current_password']=='owned fixture passphrase' and data['password']==data['password_confirm'];state['actor']=None;value={'ok':True,'reauthenticate':True}
   else:raise AssertionError(action)
   r.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('http://127.0.0.1:5121/');expect(page.locator('#unlock-form')).to_be_visible();expect(page.locator('#client-nav')).to_be_hidden();expect(page.locator('#menu-toggle')).to_be_hidden();page.fill('#access-key','fixture');page.locator('#unlock-form button').click();expect(page.locator('#workspace')).to_be_hidden();page.fill('#setup-password','owned fixture passphrase');page.fill('#setup-confirm','owned fixture passphrase');page.locator('#setup-form button').click();expect(page.locator('#workspace')).to_be_visible();expect(page.locator('#client-nav > button, #client-nav > details > summary')).to_have_count(4);assert page.locator('#client-nav details[open]').count()==0;navigate(page, 'users');expect(page.locator('[data-view=users]')).to_have_attribute('aria-current','page');assert page.locator('#client-nav details[open]').count()==1;page.get_by_text('Owned local user',exact=True).wait_for();page.get_by_role('searchbox',name='Search users').fill('player');page.get_by_role('button',name='Edit access').click();page.get_by_label('Role',exact=True).select_option('operator');page.get_by_text('Owned world',exact=True).click();page.get_by_role('button',name='Save access',exact=True).click();page.get_by_text('1 assigned servers',exact=True).wait_for();assert user['worlds']==['owned-world'] and user['role']=='operator'
  page.locator('#nav-library summary').focus();page.keyboard.press('Enter');expect(page.locator('#nav-library')).to_have_attribute('open','');assert not page.locator('#nav-administration').evaluate('e=>e.open');expect(page.locator('#nav-administration')).to_have_class(re.compile('has-current'))
  page.locator('#nav-administration summary').focus();page.keyboard.press('Space');expect(page.locator('[data-view=users]')).to_be_visible();assert page.locator('#client-nav details[open]').count()==1
  for width in (390,320):
   page.set_viewport_size({'width':width,'height':700});expect(page.locator('#client-nav')).to_be_hidden();page.locator('#menu-toggle').click();expect(page.locator('#client-nav')).to_be_visible();expect(page.locator('#nav-backdrop')).to_be_visible()
   assert page.locator('#client-nav').bounding_box()['height']>500
   page.screenshot(path=str(OUT/(engine+'-navigation-'+str(width)+'.png')))
   page.keyboard.press('Escape');expect(page.locator('#client-nav')).to_be_hidden();expect(page.locator('#menu-toggle')).to_be_focused()
   page.locator('#menu-toggle').click();page.locator('#nav-backdrop').click(position={'x':width-10,'y':20});expect(page.locator('#client-nav')).to_be_hidden()
   navigate(page,'jobs');expect(page.locator('#client-nav')).to_be_hidden();expect(page.locator('#title')).to_be_focused();expect(page.locator('#title')).to_have_text('Provisioning')
   navigate(page,'users');expect(page.get_by_role('searchbox',name='Search users')).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
   page.locator('#menu-toggle').click();page.locator('#account').click();expect(page.locator('#client-nav')).to_be_hidden();expect(page.locator('#dialog')).to_be_visible();page.locator('#close').click()
  page.set_viewport_size({'width':1440,'height':1000});page.screenshot(path=str(OUT/(engine+'-navigation-desktop.png')))
  page.get_by_role('button',name='Edit access').click();page.get_by_role('button',name='Sign out all sessions').click();page.get_by_text('2 sessions signed out.',exact=True).wait_for();page.locator('#close').click();page.get_by_text('Management storage',exact=True).click();page.get_by_text('MariaDB · 42 records · 1 KiB',exact=True).wait_for()
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width);page.screenshot(path=str(OUT/(engine+'-users-'+str(width)+'.png')))
  page.set_viewport_size({'width':1440,'height':1000});page.get_by_role('button',name='Sign out',exact=True).click();expect(page.locator('#unlock-form')).to_be_hidden();page.fill('#login-username','player');page.fill('#login-password','owned fixture passphrase');page.locator('#login-form button').click();page.locator('#identity').get_by_text('Owned local user',exact=True).wait_for();expect(page.locator('#nav-administration')).to_be_hidden();expect(page.locator('[data-view=users]')).to_be_hidden();expect(page.locator('[data-view=local]')).to_be_hidden();expect(page.get_by_role('button',name='Provision by edition ID')).to_be_hidden();page.get_by_text('No servers are assigned',exact=False).wait_for();assert any(a=='login' for a,_ in writes);page.get_by_role('button',name='My account: Owned local user',exact=True).click();page.get_by_label('Current password',exact=True).fill('owned fixture passphrase');page.get_by_label('New password',exact=True).fill('new owned passphrase');page.get_by_label('Confirm new password',exact=True).fill('new owned passphrase');page.get_by_role('button',name='Change password',exact=True).click();expect(page.locator('#login-form')).to_be_visible();assert any(a=='password_change' for a,_ in writes);assert not errors,errors
  results.append({'browser':engine,'user_search_scope_role_edit':True,'session_revocation':True,'management_database_status':True,'key_then_create_admin':True,'local_password_login':True,'self_password_change':True,'local_authentication_only':True,'restricted_navigation_and_actions':True,'grouped_navigation_and_mobile_keyboard':True,'widths':[1440,390,320],'errors':errors});browser.close()
(OUT/'client-users-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
