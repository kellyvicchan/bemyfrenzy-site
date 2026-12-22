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
  var BOARD_AFTER = 10;       // show the board ad after this many visible listings
  /* Banners are short and wide, never tall: 728x90 on computers, 468x60 on tablets, 320x50 on phones */
  var CSS = '.ad-slot{display:none}.ad-slot.ad-on{display:block}.ad-slot[hidden]{display:none}' +
    '.ad-box{text-align:center;overflow:hidden}.ad-slot:not(.ad-feed) .ad-lab{text-align:center}' +
    'ins.fz-banner{display:inline-block;width:320px;height:50px}' +
    '@media(min-width:520px){ins.fz-banner{width:468px;height:60px}}' +
    '@media(min-width:800px){ins.fz-banner{width:728px;height:90px}}';

  if (!CLIENT) return;
  var spots = [].slice.call(document.querySelectorAll('.ad-slot[data-slot]'));
  var live = spots.filter(function (el) { var c = SLOTS[el.dataset.slot]; return c && c.slot; });
  if (!live.length) return;

  var st = document.createElement('style');
  st.textContent = CSS;
  document.head.appendChild(st);

  var s = document.createElement('script');
  s.async = true;
  s.crossOrigin = 'anonymous';
  s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + CLIENT;
  s.onerror = function () { live.forEach(function (el) { el.classList.remove('ad-on'); }); };  // ad blocker or network error
  document.head.appendChild(s);

  /* Hide a spot (label included) when Google has no ad for it, or never answers */
  function watch(el, ins) {
    function check() {
      var st = ins.getAttribute('data-ad-status');
      if (st === 'unfilled') el.classList.remove('ad-on');
      return !!st;
    }
    new MutationObserver(check).observe(ins, { attributes: true, attributeFilter: ['data-ad-status'] });
    setTimeout(function () { if (!check() && !ins.querySelector('iframe')) el.classList.remove('ad-on'); }, 10000);
  }

  live.forEach(function (el) {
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
    watch(el, ins);
    try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {}
  });

  /* Keep the board ad after the Nth visible listing as filters change */
  var feed = document.querySelector('.ad-slot[data-slot="board"]');
  if (!feed || !feed.querySelector('ins.adsbygoogle')) return;
  var list = feed && feed.parentNode;
  if (!list) return;
  function place() {
    var rows = [].slice.call(list.querySelectorAll('.row')).filter(function (r) { return r.style.display !== 'none'; });
    var anchor = rows[BOARD_AFTER - 1];
    feed.hidden = !anchor || rows.length <= BOARD_AFTER;
    if (anchor && anchor.nextSibling !== feed) list.insertBefore(feed, anchor.nextSibling);
  }
  new MutationObserver(function () { requestAnimationFrame(place); })
    .observe(list, { subtree: true, attributes: true, attributeFilter: ['style'] });
  place();
})();
