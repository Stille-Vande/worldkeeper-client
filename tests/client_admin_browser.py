from browser_navigation import navigate
"""Browser coverage of the local administration workspace using isolated API fixtures."""
import os,json,mimetypes,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get('WORLDKEEPER_TEST_REPORTS','test-results'));OUT.mkdir(parents=True,exist_ok=True);results=[]
CSP=re.search(r"'Content-Security-Policy':\"([^\"]+)\"",(ROOT/'client/worldkeeper/web.py').read_text())[1]
with sync_playwright() as playwright:
 for engine in ('chromium','firefox'):
  browser=getattr(playwright,engine).launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];writes=[];calls=[]
  page.on('pageerror',lambda error:errors.append(str(error)));page.on('dialog',lambda dialog:dialog.accept())
  config={'module':'Owned.mod','server_name':'Owned world','max_players':8,'pvp':1,'difficulty':3,'min_level':1,'max_level':40,'enforce_legal':False,'item_level':False,'public_server':False}
  world={'id':'owned-world','name':'Owned world','edition':'edition:owned-adventure','phase':'ready','state':'stopped','config':config,'cpus':[6,26],'port':5399,'memory_gib':2,'database':'sqlite'}
  capacity={'core_slots':[[6,26],[7,27]],'memory_available_gib':8,'next_port':5400,'used_ports':[]}
  overview={'worlds':[world],'jobs':[],'capacity':capacity,'repository':{'connected':True},'busy':False}
  catalog=json.loads((ROOT/'client/worldkeeper/settings_catalog.json').read_text());settings=[]
  for row in catalog['settings']:settings.append(row|{'value':row['default'],'scope':'native','tml_key':row['key']})
  settings.insert(0,{'key':'max_players','label':'Maximum players','type':'integer','group':'Players & world behavior','constraints':{'min':1,'max':96},'default':8,'value':8,'description':'Maximum simultaneous players.','tml_key':'server.login.max-players','scope':'core'})
  edition={'id':'edition:owned-adventure','title':'Owned adventure','release':'1.0','category':'adventure'}
  local={'unlocked':False,'favorites':[edition],'backups':[],'revision':1,'unused':1}
  plugin_rows=json.loads((ROOT/'client/worldkeeper/plugins_catalog.json').read_text())['plugins']
  plugin_state={r['name']:r['name']=='ServerLogRedirector' for r in plugin_rows}
  def route(route):
   u=urlsplit(route.request.url);path=u.path;q={k:v[0] for k,v in parse_qs(u.query).items()};data=route.request.post_data_json if route.request.method=='POST' else {};value={};status=200
   if u.hostname!='127.0.0.1':route.abort();return
   if not path.startswith('/api/'):
    file=ROOT/'client/worldkeeper/static'/('index.html' if path=='/' else path.removeprefix('/assets/'));route.fulfill(body=file.read_bytes(),content_type=mimetypes.guess_type(str(file))[0] or 'text/plain',headers={'Content-Security-Policy':CSP});return
   action=path[5:];calls.append((action,q))
   if route.request.method=='POST':writes.append((action,data))
   if action=='session':value={'csrf':'fixture','actor':{'subject':'local-owner','role':'owner','label':'Local administrator','permissions':[],'worlds':'*'}} if local['unlocked'] else {'error':'Unlock first'};status=200 if local['unlocked'] else 401
   elif action=='auth_status':value={'setup_required':False}
   elif action=='login':local['unlocked']=True;value={'csrf':'fixture','actor':{'subject':'local-owner','role':'owner','label':'Local administrator','permissions':[],'worlds':'*'}}
   elif action=='overview':value=overview
   elif action=='favorites':value={'entries':local['favorites']}
   elif action=='favorite':local['favorites']=[];value={'entries':[]}
   elif action=='details':value={'world':world,'revision':'resource-revision','modules':['Owned.mod','Owned2.mod'],'players':0,'player_files':'https://nwn.dungeon-master.ai/repository/downloads?id=edition:owned-adventure','database':'sqlite','database_configured':False,'player_password_set':False,'plugins':['Administration'],'capacity':capacity,'minimum_memory_gib':1,'restart_policy':'unless-stopped'}
   elif action=='plugins':value={'revision':'plugins-revision','enabled':True,'running':world['state']=='running','database_required':False,'dotnet_assembly':'','source_commit':'1ae87d0'+'0'*33,'engine':'8193.37.17','unknown':[],'plugins':[r|{'enabled':plugin_state[r['name']],'default':r['name']=='ServerLogRedirector','required':False,'locked':False} for r in plugin_rows]}
   elif action=='plugins_save':
    assert data['revision']=='plugins-revision' and data['confirm']
    if data.get('reset'):plugin_state.update({r['name']:r['name']=='ServerLogRedirector' for r in plugin_rows})
    else:plugin_state.update(data['plugins'])
    value={'ok':True}
   elif action=='native_settings':value={'settings':settings,'revision':str(local['revision']),'baseline_source':'Prepared edition','file_error':None,'protected':'Networking and vault layout are managed by Worldkeeper.','running':world['state']=='running'}
   elif action=='settings_preview':
    changes=[]
    for row in settings:
     new=row['default'] if data.get('reset') else data.get('native',{}).get(row['key'],data.get('changes',{}).get(row['key'],row['value']))
     if new!=row['value']:changes.append({'label':row['label'],'before':row['value'],'after':new})
    value={'changes':changes,'message':'Applies on next start.'}
   elif action=='settings_apply':
    assert data['revision']==str(local['revision']) and data['confirm'];local['revision']+=1
    for row in settings:row['value']=row['default'] if data.get('reset') else data.get('native',{}).get(row['key'],data.get('changes',{}).get(row['key'],row['value']))
    value={'ok':True}
   elif action=='archive':world['phase']='archived';value={'message':'Archived.'}
   elif action=='restore_preview':value={'proof':'a'*32,'memory_gib':2,'cpus':[7,27],'port':5400,'message':'The server stays stopped.'}
   elif action=='restore':world.update(phase='ready',cpus=[7,27],port=5400);value={'ok':True}
   elif action=='delete_instance':assert data['name']=='Owned world';overview['worlds']=[];value={'ok':True}
   elif action=='players':value={'available':True,'players':[{'id':'1','token':'connection-token','name':'Owned hero','player':'Player','dm':False}]}
   elif action in ('save_players','broadcast','kick'):value={'ok':True}
   elif action=='backups':value={'entries':local['backups'],'scope':'Local characters, databases and saves.','external_database':False}
   elif action=='backup_create':local['backups']=[{'id':'1'*19+'-abcdef01','label':'Manual backup','at':1,'file_count':2,'bytes':100}];value={'ok':True}
   elif action=='backup_restore':value={'ok':True}
   elif action=='backup_delete':local['backups']=[];value={'ok':True}
   elif action=='settings_history':value={'entries':[]}
   elif action=='history':value={'entries':[{'name':'Owned world','action':'Settings saved','at':1,'detail':'Sticky modes'}]}
   elif action=='logs':value={'text':'Owned log <script>safe text</script>'}
   elif action=='downloads':value={'files':2,'bytes':200,'unused_files':local['unused'],'unused_bytes':100*local['unused'],'busy':False,'instances':overview['worlds']}
   elif action=='cache_prune':local['unused']=0;value={'ok':True}
   elif action=='updates':value={'installed':'0.2.0','latest':'0.3.0','available':True,'checked_at':1,'notes':['Owned update note'],'command':'wget -O install.py https://client.dungeon-master.ai/install.py\nsudo python3 install.py','website':'https://client.dungeon-master.ai','error':None}
   else:raise AssertionError(action)
   route.fulfill(status=status,body=json.dumps(value),content_type='application/json')
  page.route('**/*',route);page.goto('http://127.0.0.1:5121/');page.fill('#login-username','admin');page.fill('#login-password','owned fixture passphrase');page.locator('#login-form button').click();page.get_by_role('button',name='Manage',exact=True).click();page.get_by_role('button',name='World settings',exact=True).click()
  search=page.get_by_role('searchbox',name='Find a setting');search.fill('sticky');sticky=page.locator('[data-setting="ruleset.combat.sticky-modes"]');old=sticky.is_checked();sticky.set_checked(not old)
  page.wait_for_timeout(5200);assert sticky.is_checked()!=old and search.input_value()=='sticky';page.get_by_role('button',name='Review changes',exact=True).click();page.get_by_role('button',name='Save settings',exact=True).click();page.get_by_text('Settings saved for the next Start.',exact=True).wait_for()
  page.get_by_role('searchbox',name='Find a setting').fill('sticky');assert page.locator('[data-setting="ruleset.combat.sticky-modes"]').is_checked()!=old
  page.get_by_role('button',name='Restore template defaults',exact=True).click();page.get_by_role('button',name='Save settings',exact=True).click();page.get_by_text('Settings saved for the next Start.',exact=True).wait_for()
  for width in (2560,1920,1477,1440,1024,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width,'settings');assert page.evaluate("()=>{const panel=document.querySelector('#admin-panel'),content=document.querySelector('#content');return Math.abs(panel.getBoundingClientRect().width-content.getBoundingClientRect().width)<2}"),(engine,width,'full administration width');page.screenshot(path=str(OUT/(engine+'-admin-settings-'+str(width)+'.png')))
  page.set_viewport_size({'width':1440,'height':1000});page.get_by_role('button',name='NWNX plugins',exact=True).click()
  expect(page.get_by_role('checkbox',name='Ruby',exact=True)).not_to_be_checked();page.get_by_role('searchbox',name='Find an NWNX plugin').fill('Ruby');page.get_by_role('checkbox',name='Ruby',exact=True).check()
  assert page.get_by_role('link',name='Ruby documentation').get_attribute('href').startswith('https://github.com/nwnxee/unified/')
  page.wait_for_timeout(5200);expect(page.get_by_role('checkbox',name='Ruby',exact=True)).to_be_checked()
  page.get_by_role('button',name='Save plugins',exact=True).click();expect(page.get_by_role('checkbox',name='Ruby',exact=True)).to_be_checked()
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width,'plugins');page.screenshot(path=str(OUT/(engine+'-plugins-'+str(width)+'.png')))
  page.get_by_role('button',name='Restore template plugins',exact=True).click();expect(page.get_by_role('checkbox',name='Ruby',exact=True)).not_to_be_checked()
  world['state']='running';page.get_by_role('button',name='Overview & access',exact=True).click();page.get_by_role('button',name='NWNX plugins',exact=True).click();expect(page.get_by_role('button',name='Save plugins',exact=True)).to_be_disabled();expect(page.get_by_role('checkbox',name='Ruby',exact=True)).to_be_disabled();world['state']='stopped'
  page.set_viewport_size({'width':1440,'height':1000});page.get_by_role('button',name='Players',exact=True).click();page.get_by_text('Owned hero',exact=True).wait_for();page.get_by_role('button',name='Save connected characters').click();page.get_by_role('textbox',name='Server message').fill('Hello players');page.get_by_role('button',name='Broadcast',exact=True).click();page.get_by_role('button',name='Disconnect',exact=True).click()
  page.get_by_role('button',name='Recovery',exact=True).click();page.get_by_role('button',name='Create progress backup').click();page.get_by_role('button',name='Restore',exact=True).wait_for();page.get_by_role('button',name='Restore',exact=True).click();page.get_by_role('button',name='Delete',exact=True).click();page.get_by_text('No progress backups yet.',exact=True).wait_for()
  page.get_by_role('button',name='Logs & activity',exact=True).click();page.get_by_text('Owned log <script>safe text</script>',exact=True).wait_for();assert page.locator('.engine-log script').count()==0
  page.get_by_role('button',name='Overview & access',exact=True).click();page.get_by_role('button',name='Archive server',exact=True).click();page.get_by_role('button',name='Restore server',exact=True).click();page.get_by_role('button',name='Review allocation').click();page.locator('#dialog').get_by_role('button',name='Restore server',exact=True).click();page.get_by_role('button',name='Archive server',exact=True).wait_for()
  page.get_by_role('button',name='Permanently delete…').click();delete=page.get_by_role('button',name='Delete permanently');assert delete.is_disabled();page.get_by_label('Type the exact server name').fill('wrong');assert delete.is_disabled();page.get_by_label('Type the exact server name').fill('Owned world');delete.click();page.get_by_text('Your host is ready.',exact=False).wait_for()
  navigate(page, 'favorites');page.get_by_role('searchbox',name='Search favorites').fill('Owned');page.get_by_text('Owned adventure',exact=True).wait_for();page.get_by_role('button',name='★',exact=True).click();page.get_by_text('Save favorites with the ☆',exact=False).wait_for()
  navigate(page, 'downloads');page.get_by_role('button',name='Remove unused downloads').click();expect(page.get_by_role('button',name='Remove unused downloads')).to_be_disabled()
  navigate(page, 'updates');page.get_by_text('An update is available.',exact=True).wait_for();page.get_by_role('button',name='Check for updates',exact=True).click();page.wait_for_timeout(200);assert any(a=='updates' and q.get('force')=='true' for a,q in calls)
  for width in (1440,390,320):
   page.set_viewport_size({'width':width,'height':900});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(engine,width,'updates');page.screenshot(path=str(OUT/(engine+'-client-updates-'+str(width)+'.png')))
  assert not errors,errors
  expected={'plugins_save','settings_preview','settings_apply','save_players','broadcast','kick','backup_create','backup_restore','backup_delete','archive','restore_preview','restore','delete_instance','favorite','cache_prune'}
  assert expected<={a for a,_ in writes},writes
  results.append({'browser':engine,'admin_settings_draft_review_defaults':True,'archive_restore_delete':True,'favorites_download_cleanup':True,'players_backups_logs':True,'update_check':True,'responsive_widths':[2560,1920,1477,1440,1024,390,320],'errors':errors});browser.close()
(OUT/'client-admin-browser.json').write_text(json.dumps(results,indent=2));print(json.dumps(results))
