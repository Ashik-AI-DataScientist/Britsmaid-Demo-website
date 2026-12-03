// Shared by direct WhatsApp links, static previews and saved booking enquiries.
window.BritsmaidBooking = {
  message: function (form, reference) {
    var d = new FormData(form);
    var clean = function (key) { return String(d.get(key) || '').trim(); };
    return ['Hello Britsmaid team,', 'I would like to book a stay. Please review my enquiry below.', '', 'BOOKING DETAILS',
      'Property: ' + form.dataset.property,
      'Check-in: ' + (clean('check_in') || 'Please help me choose dates'),
      'Check-out: ' + (clean('check_out') || 'To be discussed'),
      'Guests: ' + (clean('guests') || 'To be discussed'),
      '', 'MY CONTACT DETAILS',
      'Name: ' + (clean('guest_name') || 'Not provided'),
      'Phone: ' + (clean('phone') || 'Not provided'),
      'Email: ' + (clean('email') || 'Not provided'),
      '', 'SPECIAL REQUESTS', 'Notes: ' + (clean('notes') || 'None'),
      ...(reference ? ['Reference: ' + reference] : []),
      ...(form.dataset.propertyUrl ? ['Property page: ' + form.dataset.propertyUrl] : []),
      '', 'Please confirm availability, the total price and booking terms. Thank you.'].join('\n');
  },
  href: function (channel, message, property) {
    var contact = window.BritsmaidContact || {};
    return channel === 'email' ? 'mailto:' + (contact.email || 'contact@britsmaid.in') + '?subject=' + encodeURIComponent('Booking enquiry — ' + property) + '&body=' + encodeURIComponent(message) : 'https://wa.me/' + (contact.whatsapp || '919495392697') + '?text=' + encodeURIComponent(message);
  },
  links: function (container, form, reference, channel, preparedMessage) {
    container.replaceChildren();
    var message = preparedMessage || window.BritsmaidBooking.message(form);
    if (reference) message += '\nReference: ' + reference;
    [channel, channel === 'email' ? 'whatsapp' : 'email'].forEach(function (kind) {
      var a = document.createElement('a');
      a.className = kind === channel ? 'btn-primary' : 'btn-secondary';
      a.textContent = kind === 'email' ? 'Continue in your email app ↗' : 'Continue in WhatsApp ↗';
      a.href = window.BritsmaidBooking.href(kind, message, form.dataset.property);
      if (kind === 'whatsapp') { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
      container.append(a);
    });
    container.hidden = false;
  }
};

document.addEventListener('DOMContentLoaded', function () {
  var form = document.querySelector('.booking-enquiry');
  if (form) {
    function updateDirectLinks() {
      var href = window.BritsmaidBooking.href('whatsapp', window.BritsmaidBooking.message(form), form.dataset.property);
      document.querySelectorAll('[data-property-whatsapp]').forEach(function (a) { a.href = href; });
    }
    form.addEventListener('input', updateDirectLinks);
    updateDirectLinks();
  }
  if (form && form.dataset.managedBooking !== 'true') {
    var checkIn = form.elements.check_in, checkOut = form.elements.check_out;
    var now = new Date();
    var today = now.getFullYear() + '-' + String(now.getMonth()+1).padStart(2,'0') + '-' + String(now.getDate()).padStart(2,'0');
    checkIn.min = today; checkOut.min = today;
    function validateDates() {
      checkOut.setCustomValidity('');
      form.elements.guest_name.setCustomValidity(form.elements.guest_name.value.trim() ? '' : 'Enter your name.');
      form.elements.phone.setCustomValidity('');
      if (!form.elements.phone.value.trim() && !form.elements.email.value.trim()) form.elements.phone.setCustomValidity('Please provide a mobile number or email address.');
      if (checkIn.value) {
        var next = new Date(checkIn.value + 'T12:00:00'); next.setDate(next.getDate()+1);
        checkOut.min = next.getFullYear() + '-' + String(next.getMonth()+1).padStart(2,'0') + '-' + String(next.getDate()).padStart(2,'0');
      } else checkOut.min = today;
      if (checkIn.value && checkOut.value && checkOut.value <= checkIn.value) checkOut.setCustomValidity('Check-out must be after check-in.');
    }
    form.addEventListener('input', function () { validateDates(); form.querySelector('.booking-status').textContent = ''; });
    form.querySelectorAll('[type="submit"]').forEach(function (button) { button.addEventListener('click', validateDates); });
    form.addEventListener('submit', function (event) {
      event.preventDefault(); validateDates(); if (!form.reportValidity()) return;
      var data = new FormData(form);
      var message = window.BritsmaidBooking.message(form);
      var channel = event.submitter && event.submitter.value === 'email' ? 'email' : 'whatsapp';
      var href = window.BritsmaidBooking.href(channel, message, form.dataset.property);
      form.dispatchEvent(new CustomEvent('booking:prepared', {detail:{channel:channel,href:href,message:message}}));
      var link = document.createElement('a'); link.href = href;
      if (channel === 'whatsapp') { link.target = '_blank'; link.rel = 'noopener noreferrer'; }
      document.body.appendChild(link); link.click(); link.remove();
      form.querySelector('.booking-status').textContent = 'Your enquiry message is prepared. Press Send in ' + (channel === 'email' ? 'your email app' : 'WhatsApp') + ' to deliver it. Your reservation is not confirmed yet.';
    });
  }
  var gallery = document.querySelector('.property-gallery'), dialog = document.querySelector('.photo-viewer');
  var toggle = document.querySelector('.gallery-toggle');
  if (gallery && toggle) toggle.addEventListener('click', function () {
    var expanded = gallery.classList.toggle('gallery-expanded');
    toggle.setAttribute('aria-expanded', String(expanded));
    toggle.textContent = expanded ? 'Show fewer photographs' : 'Show all ' + gallery.querySelectorAll('.photo-tile').length + ' photographs';
    if (!expanded) gallery.scrollIntoView({block:'start'});
  });
  if (gallery && dialog) {
    var buttons = Array.from(gallery.querySelectorAll('.photo-tile')), selected = 0, opener;
    function show(index) {
      selected = (index + buttons.length) % buttons.length;
      var source = buttons[selected].querySelector('img'), preview = dialog.querySelector('img');
      preview.src = source.src; preview.alt = source.alt;
      dialog.querySelector('.photo-counter').textContent = (selected+1) + ' / ' + buttons.length;
    }
    function close() { dialog.close(); document.body.classList.remove('viewer-open'); if (opener) opener.focus(); }
    buttons.forEach(function (button,index) { button.addEventListener('click', function () { opener = button; show(index); dialog.showModal(); document.body.classList.add('viewer-open'); }); });
    dialog.querySelector('.photo-close').addEventListener('click',close);
    dialog.querySelector('.photo-prev').addEventListener('click',function () {show(selected-1);});
    dialog.querySelector('.photo-next').addEventListener('click',function () {show(selected+1);});
    dialog.addEventListener('cancel',function (event) {event.preventDefault();close();});
    dialog.addEventListener('keydown',function (event) {if(event.key==='ArrowRight'){event.preventDefault();show(selected+1);}if(event.key==='ArrowLeft'){event.preventDefault();show(selected-1);}});
    dialog.addEventListener('click',function (event) {if(event.target===dialog)close();});
  }
});
