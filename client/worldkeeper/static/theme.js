/* Appearance is local to this browser; no account data or external requests. */
'use strict';
(()=>{
 const choices=new Map([['verdant','Forest'],['dungeon','Dungeon crawl'],['ember','Ember'],['moonlit','Moonlit'],['parchment','Parchment'],['underdark','Underdark']].sort((a,b)=>a[1].localeCompare(b[1],'en')));
 const key='worldkeeper.appearance';let current='verdant',picker;
 function apply(value){current=choices.has(value)?value:'verdant';document.documentElement.dataset.theme=current;if(picker)picker.value=current;window.dispatchEvent(new Event('worldkeeper:theme-change'));}
 function saved(){try{return localStorage.getItem(key);}catch{return 'verdant';}}
 apply(saved());window.WorldTheme=Object.freeze({current:()=>current});
 document.addEventListener('DOMContentLoaded',()=>{
  picker=document.getElementById('theme');
  for(const [value,label] of choices)picker.append(new Option(label,value));
  picker.value=current;picker.addEventListener('change',()=>{apply(picker.value);try{localStorage.setItem(key,current);}catch{/* Theme still works when browser storage is disabled. */}});
 },{once:true});
 window.addEventListener('storage',event=>{if(event.key===key||event.key===null)apply(saved());});
})();
