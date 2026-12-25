'use strict';
(()=>{
 const K=window.Worldkeeper,{api,el,field,values,appendAction}=K;
 const button=(label,fn,right)=>{const b=el('button',label);b.type='button';b.onclick=fn;if(right)b.dataset.permission=right;return b;};
 const size=n=>n>=1024**2?(n/1024**2).toFixed(1)+' MiB':Math.ceil(n/1024)+' KiB';
 function message(box,text,error=false){box.textContent=text;box.className=error?'error':'';}
 async function world(box,id){
  const title=el('h2','Automatic player downloads'),note=el('p'),facts=el('div',undefined,'facts'),notice=el('p'),form=el('form'),fields=el('div',undefined,'settings-grid');box.append(title,note,facts,form,notice);notice.setAttribute('role','status');let state;
  const enabled=field(fields,'Enable NWSync','enabled',false,'checkbox'),origin=field(fields,'Host address (same administration port)','origin','','url');origin.placeholder='http://192.168.1.20:5121';form.append(fields);
  const save=el('button','Save NWSync settings');save.dataset.permission='world.settings';appendAction(form,save);
  const build=button('Build player downloads',async()=>{build.disabled=true;try{const result=await api('nwsync_build',{id,revision:state.revision,confirm:true});message(notice,result.message);await load();}catch(e){message(notice,e.message,true);build.disabled=false;}},'world.settings');
  box.append(build,button('Refresh downloads',()=>load()));
  async function load(initial=false){
   try{state=await api('nwsync_status?id='+encodeURIComponent(id));if(!box.isConnected)return;note.textContent=state.note;facts.replaceChildren(el('p',state.state+' · '+(state.enabled?'Enabled':'Disabled')+(state.needed?' · HAK/TLK content':' · No HAK/TLK download needed')),el('p',state.url||'Set a reachable host address.'));
    if(state.hash)facts.append(el('p','Manifest: '+state.hash),el('p',size(state.bytes)+' · Built '+new Date(state.built_at*1000).toLocaleString()));
    if(state.enabled&&state.changed)facts.append(el('p',state.busy?'Preparing player downloads…':'Player content needs a new build.','error'));if(state.error)facts.append(el('p',state.error,'error'));
    if(state.live.hash)facts.append(el('p','Running manifest: '+state.live.hash));
    if(state.listen==='127.0.0.1')facts.append(el('p','To serve other players, run the installer with --listen and this host’s LAN address. TCP '+state.port+' serves both administration and NWSync.'));
    if(initial){enabled.checked=state.enabled;origin.value=state.origin;}
    const running=K.state()?.worlds.find(w=>w.id===id)?.state==='running';save.disabled=state.busy||running;build.disabled=state.busy||running||!state.enabled||!state.needed;enabled.disabled=origin.disabled=!K.can('world.settings');
    if(running)facts.append(el('p','Stop this server before changing or rebuilding downloads.'));
    if(state.busy)setTimeout(()=>{if(box.isConnected)load();},3000);
   }catch(e){message(notice,e.message,true);}
  }
  form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{const result=await api('nwsync_settings',{id,...values(form),revision:state.revision,confirm:true});message(notice,result.message);await load();}catch(e){message(notice,e.message,true);save.disabled=false;}};
  await load(true);
 }
 async function page(){
  const box=K.content();box.replaceChildren();let state;
  try{state=await api('encryption_status');}catch(e){box.append(el('p',e.message,'error'));return;}
  const panel=el('section',undefined,'admin-card');panel.append(el('h2','Encryption'),el('p',state.note),el('p','Listening on '+state.listen+' · TCP '+state.port));box.append(panel);
  const form=el('form'),fields=el('div',undefined,'settings-grid');field(fields,'Require HTTPS for administration','admin_https',state.admin_https,'checkbox');field(fields,'Require HTTPS for NWSync','nwsync_https',state.nwsync_https,'checkbox');form.append(fields);
  const cert=state.certificate,details=el('details');details.append(el('summary','Certificate · '+cert.kind));
  if(cert.available){details.append(el('p','Names: '+cert.names.join(', ')),el('p','Expires: '+new Date(cert.expires_at*1000).toLocaleString()),el('p','SHA-256: '+cert.sha256));}
  if(cert.kind==='locally generated')details.append(el('p','This certificate is unique to this installation. Browsers need you to trust it before HTTPS administration. NWSync clients need a trusted certificate chain instead.'));
  const https=el('a','Open HTTPS administration ↗','button');https.href='https://'+location.host+'/';https.target='_blank';https.rel='noopener';details.append(https);
  const inputs=el('div',undefined,'settings-grid'),certificate=field(inputs,'New PEM certificate chain','certificate_file','','file'),key=field(inputs,'Matching PEM private key','key_file','','file');certificate.accept=key.accept='.pem,.crt,.key';details.append(inputs,el('p','Optional: replace the certificate and its matching unencrypted private key together. Existing keys are never displayed. Stop NWSync-enabled servers before replacing certificates or changing their encryption requirement.'));form.append(details);
  const save=el('button','Save encryption settings','primary'),notice=el('p');notice.setAttribute('role','status');appendAction(form,save);form.append(notice);panel.append(form);
  form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{const data={admin_https:form.elements.admin_https.checked,nwsync_https:form.elements.nwsync_https.checked,revision:state.revision,confirm:true};if(certificate.files.length||key.files.length){if(!certificate.files.length||!key.files.length)throw Error('Choose both certificate and private key files.');if(certificate.files[0].size>32768||key.files[0].size>16384)throw Error('The certificate or key file is too large.');data.certificate=await certificate.files[0].text();data.private_key=await key.files[0].text();}const result=await api('encryption_save',data);certificate.value=key.value='';message(notice,result.message);if(result.reauthenticate||(result.admin_https&&location.protocol!=='https:')){location.href=(result.admin_https?'https:':location.protocol)+'//'+location.host+'/';return;}state=await api('encryption_status');}catch(e){message(notice,e.message,true);}finally{save.disabled=false;}};
 }
 window.WorldSecurity={world,page};
})();
