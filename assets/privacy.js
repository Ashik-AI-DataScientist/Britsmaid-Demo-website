/* Basic consent mode: no Google requests before explicit analytics consent. */
'use strict';
(function(){
 const base=new URL('../',document.currentScript.src).pathname;
 const measurement=document.querySelector('meta[name="britsmaid-analytics-id"]')?.content||'';
 const eligible=/^G-[A-Z0-9]{6,20}$/.test(measurement)&&!/^\/(admin|api|calendar)(\/|$)/.test(location.pathname);
 const key='britsmaid-cookie-choice-v2',life=180*86400000;let choice=null,loaded=false;
 function valid(value){return value?.version===2&&value.essential===true&&typeof value.analytics==='boolean'&&value.measurement===measurement&&Number.isFinite(value.saved_at)&&Date.now()>=value.saved_at&&Date.now()-value.saved_at<life;}
 try{const saved=JSON.parse(localStorage.getItem(key));if(valid(saved))choice=saved;}catch(error){}
 function allowed(){return eligible&&choice?.analytics===true;}
 function clearAnalyticsCookies(){
  document.cookie.split(';').forEach(part=>{const name=part.split('=')[0].trim();if(!/^_ga(?:_|$)|^_gid$|^_gat(?:_|$)/.test(name))return;
   const domains=location.hostname.split('.').map((_,i)=>location.hostname.split('.').slice(i).join('.'));
   document.cookie=name+'=; Max-Age=0; path=/; SameSite=Lax';domains.forEach(domain=>{document.cookie=name+'=; Max-Age=0; path=/; domain='+domain+'; SameSite=Lax';});
  });
 }
 function loadAnalytics(){
  if(!allowed()||loaded)return;loaded=true;window['ga-disable-'+measurement]=false;
  window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments);};
  window.gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});
  const cleanPath=location.pathname;
  // Migrated Google tags can initialise before on-page config is applied.
  // Set privacy-safe defaults globally before loading any Google code.
  window.gtag('set',{page_location:location.origin+cleanPath,page_title:'Britsmaid | '+cleanPath,page_referrer:document.referrer?new URL(document.referrer).origin:'',allow_google_signals:false,allow_ad_personalization_signals:false});
  window.gtag('js',new Date());
  window.gtag('config',measurement,{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false,cookie_expires:90*86400,page_location:location.origin+cleanPath,page_title:'Britsmaid | '+cleanPath,page_referrer:document.referrer?new URL(document.referrer).origin:'',linker:{accept_incoming:false}});
  window.gtag('event','page_view',{send_to:measurement,page_location:location.origin+cleanPath,page_title:'Britsmaid | '+cleanPath,page_referrer:document.referrer?new URL(document.referrer).origin:''});
  const script=document.createElement('script');script.async=true;script.src='https://www.googletagmanager.com/gtag/js?id='+measurement;
  script.onerror=()=>{loaded=false;script.remove();};document.head.append(script);
 }
 const banner=document.createElement('section');banner.className='cookie-banner';banner.setAttribute('aria-label','Cookie preferences');
 banner.innerHTML='<div><strong>Your privacy. Your choice.</strong><p>Essential storage supports secure forms and your preferences. '+(eligible?'With your permission, Google Analytics helps us understand website visits. Analytics is optional; advertising tracking is off.':'Optional analytics is currently off. Advertising tracking is off.')+' <a href="'+base+'cookie-policy.html">Cookie notice</a></p></div><div class="cookie-actions"><button type="button" data-cookie-essential>Essential only</button><button type="button" data-cookie-accept'+(eligible?'':' hidden')+'>Allow analytics</button><button type="button" data-cookie-manage>Cookie settings</button></div>';
 banner.hidden=!!choice;document.body.append(banner);
 const dialog=document.createElement('dialog');dialog.className='cookie-dialog';dialog.setAttribute('aria-labelledby','cookie-heading');
 dialog.innerHTML='<form method="dialog"><h2 id="cookie-heading">Your cookie preferences</h2><p>Essential storage supports secure requests, admin sign-in and your privacy choice. You can use the website without analytics.</p><label><input type="checkbox" checked disabled> Essential storage · required</label><label><input type="checkbox" name="analytics"'+(eligible?'':' disabled')+'> Google Analytics · optional'+(eligible?'':' (not enabled)')+'</label><p>Analytics measures page visits and contact-button categories. We do not send form answers, contact details, guest IDs or payment information. Advertising features are off. Your choice is remembered for 180 days; you can change it from the footer.</p><button value="save">Save preferences</button><button value="cancel">Close</button></form>';
 document.body.append(dialog);const checkbox=dialog.querySelector('[name=analytics]');
 function open(){checkbox.checked=allowed();dialog.returnValue='';dialog.showModal();}
 function save(analytics){
  const wasAllowed=allowed();choice={version:2,essential:true,analytics:eligible&&analytics===true,advertising:false,measurement,saved_at:Date.now()};
  try{localStorage.setItem(key,JSON.stringify(choice));}catch(error){}
  banner.hidden=true;
  if(!allowed()){window['ga-disable-'+measurement]=true;clearAnalyticsCookies();if(wasAllowed&&loaded){location.reload();return;}}
  loadAnalytics();
 }
 banner.querySelector('[data-cookie-essential]').onclick=()=>save(false);
 banner.querySelector('[data-cookie-accept]').onclick=()=>save(true);
 banner.querySelector('[data-cookie-manage]').onclick=open;
 dialog.addEventListener('close',()=>{if(dialog.returnValue==='save')save(checkbox.checked);});
 const footer=document.querySelector('footer');if(footer){const button=document.createElement('button');button.type='button';button.className='cookie-reopen';button.textContent='Cookie preferences';button.onclick=open;footer.append(button);}
 document.addEventListener('click',event=>{if(!allowed()||!window.gtag)return;const a=event.target.closest('a[href]');if(!a)return;const u=new URL(a.href,location.href);let channel=u.hostname==='wa.me'?'whatsapp':u.protocol==='mailto:'?'email':u.protocol==='tel:'?'phone':null;if(channel)window.gtag('event','contact_click',{send_to:measurement,contact_channel:channel});});
 window.addEventListener('storage',event=>{if(event.key===key){window['ga-disable-'+measurement]=true;location.reload();}});
 if(!allowed())clearAnalyticsCookies();loadAnalytics();
})();
