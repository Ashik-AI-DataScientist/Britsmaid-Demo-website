/* Test real message formatting and external-app handoff without sending anything. */
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
function setup(blocked=false){
 const links=[],popup={opener:{},closed:false,location:{replace(url){popup.url=url;}},close(){this.closed=true;}};
 const document={addEventListener(){},createElement(){return {click(){links.push(this.href);},remove(){}};},body:{appendChild(){}}};
 const window={open(){return blocked?null:popup;}};
 vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../assets/enquiry-messages.js'),'utf8'),{window,document});
 return {api:window.BritsmaidMessages,window,popup,links};
}
test('proposal keeps complete answers, readable amenities and revenue range without internal data',()=>{
 const {api}=setup();const message=api.property({form_type:'proposal',answers:{owner_name:'Test owner',email:'test@example.invalid',location:'Thrissur & Kochi',property_type:'Farm stay',bedrooms:'4',amenities:['pool','wifi'],proposal_notes:'Linen & cleaning\nPlease call after 6 🌴',future_field:'Additional answer',website_url:'HONEYPOT',consent:'SECRET'},calculator:{estimate:{low:125000,high:160000}}});
 for(const value of ['TAILORED PROPERTY PROPOSAL','Test owner','Thrissur & Kochi','Farm stay','Swimming pool, Wi-Fi','Linen & cleaning\nPlease call after 6 🌴','Additional answer','1,25,000–1,60,000'])assert(message.includes(value),value);
 assert(!/HONEYPOT|SECRET|reference:|submission_id/.test(message));
});
test('sale captures ownership, price and timeline; only actual receipt becomes enquiry reference',()=>{
 const {api}=setup();const message=api.property({form_type:'sale',reference:'LEAD-TEST',answers:{title_status:'Joint ownership',expected_price:'INR 90 lakh',reason:'Relocation',timeline:'Three months',listed_elsewhere:'Yes',open_to_interim_management:'Yes'}});
 for(const value of ['PROPERTY SALE ENQUIRY','Joint ownership','INR 90 lakh','Relocation','Three months','Enquiry reference: ENQ-TEST'])assert(message.includes(value));
});
test('WhatsApp and email preserve Unicode, multiline notes and reserved characters',()=>{
 const {api,window}=setup();const message='Hello 🌴\nDates: 2027-02-12 to 2027-02-15\nNotes: A&B + 50% #1';
 const wa=new URL(api.href('whatsapp',message));assert.equal(wa.pathname,'/919495392697');assert.equal(wa.searchParams.get('text'),message);
 const email=new URL(api.href('email',message,'Property & stay'));assert.equal(email.pathname,'contact@britsmaid.in');assert.equal(email.searchParams.get('body'),message);assert.equal(email.searchParams.get('subject'),'Property & stay');
 window.BritsmaidContact={whatsapp:'919999999999',email:'owner@example.invalid'};assert(api.href('whatsapp',message).includes('/919999999999?'));assert(api.href('email',message).startsWith('mailto:owner@example.invalid?'));
});
test('WhatsApp window is reserved during click, isolated, then redirected or closed on failure',()=>{
 const {api,popup}=setup();const handoff=api.reserve('whatsapp');assert.equal(popup.opener,null);handoff.send('https://wa.me/test');assert.equal(popup.url,'https://wa.me/test');handoff.cancel();assert(popup.closed);
});
test('blocked popups and email use visible user-initiated link fallback',()=>{
 const {api,links}=setup(true);api.reserve('whatsapp').send('https://wa.me/test');api.reserve('email').send('mailto:test@example.invalid');assert.deepEqual(links,['https://wa.me/test','mailto:test@example.invalid']);
});
