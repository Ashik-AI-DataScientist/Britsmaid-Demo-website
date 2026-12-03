/* Plain-text enquiry drafts shared by WhatsApp and email. Nothing sends automatically. */
(function () {
  'use strict';
  var labels={owner_name:'Name',phone:'Phone / WhatsApp',email:'Email',location:'Property location',property_type:'Property type',bedrooms:'Bedrooms',furnished:'Furnishing',current_status:'Current management status',main_goal:'What I would like help with',contact_method:'Preferred contact method',contact_time:'Preferred contact time',land_cents:'Land extent (cents)',built_up_sqft:'Built-up area (sq ft)',amenities:'Amenities',amenities_notes:'Other amenities',description:'About the property',listing_url:'Existing listing',ready_date:'Available from',proposal_notes:'Additional details / questions',size:'Property size',size_unit:'Size unit',expected_price:'Expected price',title_status:'Title and ownership',reason:'Reason for selling',timeline:'Preferred timeline',listed_elsewhere:'Listed elsewhere',open_to_interim_management:'Open to management while selling'};
  var amenities={pool:'Swimming pool',gym:'Gym',garden:'Landscaped garden',parking:'Private parking',ac:'Air conditioning',wifi:'Wi-Fi'};
  function clean(value){return String(value==null?'':value).trim();}
  function money(value){return Number(value).toLocaleString('en-IN');}
  function property(draft){
    var answers=draft.answers||{},sale=draft.form_type==='sale',proposal=draft.form_type==='proposal';
    var title=sale?'PROPERTY SALE ENQUIRY':proposal?'TAILORED PROPERTY PROPOSAL':'PROPERTY MANAGEMENT ENQUIRY';
    var lines=['Hello Britsmaid team,','',title,sale?'I would like your help selling my property. Please review the details below.':'I would like a tailored proposal for managing my property. Here are my details.'];
    var used={};
    function section(title,keys){var rows=[];keys.forEach(function(key){used[key]=true;var value=answers[key];if(Array.isArray(value))value=value.map(function(x){return amenities[x]||x;}).join(', ');if(clean(value))rows.push((labels[key]||key.replace(/_/g,' '))+': '+clean(value));});if(rows.length)lines.push('',title,...rows);}
    section('MY CONTACT DETAILS',['owner_name','phone','email','contact_method','contact_time']);
    section('PROPERTY DETAILS',['location','property_type','bedrooms','furnished','current_status','land_cents','built_up_sqft','amenities','amenities_notes','size','size_unit']);
    section(sale?'SALE DETAILS':'MY REQUIREMENTS',['main_goal','description','listing_url','ready_date','proposal_notes','expected_price','title_status','reason','timeline','listed_elsewhere','open_to_interim_management']);
    section('OTHER DETAILS',Object.keys(answers).filter(function(key){return !used[key]&&!['website_url','consent','csrf','csrf_token'].includes(key);}));
    var estimate=draft.calculator&&draft.calculator.estimate;
    if(estimate&&Number.isFinite(Number(estimate.low))&&Number.isFinite(Number(estimate.high)))lines.push('','CALCULATOR ESTIMATE','Illustrative monthly booking revenue: INR '+money(estimate.low)+'–'+money(estimate.high),'Please assess the property and confirm a realistic projection in my proposal.');
    if(draft.reference)lines.push('','Enquiry reference: '+clean(draft.reference).replace(/^LEAD-/,'ENQ-'));
    lines.push('','Please let me know the next steps and a convenient time to discuss. Thank you.');
    return lines.join('\n');
  }
  function href(channel,message,subject){var contact=window.BritsmaidContact||{};return channel==='email'?'mailto:'+(contact.email||'contact@britsmaid.in')+'?subject='+encodeURIComponent(subject||'Britsmaid enquiry')+'&body='+encodeURIComponent(message):'https://wa.me/'+(contact.whatsapp||'919495392697')+'?text='+encodeURIComponent(message);}
  function reserve(channel){
    var popup=channel==='whatsapp'&&typeof window.open==='function'?window.open('about:blank','_blank'):null;
    if(popup)popup.opener=null;
    return {send:function(url){if(popup&&!popup.closed)popup.location.replace(url);else{var link=document.createElement('a');link.href=url;if(channel==='whatsapp'){link.target='_blank';link.rel='noopener noreferrer';}document.body.appendChild(link);link.click();link.remove();}},cancel:function(){if(popup&&!popup.closed)popup.close();}};
  }
  window.BritsmaidMessages={property:property,href:href,reserve:reserve};
  document.addEventListener('DOMContentLoaded',function(){
    var canonical=document.querySelector('link[rel="canonical"]'),pageUrl=canonical?canonical.href:location.origin+location.pathname;
    function general(){
      var form=document.querySelector('.lead-form');
      if(form&&(form.elements.owner_name.value.trim()||form.elements.location.value.trim())){var d=new FormData(form),answers=Object.fromEntries(d.entries());answers.amenities=d.getAll('amenities');return property({form_type:form.dataset.formType,answers:answers});}
      var booking=document.querySelector('.booking-enquiry');if(booking&&window.BritsmaidBooking)return window.BritsmaidBooking.message(booking);
      return ['Hello Britsmaid team,','I would like to speak with you about '+(document.title.split('|')[0].trim()||'your services')+'.','', 'Website page: '+pageUrl,'','Please let me know how you can help and the next steps. Thank you.'].join('\n');
    }
    document.querySelectorAll('a[href^="https://wa.me/"],a[href^="mailto:"]').forEach(function(link){
      var original=link.getAttribute('href'),channel=original.startsWith('mailto:')?'email':'whatsapp';
      if(/[?&](?:text|body)=/.test(original)||link.hasAttribute('data-property-whatsapp'))return;
      function update(){link.href=href(channel,general(),'Enquiry — '+document.title.split('|')[0].trim());}
      update();link.addEventListener('click',update);
    });
  });
})();
