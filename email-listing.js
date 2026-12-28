/* Email me this listing. Set ON to true once RESEND_API_KEY is in Vercel and bemyfrenzy.com is verified in Resend.
   Until then the form shows on the test site only */
(function () {
  var ON = false;
  var f = document.getElementById('mail-me');
  if (!f || (!ON && !/-git-preview-|^localhost$/.test(location.hostname))) return;
  f.hidden = false;
  var m = f.querySelector('.mm-msg'), i = f.querySelector('#mm-email'), b = f.querySelector('button'), w = f.querySelector('[name=weekly]');
  var SAY = { off: 'Listing emails are not switched on yet', limit: 'That is a lot of emails in one hour. Try again later', email: 'Add a full email address, like you@gmail.com' };
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var v = i.value.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) { m.textContent = SAY.email; i.focus(); return; }
    b.disabled = true; b.textContent = 'Sending'; m.textContent = '';
    fetch('/api/email-listing', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: v, path: location.pathname.replace(/\.html$/, '').replace(/\/$/, ''), website: f.querySelector('.mm-hp').value }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw j.error || 'send'; }); })
      .then(function () {
        var weekly = w.checked;
        if (weekly) {
          var d = new URLSearchParams({ email: v, first_url: location.href, current_url: location.href, source: 'email-listing' });
          fetch('https://bemyfrenzy.substack.com/api/v1/free?nojs=true', { method: 'POST', mode: 'no-cors', body: d }).catch(function () {});
        }
        f.classList.add('done');
        m.textContent = 'Sent. Check your inbox, and spam if it is not there in a few minutes' + (weekly ? '. You will also get the weekly email' : '');
        try { window.va && window.va('event', { name: 'Listing emailed', data: { weekly: weekly ? 'yes' : 'no' } }); } catch (x) {}
      })
      .catch(function (x) { b.disabled = false; b.textContent = 'Send it'; m.textContent = SAY[x] || 'That did not go through. Try again in a minute'; });
  });
})();
