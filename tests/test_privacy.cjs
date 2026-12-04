// Runs the real consent script against a small DOM harness; no Google requests.
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('assets/privacy.js','utf8'),id='G-TEST123456';
function setup({saved=null,measurement=id,path='/partner-with-us.html'}={}){
  const nodes=[],scripts=[],cookies=[],events={},store=new Map();let reloads=0;
  if(saved)store.set('britsmaid-cookie-choice-v2',JSON.stringify(saved));
  class Node{constructor(tag){this.tag=tag;this.parts=new Map();this.events={};this.checked=false;this.content='';}
    setAttribute(){} querySelector(s){if(!this.parts.has(s))this.parts.set(s,new Node(s));return this.parts.get(s);}
    append(n){nodes.push(n);} addEventListener(k,fn){this.events[k]=fn;} showModal(){this.open=true;} remove(){} }
  const footer=new Node('footer'),body=new Node('body');
  const document={currentScript:{src:'https://britsmaid.in/assets/privacy.js'},referrer:'https://example.com/private?email=private@example.com',
    querySelector(s){return s.startsWith('meta')?{content:measurement}:s==='footer'?footer:null;},createElement:t=>new Node(t),body,
    head:{append(s){scripts.push(s);}},addEventListener(k,fn){events[k]=fn;}};
  Object.defineProperty(document,'cookie',{get(){return '_ga=old; session=keep';},set(v){cookies.push(v);}});
  const window={addEventListener(k,fn){events[k]=fn;}};
  const context={window,document,URL,Date,Number,location:{hostname:'britsmaid.in',origin:'https://britsmaid.in',pathname:path,search:'?email=private@example.com',reload(){reloads++;}},localStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v)}};
  vm.runInNewContext(source,context);
  return{window,nodes,scripts,cookies,events,store,banner:nodes.find(n=>n.className==='cookie-banner'),dialog:nodes.find(n=>n.className==='cookie-dialog'),reloads:()=>reloads};
}
const current=analytics=>({version:2,essential:true,analytics,measurement:id,saved_at:Date.now()});
function test(name,fn){fn();console.log('PASS '+name);}
test('no Google tag or analytics queue before consent',()=>{let s=setup();assert.equal(s.scripts.length,0);assert.equal(s.window.gtag,undefined);assert.equal(s.banner.hidden,false);});
test('essential-only choice never loads Google',()=>{let s=setup();s.banner.querySelector('[data-cookie-essential]').onclick();assert.equal(s.scripts.length,0);assert.equal(JSON.parse(s.store.get('britsmaid-cookie-choice-v2')).analytics,false);});
test('explicit consent loads once with ads denied and no query/contact data',()=>{let s=setup();s.banner.querySelector('[data-cookie-accept]').onclick();assert.equal(s.scripts.length,1);let data=s.window.dataLayer.map(a=>Array.from(a));assert.equal(data[0][2].ad_storage,'denied');assert.equal(data[0][2].ad_user_data,'denied');const config=data.find(a=>a[0]==='config'),page=data.find(a=>a[0]==='event'&&a[1]==='page_view');assert.equal(config[2].allow_google_signals,false);assert.equal(page[2].page_location,'https://britsmaid.in/partner-with-us.html');assert.equal(page[2].page_referrer,'https://example.com');assert.equal(page[2].send_to,id);assert.equal(data[1][0],'set');assert.equal(data[1][1].page_location,'https://britsmaid.in/partner-with-us.html');assert.ok(!JSON.stringify(data).includes('private@example'));s.banner.querySelector('[data-cookie-accept]').onclick();assert.equal(s.scripts.length,1);});
test('saved consent resumes but expired or changed configuration asks again',()=>{assert.equal(setup({saved:current(true)}).scripts.length,1);let old=current(true);old.saved_at-=181*86400000;assert.equal(setup({saved:old}).scripts.length,0);assert.equal(setup({saved:current(true),measurement:'G-OTHER12345'}).scripts.length,0);});
test('revocation disables tracking, removes analytics cookies and reloads',()=>{let s=setup({saved:current(true)});s.banner.querySelector('[data-cookie-essential]').onclick();assert.equal(s.window['ga-disable-'+id],true);assert.equal(s.reloads(),1);assert.ok(s.cookies.some(c=>c.startsWith('_ga=;')));assert.ok(s.cookies.every(c=>!c.startsWith('session=')));});
test('blank measurement and admin context cannot start tracking',()=>{assert.equal(setup({measurement:''}).scripts.length,0);let s=setup({saved:current(true),path:'/admin'});assert.equal(s.scripts.length,0);});
test('contact clicks record channel only, never the message or contact address',()=>{let s=setup({saved:current(true)});s.events.click({target:{closest(){return{href:'https://wa.me/919747083777?text=private@example.com'};}}});let last=Array.from(s.window.dataLayer.at(-1));assert.equal(last[1],'contact_click');assert.equal(last[2].contact_channel,'whatsapp');assert.ok(!JSON.stringify(last).includes('private@example'));});
