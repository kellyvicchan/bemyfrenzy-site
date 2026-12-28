/* Sends one listing to the address a visitor typed. Needs RESEND_API_KEY in Vercel and bemyfrenzy.com verified in Resend.
   The listing text comes from api/_listings.json (written by scripts/build_jobs.py), never from the visitor */
const LISTINGS = require('./_listings.json');
const FROM = 'BeMyFrenzy <listings@bemyfrenzy.com>';
const SITE = 'https://bemyfrenzy.com';
const HOUR = 3600e3, PER_IP = 5, PER_EMAIL = 5;
const seen = new Map();
function over(key, max) {
  const now = Date.now(), a = (seen.get(key) || []).filter((t) => now - t < HOUR);
  if (a.length >= max) return true;
  a.push(now); seen.set(key, a);
  if (seen.size > 5000) seen.clear();
  return false;
}
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function compose(l, url) {
  const facts = [['Pay', l.pay], ['Where', l.where], ['Apply by', l.by]].filter((f) => f[1]);
  const text = [l.title, l.org, '', ...facts.map((f) => f[0] + '  ' + f[1]), '', 'See the listing and apply', url,
    ...(l.tips.length ? ['', 'What to highlight', ...l.tips.map((t) => '* ' + t)] : []),
    '', 'You asked for this on bemyfrenzy.com. It is a one time email and you were not added to a list by asking for it'].join('\n');
  const html = `<div style="font-family:Arial,sans-serif;color:#1A0A12;max-width:560px;margin:0 auto;padding:24px;font-size:16px;line-height:1.5">
<p style="margin:0 0 18px;font-size:24px;font-weight:bold;color:#FF2A78">be my frenzy?</p>
<h1 style="margin:0;font-size:24px;line-height:1.25">${esc(l.title)}</h1><p style="margin:4px 0 16px">${esc(l.org)}</p>
${facts.map((f) => `<p style="margin:0 0 8px"><strong style="color:#D8125C">${f[0]}</strong><br>${esc(f[1])}</p>`).join('')}
<p style="margin:22px 0"><a href="${url}" style="background:#FF2A78;color:#fff;padding:13px 20px;border-radius:4px;text-decoration:none;font-weight:bold">See the listing and apply</a></p>
${l.tips.length ? `<p style="margin:0 0 6px"><strong>What to highlight</strong></p><ul style="margin:0 0 18px;padding-left:20px">${l.tips.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}
<p style="margin:26px 0 0;font-size:13px;color:#5A4650">You asked for this on bemyfrenzy.com. It is a one time email and you were not added to a list by asking for it</p></div>`;
  return { subject: `${l.title} at ${l.org}`.slice(0, 150), text, html };
}
module.exports = async (req, res) => {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'POST') return res.status(405).json({ error: 'method' });
  const origin = req.headers.origin;
  let same = false;
  try { same = new URL(origin).host === (req.headers['x-forwarded-host'] || req.headers.host); } catch (e) {}
  if (!same) return res.status(403).json({ error: 'origin' });
  let b = req.body;
  try { if (typeof b === 'string') b = JSON.parse(b); } catch (e) { b = null; }
  if (!b || typeof b !== 'object') return res.status(400).json({ error: 'body' });
  if (b.website) return res.status(200).json({ ok: true });
  const email = String(b.email || '').trim();
  if (email.length > 254 || !/^[^\s@<>,;"]+@[^\s@<>,;"]+\.[^\s@<>,;"]+$/.test(email)) return res.status(400).json({ error: 'email' });
  const path = String(b.path || '');
  if (!Object.prototype.hasOwnProperty.call(LISTINGS, path)) return res.status(404).json({ error: 'listing' });
  if (!process.env.RESEND_API_KEY) return res.status(503).json({ error: 'off' });
  const ip = String(req.headers['x-real-ip'] || req.headers['x-forwarded-for'] || '').split(',')[0].trim();
  if (over('i' + ip, PER_IP) || over('e' + email.toLowerCase(), PER_EMAIL)) return res.status(429).json({ error: 'limit' });
  try {
    const r = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + process.env.RESEND_API_KEY, 'Content-Type': 'application/json' },
      body: JSON.stringify({ from: FROM, to: [email], reply_to: 'bemyfrenzy@gmail.com', ...compose(LISTINGS[path], SITE + path) }),
    });
    if (!r.ok) { console.error('resend', r.status, (await r.text()).slice(0, 300)); return res.status(502).json({ error: 'send' }); }
    return res.status(200).json({ ok: true });
  } catch (e) { console.error('resend', e.message); return res.status(502).json({ error: 'send' }); }
};
module.exports.compose = compose;
