'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync('assets/admin-operations.js','utf8');
async function setup(failSync=false){
 const nodes=new Map(),calls=[],messages=[];
 function node(){return{value:'',checked:false,disabled:false,readOnly:false,innerHTML:'',textContent:'',events:{},addEventListener(k,v){this.events[k]=v;},showModal(){this.open=true;},close(){this.open=false;},querySelector(s){return get(s);},replaceChildren(){}};}
 function get(selector){if(!nodes.has(selector))nodes.set(selector,node());return nodes.get(selector);}
 const form=get('#calendar-form');form.elements=Object.fromEntries(['id','version','name','url','property_id','provider','enabled'].map(k=>[k,node()]));form.reset=()=>Object.values(form.elements).forEach(x=>{x.value='';x.checked=false;});form.closest=()=>get('#calendar-dialog');
 const properties=[{id:'first',name:'First property'},{id:'second',name:'Second & private home'}];
 const operations={bookings:[],calendars:properties.map(p=>({property_id:p.id,feeds:[],summary:{feed_count:0,configured:false},export_url:'https://example.invalid/calendar/private.ics'}))};
 const studio={status:(...args)=>messages.push(args),api:async(path,data)=>{calls.push({path,data});if(path.endsWith('/sync')&&failSync)throw Error('Synthetic import failure');return{id:'saved-feed'};}};
 vm.runInNewContext(source,{document:{querySelector:get,querySelectorAll:()=>[]},window:{BritsmaidStudio:studio},URL,fetch:async path=>({ok:true,json:async()=>path.endsWith('/content')?{properties}:operations}),FormData:class{constructor(f){this.values=Object.entries(f.elements).filter(([k,x])=>!x.disabled&&k!=='enabled').map(([k,x])=>[k,x.value]);}[Symbol.iterator](){return this.values[Symbol.iterator]();}},navigator:{},console});
 await new Promise(resolve=>setImmediate(resolve));
 return{get,form,calls,messages,async add(provider){await get('#calendar-list').events.click({target:{closest:s=>s==='[data-add-calendar]'?{dataset:{addCalendar:'second',provider}}:null}});},async submit(){return form.events.submit({preventDefault(){},target:form});}};
}
test('each property has four OTA actions and opens a locked matching property',async()=>{
 const s=await setup(),html=s.get('#calendar-list').innerHTML;
 assert.equal((html.match(/data-add-calendar=/g)||[]).length,8);
 for(const name of ['Airbnb','Booking.com','MakeMyTrip','Vrbo'])assert.ok(html.includes(`data-provider="${name}"`));
 await s.add('Airbnb');assert.equal(s.form.elements.property_id.value,'second');assert.equal(s.form.elements.property_id.disabled,true);assert.equal(s.form.elements.name.value,'Airbnb · Second & private home');assert.equal(s.form.elements.provider.value,'Airbnb');
 await s.add('MakeMyTrip');assert.match(s.get('#calendar-provider-help').textContent,/if available/);assert.match(html,/optional/);
});
test('saving imports automatically using the returned feed id and chosen property',async()=>{
 const s=await setup();await s.add('Airbnb');s.form.elements.url.value='https://www.airbnb.co.in/calendar/test.ics?token=synthetic';await s.submit();
 assert.equal(s.calls[0].data.property_id,'second');assert.equal(s.calls[0].data.provider,'Airbnb');assert.equal(s.calls[0].data.enabled,true);assert.equal(s.calls[1].path,'/admin/api/calendars/sync');assert.equal(s.calls[1].data.id,'saved-feed');assert.match(s.messages.at(-1)[0],/saved and imported/);
});
test('failed first import reports saved-but-needs-attention without false success',async()=>{
 const s=await setup(true);await s.add('Vrbo');s.form.elements.url.value='https://www.vrbo.com/test.ics';await s.submit();assert.match(s.messages.at(-1)[0],/saved, but the first import needs attention/);assert.equal(s.messages.at(-1)[1],true);assert.equal(s.form.querySelector('[type=submit]').disabled,false);
});
test('disabled new feed is saved without a network import',async()=>{
 const s=await setup();await s.add('Booking.com');s.form.elements.enabled.checked=false;s.form.elements.url.value='https://ical.booking.com/test.ics';await s.submit();assert.equal(s.calls.length,1);assert.equal(s.calls[0].data.enabled,false);assert.equal(s.messages.at(-1)[0],'Calendar settings saved.');
});
