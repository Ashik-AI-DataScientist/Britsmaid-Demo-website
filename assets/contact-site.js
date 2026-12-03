/* Contact handoff for the public static website; no simulated delivery or records. */
'use strict';
document.addEventListener('DOMContentLoaded',function(){
  window.BritsmaidConfig=Object.assign(window.BritsmaidConfig||{},{leadEndpoint:null,appsScriptUrl:null});
  const base=new URL('../',document.currentScript?.src||document.querySelector('script[src$="contact-site.js"]').src).pathname.replace(/\/$/,'');
  function links(){document.querySelectorAll('a[href^="/"]').forEach(a=>{const href=a.getAttribute('href');if(!href.startsWith('//')&&!href.startsWith(base+'/'))a.setAttribute('href',base+href);});}
  links();new MutationObserver(links).observe(document.body,{childList:true,subtree:true});
  const feedback=document.querySelector('#visitor-feedback');
  if(feedback){
    feedback.querySelector('[type=submit]').textContent='Prepare my feedback →';
    const output=feedback.querySelector('.feedback-status'),row=document.createElement('div');row.className='enquiry-share';row.hidden=true;output.after(row);
    feedback.addEventListener('input',()=>{row.hidden=true;output.textContent='';});
    feedback.addEventListener('submit',event=>{
      event.preventDefault();event.stopImmediatePropagation();if(!feedback.reportValidity())return;
      const d=new FormData(feedback),property=feedback.elements.property_id.selectedOptions[0].textContent;
      const message=['Hello Britsmaid, I would like to share my feedback.','Name: '+d.get('name'),'Property: '+property,'Experience: '+feedback.elements.experience_type.selectedOptions[0].textContent,'Rating: '+d.get('rating')+'/5','Email: '+(d.get('email')||'Not provided'),'Feedback: '+d.get('quote'),'Permission to publish: '+(feedback.elements.publish_permission.checked?'Yes':'No'),'Consent to respond: Yes'].join('\n');
      row.replaceChildren();[['WhatsApp','https://wa.me/919747083777?text='+encodeURIComponent(message)],['email','mailto:contact@britsmaid.in?subject=Britsmaid%20feedback&body='+encodeURIComponent(message)]].forEach(([name,href],i)=>{const a=document.createElement('a');a.className=i?'btn-secondary':'btn-primary';a.textContent='Send feedback via '+name+' ↗';a.href=href;if(!i){a.target='_blank';a.rel='noopener noreferrer';}row.append(a);});
      row.hidden=false;output.textContent='Your feedback is ready. Choose WhatsApp or email below and press Send to share it with our team. Nothing is published automatically.';
    });
  }
});
