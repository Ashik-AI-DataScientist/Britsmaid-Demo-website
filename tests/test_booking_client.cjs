/* Exercise the actual booking scripts without a browser, network or real leads. */
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'..');
function element(){return {disabled:false,hidden:false,textContent:'',children:[],classList:{add(){},remove(){}},append(x){this.children.push(x);},replaceChildren(){this.children=[];},setAttribute(){}};}
function setup(mode='ok'){
 const fields={};for(const [name,value] of Object.entries({check_in:'2027-02-12',check_out:'2027-02-15',guest_name:'Fictional test guest',email:'guest@example.invalid',phone:'',guests:'4',notes:'Kitchen request & late arrival 🌴',website_url:'',consent:'on'}))fields[name]={...element(),name,value,checked:name==='consent',setCustomValidity(v){this.error=v;}};
 const output=element(),buttons=[{...element(),value:'whatsapp'},{...element(),value:'email'}],events={};let shares,body;
 const form={elements:fields,dataset:{managedBooking:'true',property:'Divya Villa, Kumbalangi',propertyId:'kumbalangi-villa',propertyUrl:'https://britsmaid.example/stays/kumbalangi-villa'},addEventListener(n,fn){events[n]=fn;},querySelector(s){return s==='.booking-status'?output:null;},querySelectorAll(s){return s==='[type=submit]'?buttons:s==='input,select,textarea,button'?[...Object.values(fields),...buttons]:[];},reportValidity(){return !Object.values(fields).some(f=>f.error);}};
 output.after=x=>{shares=x;};buttons.forEach(b=>b.addEventListener=()=>{});
 class FormData{constructor(form){this.values=new Map(form?Object.values(form.elements).filter(f=>!f.disabled).map(f=>[f.name,f.value]):[]);}get(k){return this.values.get(k)??null;}append(k,v){this.values.set(k,v);}}
 const document={addEventListener(name,fn){if(name==='DOMContentLoaded')fn();},querySelector(s){if(s==='.booking-enquiry'||s.includes('.booking-enquiry[data-managed-booking'))return form;return null;},querySelectorAll(){return [];},createElement(){return element();}};
 const context={window:{},document,FormData,Intl,Date,URLSearchParams,crypto:require('node:crypto').webcrypto,setTimeout,clearTimeout,AbortController,console,fetch:async(url,opts)=>{
  if(url.startsWith('/api/availability/'))return {ok:true,json:async()=>({blocks:[],calendar:{configured:false}})};
  if(url==='/api/public-session')return {ok:true,json:async()=>({csrf:'synthetic'})};
  body=JSON.parse(opts.body);
  if(mode==='offline')throw new TypeError('Failed to fetch');
  if(mode==='timeout')throw Object.assign(new Error('aborted'),{name:'AbortError'});
  if(mode==='html')return {ok:false,status:503,json:async()=>{throw new Error('not JSON');}};
  if(mode==='invalid')return {ok:false,status:422,json:async()=>({error:'Please check your dates.'})};
  return {ok:true,status:200,json:async()=>({accepted:true,reference:'BM-TEST-ONLY'})};
 }};
 vm.createContext(context);
 vm.runInContext(fs.readFileSync(path.join(root,'assets/booking.js'),'utf8'),context);
 vm.runInContext(fs.readFileSync(path.join(root,'assets/guest.js'),'utf8'),context);
 return {fields,output,buttons,events,form,context,get shares(){return shares;},get body(){return body;},async submit(channel='whatsapp'){await events.submit({preventDefault(){},submitter:{value:channel}});}};
}
(async()=>{
 const ok=setup();await ok.submit();assert.match(ok.output.textContent,/Your enquiry is saved/);assert.equal(ok.shares.children.length,2);assert.equal(ok.body.property_id,'kumbalangi-villa');
 const href=ok.shares.children[0].href;const message=new URL(href).searchParams.get('text');
 for(const part of ['Divya Villa','2027-02-12','2027-02-15','Guests: 4','Kitchen request & late arrival 🌴','BM-TEST-ONLY','https://britsmaid.example/stays/kumbalangi-villa'])assert(message.includes(part),part);
 assert(Object.values(ok.fields).every(f=>!f.disabled));console.log('PASS saved booking draft preserves the submitted property, dates, contact, notes and reference');
 for(const mode of ['offline','timeout','html']){const x=setup(mode);await x.submit();assert.match(x.output.textContent,/could not confirm/);assert.equal(x.shares.children.length,2);assert(!x.shares.hidden);assert(!decodeURIComponent(x.shares.children[0].href).includes('BM-TEST-ONLY'));assert(x.buttons.every(b=>!b.disabled));console.log('PASS '+mode+' produces truthful WhatsApp/email recovery without a fake saved reference');}
 const invalid=setup('invalid');await invalid.submit();assert.match(invalid.output.textContent,/check your dates/);assert(invalid.shares.hidden);console.log('PASS validation errors require correction rather than claiming a saved enquiry');
 const email=setup();await email.submit('email');assert(email.shares.children[0].href.startsWith('mailto:contact@britsmaid.in'));console.log('PASS email-first draft uses the company inbox');
 const stale=setup();await stale.submit();stale.fields.notes.value='Changed';stale.events.input();assert(stale.shares.hidden);assert.equal(stale.output.textContent,'');console.log('PASS editing answers invalidates stale share links');
 const dates=setup();dates.fields.check_out.value='2027-02-11';await dates.submit();assert.equal(dates.body,undefined);console.log('PASS reversed dates cannot be submitted');
 const contact=setup();contact.fields.email.value='';await contact.submit();assert.equal(contact.body,undefined);console.log('PASS a completed enquiry requires a phone or email');
})().catch(e=>{console.error(e);process.exitCode=1;});
