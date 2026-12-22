/* Google AdSense for bemyfrenzy.com
   Ads stay off until CLIENT is filled in. Fill in the slot IDs from AdSense
   (Ads > By ad unit) to turn each spot on. Auto ads should stay OFF in AdSense. */
(function () {
  var CLIENT = 'ca-pub-9644831272799400';
  var SLOTS = {
    home:  { slot: '4328349430', format: 'banner' },                                // "Homepage banner" display unit
    guide: { slot: '7126912323', format: 'banner' },                                // "Guides banner" display unit
    page:  { slot: '8875108269', format: 'banner' },                                // "Job pages" display unit (/jobs and /listings pages)
    board: { slot: '3610164135', format: 'fluid', layoutKey: '-hc-3+1f-3d+2z' }     // "Frenzy Board in-feed" unit, text only
  };
  var BOARD_AFTER = 10;       // first board ad after this many visible listings
  var BOARD_EVERY = 15;       // then another one every 15 listings
  var BOARD_MAX = 5;          // at most this many board ads
  /* Banners are short and wide, never tall: 728x90 on computers, 468x60 on tablets, 320x50 on phones */
  var CSS = '.ad-slot{display:none}.ad-slot.ad-on{display:block}.ad-slot[hidden]{display:none}' +
    '.ad-box{text-align:center;overflow:hidden}.ad-slot:not(.ad-feed) .ad-lab{text-align:center}' +
    'ins.fz-banner{display:inline-block;width:320px;height:50px}' +
    '@media(min-width:520px){ins.fz-banner{width:468px;height:60px}}' +
    '@media(min-width:800px){ins.fz-banner{width:728px;height:90px}}';

  if (!CLIENT) return;
  var spots = [].slice.call(document.querySelectorAll('.ad-slot[data-slot]'))
    .filter(function (el) { var c = SLOTS[el.dataset.slot]; return c && c.slot; });
  if (!spots.length) return;

  var st = document.createElement('style');
  st.textContent = CSS;
  document.head.appendChild(st);

  var filled = [];            // every spot that has an ad request
  var blocked = false;
  var s = document.createElement('script');
  s.async = true;
  s.crossOrigin = 'anonymous';
  s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + CLIENT;
  s.onerror = function () { blocked = true; filled.forEach(function (el) { el.classList.remove('ad-on'); }); };  // ad blocker or network error
  document.head.appendChild(s);

  /* Hide a spot (label included) when Google has no ad for it, or never answers */
  function watch(el, ins) {
    function check() {
      var v = ins.getAttribute('data-ad-status');
      if (v === 'unfilled') el.classList.remove('ad-on');
      return !!v;
    }
    new MutationObserver(check).observe(ins, { attributes: true, attributeFilter: ['data-ad-status'] });
    setTimeout(function () { if (!check() && !ins.querySelector('iframe')) el.classList.remove('ad-on'); }, 10000);
  }

  /* Put one ad request into a spot. The spot must be on the page and visible first */
  function fill(el) {
    if (blocked || el.dataset.filled) return;
    el.dataset.filled = '1';
    var c = SLOTS[el.dataset.slot];
    var ins = document.createElement('ins');
    ins.setAttribute('data-ad-client', CLIENT);
    ins.setAttribute('data-ad-slot', c.slot);
    if (c.format === 'banner') {
      ins.className = 'adsbygoogle fz-banner';            // fixed short size from CSS, so Google cannot serve a tall ad
    } else {
      ins.className = 'adsbygoogle';
      ins.style.display = 'block';
      ins.setAttribute('data-ad-format', c.format);
      if (c.layoutKey) ins.setAttribute('data-ad-layout-key', c.layoutKey);
    }
    (el.querySelector('.ad-box') || el).appendChild(ins);
    el.classList.add('ad-on');
    filled.push(el);
    watch(el, ins);
    try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {}
  }

  spots.forEach(function (el) { if (el.dataset.slot !== 'board') fill(el); });

  /* Frenzy Board: an ad after the 10th visible listing, then every 15 listings (up to 5).
     They move with the filters and hide when there are not enough listings below them */
  var tpl = spots.filter(function (el) { return el.dataset.slot === 'board'; })[0];
  var list = tpl && tpl.parentNode;
  if (!list) return;
  var feeds = [tpl];
  function place() {
    var rows = [].slice.call(list.querySelectorAll('.row')).filter(function (r) { return r.style.display !== 'none'; });
    for (var k = 0; k < BOARD_MAX; k++) {
      var at = BOARD_AFTER + k * BOARD_EVERY;
      var feed = feeds[k];
      if (rows.length <= at) { if (feed) feed.hidden = true; continue; }
      if (!feed) {
        feed = tpl.cloneNode(false);
        feed.removeAttribute('data-filled');
        feed.className = 'ad-slot ad-feed';
        feed.innerHTML = '<p class="ad-lab">Advertisement</p><div class="ad-box"></div>';
        feeds[k] = feed;
      }
      var anchor = rows[at - 1];
      if (anchor.nextSibling !== feed) list.insertBefore(feed, anchor.nextSibling);
      feed.hidden = false;
      fill(feed);
    }
  }
  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; place(); });
  }).observe(list, { subtree: true, attributes: true, attributeFilter: ['style'] });
  /* Wait for the board's own script to apply filters and "show more" before placing */
  function start() { requestAnimationFrame(place); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
