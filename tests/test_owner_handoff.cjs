const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
function setup(fail=false){
 const ready=[],events={},popups=[];let saves=0;
 function element(){return {children:[],hidden:false,value:'',textContent:'',disabled:false,append(...xs){this.children.push(...xs);},after(){},addEventListener(){},setCustomValidity(){}};}
 const fields={};for(const [key,value] of Object.entries({owner_name:'Synthetic owner',phone:'+919876543210',email:'owner@example.invalid',contact_method:'Email',location:'Thrissur',bedrooms:'4',land_cents:'25',proposal_notes:'Pool care & linen 🌴',consent:'on'}))fields[key]={...element(),name:key,value};
 const primary={...element(),type:'submit'},status=element(),download=element(),note=element();let channels;
 primary.after=x=>channels=x;
 const form={elements:fields,dataset:{formType:'management',leadSource:'calculator'},querySelector(s){return s==='[type=submit]'?primary:s==='.form-status'?status:s==='.download-enquiry'?download:s==='.note'?note:null;},querySelectorAll(s){return s.includes('type="submit"')?[primary,...(channels?.children||[])]:[];},addEventListener(n,fn){events[n]=fn;},reportValidity(){return true;}};
 class Data{constructor(){this.rows=Object.values(fields).map(x=>[x.name,x.value]);}entries(){return this.rows[Symbol.iterator]();}getAll(){return ['pool','wifi'];}}
 const document={addEventListener(n,fn){ready.push(fn);},querySelector(){return null;},querySelectorAll(){return [form];},createElement:element,body:{appendChild(){}}};
 const window={matchMedia(){return {matches:false};},BritsmaidConfig:{leadEndpoint:'/api/leads'},BritsmaidEarnings:{calculate(){return {low:100000,high:150000};}},BritsmaidLeads:{async submit(){saves++;if(fail)throw new Error('Connection interrupted');return {accepted:true,submission_id:'test',reference:'ENQ-TEST'};}},open(){const popup={opener:{},closed:false,location:{replace(url){popup.url=url;}},close(){this.closed=true;}};popups.push(popup);return popup;}};
 const context={window,document,FormData:Data,crypto:require('node:crypto').webcrypto,location:{pathname:'/partner-with-us.html',search:''},URLSearchParams,setTimeout,clearTimeout};
 for(const name of ['enquiry-messages.js','enquiries.js'])vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets',name),'utf8'),context);
 ready[1]();
 return {fields,events,status,popups,get saves(){return saves;},submit:()=>events.submit({preventDefault(){},submitter:{value:'whatsapp'}})};
}
test('direct WhatsApp submission saves proposal first and opens complete draft with actual receipt',async()=>{
 const x=setup();await x.submit();assert.equal(x.saves,1);assert.match(x.status.textContent,/Enquiry submitted/);
 const message=new URL(x.popups[0].url).searchParams.get('text');
 for(const text of ['TAILORED PROPERTY PROPOSAL','Synthetic owner','Thrissur','Pool care & linen 🌴','Swimming pool, Wi-Fi','1,00,000','ENQ-TEST'])assert(message.includes(text),text);
 await x.submit();assert.equal(x.saves,1,'same saved answers must not create a second CRM record');
});
test('failed save closes reserved window and never claims enquiry was submitted',async()=>{
 const x=setup(true);await x.submit();assert(x.popups[0].closed);assert.equal(x.popups[0].url,undefined);assert.match(x.status.textContent,/not been confirmed as saved/);
});
