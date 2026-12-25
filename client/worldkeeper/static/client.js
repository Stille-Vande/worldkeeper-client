'use strict';
(()=>{
 const menu=document.getElementById('menu-toggle'),nav=document.getElementById('client-nav'),backdrop=document.getElementById('nav-backdrop'),mobile=matchMedia('(max-width:760px)'),groups=[...nav.querySelectorAll('.nav-group')];
 function drawer(open,restoreFocus=false){
  open=!!open&&!!actor&&mobile.matches;document.body.classList.toggle('nav-open',open);menu.setAttribute('aria-expanded',String(open));menu.setAttribute('aria-label',open?'Close navigation':'Open navigation');backdrop.hidden=!open;
  if(open){const current=nav.querySelector('button.active'),target=[current,current?.closest('details')?.querySelector('summary'),...nav.querySelectorAll('summary,button')].find(e=>e&&!e.hidden&&e.getClientRects().length);target?.focus();}
  else if(restoreFocus&&mobile.matches&&!menu.hidden)menu.focus();
 }
 menu.onclick=()=>drawer(!document.body.classList.contains('nav-open'));
 backdrop.onclick=()=>drawer(false,true);mobile.addEventListener('change',()=>drawer(false));
 document.addEventListener('keydown',e=>{
  if(!document.body.classList.contains('nav-open'))return;
  if(e.key==='Escape'){e.preventDefault();drawer(false,true);}
  else if(e.key==='Tab'){
   const targets=[menu,...nav.querySelectorAll('summary,button')].filter(n=>!n.hidden&&n.getClientRects().length),first=targets[0],last=targets.at(-1);
   if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}
   else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
  }
 });
 function navigation(openCurrent=false){
  const selected=view==='admin'?'servers':view;
  for(const b of nav.querySelectorAll('[data-view]')){const current=b.dataset.view===selected;b.classList.toggle('active',current);if(current)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');}
  for(const group of groups){
   group.hidden=![...group.querySelectorAll('[data-view]')].some(b=>!b.hidden);const current=!!group.querySelector('[aria-current="page"]');group.classList.toggle('has-current',current);
   if(group.hidden)group.open=false;else if(openCurrent)group.open=current;
  }
 }
 function appendAction(parent,button){const row=document.createElement('div');row.className='actions';row.append(button);parent.append(row);}
 const $=id=>document.getElementById(id),el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};let csrf='',setupCsrf='',state=null,view='servers',busy=false,sort='name',jobQuery='',worldQuery='',worldPhase='active',favorites=[],catalogOrigin=null,catalogSaving=false;
 let actor=null;
 const navRights={transfers:'host.transfers',security:'host.security',local:'host.imports',downloads:'host.downloads',databases:'host.databases',users:'host.users',history:'history.read',updates:'host.updates'};
 const buttonRights={Start:'world.control',Stop:'world.control',Restart:'world.control','Restore server':'world.archive','Archive server':'world.archive','Permanently delete…':'world.delete','Delete permanently':'world.delete','Review allocation':'world.archive','Save game access':'world.credentials','Show current DM password':'world.credentials','Show database connection':'world.credentials','Configure MariaDB':'world.credentials','Save allocation':'world.settings','Use chapter':'world.settings','Review changes':'world.settings','Save settings':'world.settings','Restore template defaults':'world.settings',Default:'world.settings','Review restore':'world.settings','Save connected characters':'world.players',Broadcast:'world.players',Disconnect:'world.players','Create progress backup':'world.backups','Restore':'world.backups','Delete':'world.backups','Browse modules':'host.provision','Provision by edition ID':'host.provision','Add your module':'host.imports','Provision this module':'host.provision','Provision':'host.provision','Review deployment':'host.provision','Provision this server':'host.provision',Retry:'host.provision'};
 function can(permission){return !!actor?.permissions?.includes(permission)||actor?.role==='owner';}
 function applyAccess(){
  nav.hidden=!actor;menu.hidden=!actor;document.body.classList.toggle('signed-in',!!actor);if(!actor)drawer(false);
  for(const b of document.querySelectorAll('[data-view]'))b.hidden=!!navRights[b.dataset.view]&&!can(navRights[b.dataset.view])||!directoryAllowed(b.dataset.view)&&!can('host.security');
  navigation();
  for(const b of document.querySelectorAll('#content button,#dialog-body button')){const right=b.dataset.permission||buttonRights[b.textContent];if(right)b.hidden=!can(right);}
  for(const input of document.querySelectorAll('[data-setting]'))if(!can('world.settings'))input.disabled=true;
 }
 new MutationObserver(applyAccess).observe(document.getElementById('content'),{childList:true,subtree:true});
 new MutationObserver(applyAccess).observe(document.getElementById('dialog-body'),{childList:true,subtree:true});
 function directoryAllowed(name){return !['worlds','adventures'].includes(name)||!!state&&state.catalogs?.[name]!==false;}
 function catalogView(message=''){
  const name=view,enabled=directoryAllowed(name),editable=can('host.security'),box=$('content'),frame=$('catalog'),key=name+':'+enabled+':'+editable;
  box.hidden=false;frame.hidden=!enabled;
  if(enabled){
   const url='https://'+name+'.dungeon-master.ai/';
   if(!frame.getAttribute('src')||new URL(frame.src).origin!==new URL(url).origin){catalogOrigin=null;frame.src=url+'?'+new URLSearchParams({parent_origin:location.origin,theme:window.WorldTheme.current()});}
  }else{frame.removeAttribute('src');catalogOrigin=null;}
  if(box.dataset.catalog===key&&!message)return;
  const restoreFocus=document.activeElement?.id==='directory-enabled';box.dataset.catalog=key;box.replaceChildren();
  if(editable){
   const row=el('div',undefined,'catalog-options'),label=el('label'),input=el('input'),status=el('span',message,'muted');input.type='checkbox';input.id='directory-enabled';input.checked=enabled;input.disabled=catalogSaving;status.setAttribute('role','status');
   label.append(input,el('span',name==='adventures'?'Enable adventure listings':'Enable persistent world listings'));row.append(label,status);box.append(row);
   input.onchange=async()=>{
    const checked=input.checked;catalogSaving=true;input.disabled=true;status.textContent='Saving…';
    try{const value=await api('catalogs_save',{adventures:state?.catalogs?.adventures!==false,worlds:state?.catalogs?.worlds!==false,[name]:checked});if(state)state.catalogs=value;applyAccess();if(view===name)catalogView('Saved for this host.');}
    catch(e){if(input.isConnected){input.checked=directoryAllowed(name);status.textContent=e.message;}}
    finally{catalogSaving=false;const current=$('directory-enabled');if(current)current.disabled=false;}
   };
   if(restoreFocus)input.focus();
  }
  if(!enabled)box.append(el('p',(name==='adventures'?'Adventure':'Persistent world')+' listings are off on this host. Your installed servers and personal modules are still available.'));
 }
 const origins=new Set(['worlds','adventures'].map(s=>'https://'+s+'.dungeon-master.ai'));
 async function api(action,data){const r=await fetch('/api/'+action,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':action==='setup'?setupCsrf:csrf},body:JSON.stringify(data)});const v=await r.json();if(!r.ok){if((r.status===401||r.status===403)&&['overview','session'].includes(action)&&csrf){csrf='';actor=null;applyAccess();$('workspace').hidden=true;$('unlock').hidden=false;$('signin').hidden=false;$('lock').hidden=true;$('identity').hidden=true;$('account').hidden=true;showLogin().catch(error);$('content').replaceChildren();$('dialog').close();}throw Error(v.error||'Request failed');}return v;}
 function error(e){$('error').textContent=e.message||String(e);}
 function dialog(title){drawer(false);$('dialog-title').textContent=title;$('dialog-body').replaceChildren();if(!$('dialog').open)$('dialog').showModal();return $('dialog-body');}
 $('close').onclick=()=>$('dialog').close();
 function field(form,label,key,value,type='text',options){const l=el('label'),span=el('span',label),n=options?el('select'):el('input');n.name=key;n.setAttribute('aria-label',label);if(type==='password')n.autocomplete='new-password';if(options)for(const [v,t] of options)n.append(new Option(t,v));else n.type=type;if(type==='checkbox')n.checked=!!value;else n.value=value??'';l.append(span,n);form.append(l);return n;}
 function values(form){const data={};for(const n of form.querySelectorAll('input,select,textarea'))if(n.name)data[n.name]=n.type==='checkbox'?n.checked:n.type==='number'?Number(n.value):n.value;return data;}
 async function refresh(){if(!actor||!csrf||busy||document.hidden)return;busy=true;try{state=await api('overview');actor=state.actor||actor;applyAccess();$('identity').textContent=actor?.label||actor?.username||'My account';$('account').setAttribute('aria-label','My account: '+$('identity').textContent);$('identity').hidden=false;$('capacity').hidden=!can('host.provision')&&!can('host.users');$('capacity').textContent=`${state.capacity.core_slots.length} available cores · ${state.capacity.memory_available_gib} GiB available · ${state.worlds.length} servers`;if(['servers','jobs'].includes(view))render();else if(view==='admin')window.WorldAdmin?.tick();if(['worlds','adventures'].includes(view)){if(!directoryAllowed(view)&&!can('host.security'))selectView('servers');else catalogView();}}catch(e){error(e);}finally{busy=false;}}
 function render(){const box=$('content'),focusedId=document.activeElement?.id,focused=focusedId==='job-search',selection=['job-search','world-search'].includes(focusedId)?document.activeElement.selectionStart:0;box.replaceChildren();if(view==='jobs'){
   const search=el('input');search.id='job-search';search.value=jobQuery;search.type='search';search.placeholder='Search provisioning history';search.setAttribute('aria-label','Search provisioning history');box.append(search);const rows=el('div');box.append(rows);function list(){rows.replaceChildren();for(const job of state.jobs.filter(j=>(j.world+' '+j.message+' '+j.state).toLowerCase().includes(search.value.toLowerCase()))){const row=el('div',undefined,'row'),text=el('div');text.append(el('strong',job.world),el('small',job.state+' · '+job.message));row.append(text);if(['failed','interrupted'].includes(job.state)){const b=el('button','Retry');b.disabled=state.busy;b.onclick=async()=>{try{await api('retry',{job:job.id});refresh();}catch(e){error(e);}};row.append(b);}rows.append(row);}if(!state.jobs.length)rows.append(el('p','Provision a module from the catalog to see progress here.'));}search.oninput=()=>{jobQuery=search.value;list();};list();if(focused){search.focus();search.setSelectionRange(selection,selection);}return;
  }
  const actions=el('div',undefined,'actions'),add=el('button','Browse modules','primary'),manual=el('button','Provision by edition ID');add.onclick=()=>selectView(directoryAllowed('adventures')?'adventures':'worlds');manual.onclick=()=>{const id=prompt('Prepared edition ID (from the module catalog)');if(id)deployment(id.startsWith('edition:')?id:'edition:'+id);};const own=el('button','Add your module');own.onclick=()=>selectView('local');if(directoryAllowed('adventures')||directoryAllowed('worlds'))actions.append(add,manual);actions.append(own);box.append(actions);
  if(!state.worlds.length){box.append(el('div',can('host.provision')?'Your host is ready. Add your own module'+(directoryAllowed('adventures')||directoryAllowed('worlds')?' or choose one from an enabled directory.':'. Public directories are disabled.'):'No servers are assigned to your account. You can browse the public catalogs; ask your administrator for local access.','card'));return;}
  const tools=el('div',undefined,'toolbar'),search=el('input'),phase=el('select');search.id='world-search';search.type='search';search.placeholder='Search installed servers';search.setAttribute('aria-label','Search installed servers');search.value=worldQuery;phase.setAttribute('aria-label','Server status');for(const [key,title] of [['active','Active servers'],['archived','Archived servers'],['all','All servers']])phase.append(new Option(title,key));phase.value=worldPhase;tools.append(search,phase);box.append(tools);search.oninput=()=>{worldQuery=search.value;render();};phase.onchange=()=>{worldPhase=phase.value;render();};
  const wrap=el('div',undefined,'table-wrap'),table=el('table'),head=el('thead'),hr=el('tr');for(const [key,title] of [['name','Server'],['state','State'],['port','UDP port'],['memory_gib','Resources'],['','']]){const th=el('th');if(key){const b=el('button',title+' ↕');b.onclick=()=>{sort=key;render();};th.append(b);}hr.append(th);}head.append(hr);table.append(head);const body=el('tbody');
  const worlds=state.worlds.filter(w=>(worldPhase==='all'||(worldPhase==='archived')===(w.phase==='archived'))&&(w.name+' '+w.config.module).toLowerCase().includes(worldQuery.toLowerCase())).sort((a,b)=>typeof a[sort]==='number'?a[sort]-b[sort]:String(a[sort]).localeCompare(String(b[sort])));
  for(const w of worlds){const tr=el('tr'),name=el('td');name.append(el('strong',w.name),el('small',w.config.module||w.phase));tr.append(name,el('td',w.phase==='ready'?w.state:w.phase),el('td',String(w.port)),el('td',`${w.memory_gib} GiB · CPUs ${w.cpus.join(', ')}`));const td=el('td'),button=el('button','Manage');button.onclick=()=>manage(w);td.append(button);tr.append(td);body.append(tr);}table.append(body);wrap.append(table);box.append(wrap);if(focusedId==='world-search'){search.focus();search.setSelectionRange(selection,selection);}
 }
 function selectView(name){if(!directoryAllowed(name)&&!can('host.security'))return false;window.WorldTransfers?.leave();if(navRights[name]&&!can(navRights[name]))return false;if(view==='local'&&window.WorldLocal?.dirty()&&!confirm('Leave this import? Unsaved choices will be discarded; any upload will pause after its current chunk.'))return false;window.WorldLocal?.leave();if(view==='admin'&&window.WorldAdmin?.dirty()&&!confirm('Discard unsaved settings?'))return false;window.WorldAdmin?.leave();window.WorldUpdates?.leave();view=name;$('error').textContent='';$('title').textContent=({servers:'My servers',jobs:'Provisioning',worlds:'Persistent worlds',adventures:'Adventures',favorites:'Favorites',downloads:'Downloads',history:'Activity',updates:'Client & updates',admin:'Server administration',databases:'Private databases',users:'Users & access',security:'Encryption'})[name]||'My modules';navigation(true);if(document.body.classList.contains('nav-open')){drawer(false);$('title').focus({preventScroll:true});}const remote=['worlds','adventures'].includes(name);delete $('content').dataset.catalog;if(!remote){$('catalog').removeAttribute('src');catalogOrigin=null;}$('catalog').hidden=!remote;$('content').hidden=false;if(remote)catalogView();else if(['servers','jobs'].includes(name)&&state)render();else if(name==='transfers')window.WorldTransfers?.page();else if(name==='local')window.WorldLocal?.page();else if(name==='users')window.WorldUsers?.page();else if(name==='security')window.WorldSecurity?.page();else if(name!=='admin')window.WorldAdmin?.page(name);return true;}
 for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{if(actor&&csrf)selectView(b.dataset.view);};
 window.addEventListener('worldkeeper:theme-change',()=>{if(!$('catalog').src)return;const origin=new URL($('catalog').src).origin;if(origins.has(origin))$('catalog').contentWindow?.postMessage({type:'worldkeeper:theme',value:window.WorldTheme.current()},origin);});
 function sendFavorites(origin){const dest=origin||catalogOrigin||new URL($('catalog').src||location.href).origin;if(origins.has(dest)){catalogOrigin=dest;$('catalog').contentWindow?.postMessage({type:'worldkeeper:favorites',ids:favorites.map(r=>r.id)},dest);}}
 async function loadFavorites(){const v=await api('favorites');favorites=v.entries;sendFavorites();return favorites;}
 async function toggleFavorite(edition,saved){const v=await api('favorite',{edition,saved});favorites=v.entries;sendFavorites();return favorites;}
 window.addEventListener('message',async e=>{if(e.source!==$('catalog').contentWindow||!origins.has(e.origin)||!e.data||$('catalog').hidden||!directoryAllowed(new URL(e.origin).hostname.split('.')[0]))return;
  if(e.data.type==='worldkeeper:ready'){sendFavorites(e.origin);return;}
  if(typeof e.data.entity_id!=='string'||!/^edition:[a-z0-9][a-z0-9-]{1,95}$/.test(e.data.entity_id))return;
  if(e.data.type==='worldkeeper:select')deployment(e.data.entity_id);
  if(e.data.type==='worldkeeper:favorite'&&typeof e.data.saved==='boolean'){try{await toggleFavorite(e.data.entity_id,e.data.saved);}catch(err){error(err);$('catalog').contentWindow.postMessage({type:'worldkeeper:favorite-error',message:err.message},e.origin);}}
 });
 async function deployment(edition){
  if(!can('host.provision')){error('Your administrator has not granted provisioning access.');return;}
  if(!edition.startsWith('local:')&&!directoryAllowed('worlds')&&!directoryAllowed('adventures')){error('Public directories are disabled. Use My modules.');return;}
  const box=dialog('Provision a module'),form=el('form'),grid=el('div',undefined,'settings-grid'),heading=el('h3','Loading module details…'),status=el('p','Looking up the title and recommended resources.');status.setAttribute('role','status');
  const name=field(grid,'Name','name',''),memory=field(grid,'RAM (GiB)','memory_gib',4,'number');name.maxLength=64;memory.min=1;
  let editedName=false,editedMemory=false;name.oninput=()=>editedName=true;memory.oninput=()=>editedMemory=true;
  field(grid,'UDP port · shared by the active world','port',5121,'number').readOnly=true;field(grid,'Public listing','public_server',false,'checkbox');
  const review=el('button','Review deployment','primary'),retry=el('button','Retry module details');review.disabled=true;retry.type='button';retry.hidden=true;
  const details=el('details');details.hidden=true;details.append(el('summary','Module reference'));
  form.append(heading,status,grid,details);appendAction(form,review);form.append(retry);box.append(form);
  async function loadDefaults(){
   retry.hidden=true;status.textContent='Looking up the title and recommended resources.';
   try{const defaults=await api('edition_defaults?'+new URLSearchParams({edition}));if(!form.isConnected||!$('dialog').open)return;
    heading.textContent=defaults.title;if(!editedName)name.value=defaults.name;if(!editedMemory)memory.value=defaults.memory_gib;memory.min=defaults.memory_gib;
    status.textContent='Downloads and preparation run in the background after you confirm. The server stays stopped until you start it.';
    details.replaceChildren(el('summary','Module reference'),el('p','Original module file: '+defaults.module),el('p',defaults.edition));details.hidden=false;review.disabled=false;
   }catch(e){if(!form.isConnected||!$('dialog').open)return;heading.textContent='Module details unavailable';status.textContent=e.message;retry.hidden=false;}
  }
  retry.onclick=loadDefaults;loadDefaults();
  form.onsubmit=async e=>{e.preventDefault();if(review.disabled)return;review.disabled=true;try{const input=values(form);if(!input.name)delete input.name;const plan=await api('plan',{edition,...input});const summary=dialog('Review deployment');summary.append(el('h3',plan.name),el('p',`${plan.files} files · ${(plan.bytes/1024**3).toFixed(2)} GiB · ${plan.memory_gib} GiB RAM · CPUs ${plan.cpus.join(', ')}`),el('p',`UDP ${plan.port} · ${plan.public_server?'Public listing enabled':'Public listing disabled'} · ${plan.database} persistence`),el('p',plan.message));const notes=el('details');notes.append(el('summary','Requirements and installation notes'));for(const note of plan.requirements)notes.append(el('p',note));summary.append(notes);const b=el('button','Provision this server','primary');b.onclick=async()=>{b.disabled=true;try{await api('provision',{proof:plan.proof,confirm:true});$('dialog').close();selectView('jobs');await refresh();}catch(e){b.disabled=false;error(e);}};appendAction(summary,b);}catch(e){review.disabled=false;error(e);}};
 }
 async function operate(w,action){try{await api(action,{id:w.id});$('dialog').close();await refresh();}catch(e){if(/Players may be connected|character saving/.test(e.message)&&confirm(e.message+' Continue?')){try{await api(action,{id:w.id,acknowledge:true});$('dialog').close();await refresh();}catch(err){error(err);}}else error(e);}}
 async function manage(w){if(selectView('admin'))await window.WorldAdmin.open(w.id);}
 function database(w){const box=dialog('MariaDB · verified TLS'),form=el('form'),grid=el('div',undefined,'settings-grid');box.append(el('p','Use your existing MariaDB server and a dedicated restricted account. Worldkeeper does not create another database server.'));
  for(const [key,title,value,type] of [['host','Hostname','','text'],['port','Port',3306,'number'],['database','Database','','text'],['username','Account','','text'],['password','Password','','password']])field(grid,title,key,value,type);const ca=el('textarea');ca.name='ca_pem';ca.placeholder='Private CA certificate (PEM), if required';ca.rows=5;ca.className='database-ca';const confirm=el('label'),check=el('input');check.type='checkbox';check.name='initialize_seed';check.required=true;confirm.append(check,el('span',w.edition?.startsWith('local:')?'Use this module’s existing database; no seed will be imported.':'Initialize this edition’s clean seed in the dedicated database.'));form.append(grid,ca,confirm);const submit=el('button','Verify TLS and configure','primary');appendAction(form,submit);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{await api('database',{id:w.id,...values(form),confirm:true});$('dialog').close();refresh();}catch(e){submit.disabled=false;error(e);}};box.append(form);
 }
 async function showLogin(){
  setupCsrf='';
  const status=await api('auth_status');$('unlock-form').hidden=!status.setup_required;$('login-form').hidden=status.setup_required;$('setup-form').hidden=true;
  $('auth-title').textContent=status.setup_required?'Set up your local administrator':'Sign in to your local host';$('auth-intro').textContent=status.setup_required?'Enter the installation access key, then choose your administrator username and password.':'Use your local username and password.';
 }
 function unlocked(value){setupCsrf='';csrf=value.csrf;actor=value.actor;applyAccess();navigation(true);$('signin').hidden=true;$('unlock').hidden=true;$('workspace').hidden=false;$('lock').hidden=false;$('account').hidden=false;$('error').textContent='';refresh();loadFavorites().catch(error);}
 async function submitAuth(form,action,data,onSuccess){const button=form.querySelector('button');button.disabled=true;$('login-status').textContent='';try{const v=await api(action,data);form.reset();onSuccess(v);}catch(e){$('login-status').textContent=e.message;}finally{button.disabled=false;}}
 $('unlock-form').onsubmit=e=>{e.preventDefault();submitAuth(e.target,'unlock',{key:$('access-key').value},v=>{setupCsrf=v.csrf;$('unlock-form').hidden=true;$('setup-form').hidden=false;$('auth-intro').textContent='Create the first administrator. Future sign-ins use your local account.';$('setup-username').focus();});};
 $('setup-form').onsubmit=e=>{e.preventDefault();submitAuth(e.target,'setup',values(e.target),unlocked);};
 $('login-form').onsubmit=e=>{e.preventDefault();submitAuth(e.target,'login',values(e.target),unlocked);};
 $('signin').onclick=()=>{$('unlock').hidden=false;showLogin().catch(error);};
 $('account').onclick=()=>{const body=dialog('My account'),form=el('form');body.append(el('p',actor.username+' · '+actor.role));field(form,'Current password','current_password','','password').autocomplete='current-password';for(const [label,key] of [['New password','password'],['Confirm new password','password_confirm']]){const input=field(form,label,key,'','password');input.minLength=15;input.maxLength=128;input.required=true;}form.append(el('p','Use 15–128 characters. Changing your password signs out all of your sessions.'));const status=el('p'),save=el('button','Change password','primary');form.append(status);appendAction(form,save);form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await api('password_change',values(form));form.reset();location.reload();}catch(e){status.textContent=e.message;save.disabled=false;}};body.append(form);};
 $('lock').onclick=async()=>{try{await api('lock',{});location.reload();}catch(e){error(e);}};
 async function uploadChunk(key,token,offset,body){const r=await fetch('/api/local-upload/'+key+'/'+token,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-CSRF-Token':csrf,'X-Upload-Offset':String(offset)},body});let v;try{v=await r.json();}catch{throw Error('Upload was interrupted. Reselect the same file in My modules to resume.');}if(!r.ok){const e=Error(v.error||'Upload failed');e.status=r.status;throw e;}return v;}
 async function transferChunk(key,offset,body){const r=await fetch('/api/transfer-upload/'+key,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-CSRF-Token':csrf,'X-Upload-Offset':String(offset)},body});const v=await r.json();if(!r.ok)throw Error(v.error||'Upload failed');return v;}
 window.Worldkeeper={transferChunk,api,can,applyAccess,actor:()=>actor,uploadChunk,el,field,values,dialog,appendAction,error,refresh,manage,selectView,deployment,database,loadFavorites,toggleFavorite,state:()=>state,content:()=>$('content'),title:text=>$('title').textContent=text,openCatalog:row=>{const name=row.category==='pw'?'worlds':'adventures';if(!directoryAllowed(name)){selectView(name);error('This directory is disabled on this host.');return;}if(selectView(name)){const u=new URL($('catalog').src);u.searchParams.set('id',row.id);$('catalog').src=u;}}};
 window.addEventListener('beforeunload',e=>{if(window.WorldTransfers?.dirty()||(view==='admin'&&window.WorldAdmin?.dirty()||view==='local'&&window.WorldLocal?.dirty())){e.preventDefault();e.returnValue='';}});
 api('session').then(v=>unlocked(v)).catch(()=>showLogin().catch(error));setInterval(refresh,5000);
})();
