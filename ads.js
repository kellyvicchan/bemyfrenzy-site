/* Google AdSense for bemyfrenzy.com
   Ads stay off until CLIENT is filled in. Fill in the slot IDs from AdSense
   (Ads > By ad unit) to turn each spot on. Auto ads should stay OFF in AdSense. */
(function () {
  var CLIENT = '';            // ca-pub-XXXXXXXXXXXXXXXX
  var SLOTS = {
    home:  { slot: '', format: 'auto' },                       // display unit, homepage
    board: { slot: '', format: 'fluid', layoutKey: '' }        // in-feed unit, Frenzy Board
  };
  var BOARD_AFTER = 10;       // show the board ad after this many visible listings

  if (!CLIENT) return;
  var spots = [].slice.call(document.querySelectorAll('.ad-slot[data-slot]'));
  var live = spots.filter(function (el) { var c = SLOTS[el.dataset.slot]; return c && c.slot; });
  if (!live.length) return;

  var s = document.createElement('script');
  s.async = true;
  s.crossOrigin = 'anonymous';
  s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + CLIENT;
  document.head.appendChild(s);

  live.forEach(function (el) {
    var c = SLOTS[el.dataset.slot];
    var ins = document.createElement('ins');
    ins.className = 'adsbygoogle';
    ins.style.display = 'block';
    ins.setAttribute('data-ad-client', CLIENT);
    ins.setAttribute('data-ad-slot', c.slot);
    ins.setAttribute('data-ad-format', c.format);
    if (c.layoutKey) ins.setAttribute('data-ad-layout-key', c.layoutKey);
    if (c.format === 'auto') ins.setAttribute('data-full-width-responsive', 'true');
    (el.querySelector('.ad-box') || el).appendChild(ins);
    el.classList.add('ad-on');
    try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {}
  });

  /* Keep the board ad after the Nth visible listing as filters change */
  var feed = document.querySelector('.ad-slot.ad-on[data-slot="board"]');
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
