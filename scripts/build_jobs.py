#!/usr/bin/env python3
"""Build one page per listing on the Frenzy Board.

Run from the repo root after every edit to opportunities.html:
    python3 scripts/build_jobs.py

What it does
- Reads the rows on opportunities.html and finds each row's entry in jobs/data.json.
- Paid rows (data-paid="1") get jobs/<slug>.html with Google JobPosting markup.
  Every other row (volunteer roles, auditions, creator calls, vendor tables) gets
  listings/<slug>.html with the deadline, what it is, requirements and things to
  keep in mind, and no job markup.
- On the board, a row with a page links to it (the organizer link moves to
  data-apply and becomes the page's Apply button). Rows without a page keep
  linking straight to the organizer, and the build lists them so they get an entry.
- /jobs and /listings redirect to the board (vercel.json), so there is one list.
- Deletes pages whose row is gone, whose deadline has passed, or whose event
  date (until) has passed, so nothing expired stays live.
- Keeps the /jobs/<slug> and /listings/<slug> URLs in sitemap.xml in step.

Pass --check to only report what would change and exit 1 if files are stale.
"""
import datetime as dt
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://bemyfrenzy.com"
UTM = "utm_source=bemyfrenzy&utm_medium=referral&utm_campaign=opportunities"
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
TYPE_TEXT = {"FULL_TIME": "Full time", "PART_TIME": "Part time", "TEMPORARY": "Temporary",
             "INTERN": "Internship", "CONTRACTOR": "Contract"}
COUNTRY = {"US": "United States", "DE": "Germany", "GB": "United Kingdom", "CA": "Canada",
           "KR": "South Korea", "JP": "Japan", "CN": "China", "IN": "India", "ID": "Indonesia", "MY": "Malaysia"}
CURRENCY = {"DE": "EUR", "JP": "JPY"}
EXPAT_CLASS = {"Open to expats": "x-open", "Expat possible": "x-maybe", "Local language required": "x-local",
               "Work authorization needed": "x-auth", "Not stated": "x-none"}
ORG_REF = {"@id": SITE + "/#org"}
LINK_START, LINK_END = "<!--jobs-link-->", "<!--/jobs-link-->"


def esc(s):
    return html.escape(s, quote=True)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def board_rows(src):
    rows = []
    pat = re.compile(r'<a class="row" href="([^"]+)"([^>]*)>(.*?)</a>', re.S)
    for href, attrs, body in pat.findall(src):
        apply = re.search(r'data-apply="([^"]+)"', attrs)
        if apply:
            href = apply.group(1)
        lane = re.search(r'data-lane="([^"]+)"', attrs)
        paid = re.search(r'data-paid="(\d)"', attrs)
        title = re.search(r"<b>(.*?)</b>", body, re.S)
        by = re.search(r'<span class="r-by[^"]*">([^<]*)</span>', body)
        title = re.sub(r"<i[^>]*>.*?</i>", "", title.group(1) if title else "").strip()
        rows.append({
            "href": html.unescape(href),
            "base": strip_utm(html.unescape(href)),
            "lane": lane.group(1) if lane else "",
            "paid": paid.group(1) if paid else "0",
            "title": html.unescape(title),
            "by": by.group(1).strip() if by else "Rolling",
        })
    return rows


def strip_utm(href):
    base, _, query = href.partition("?")
    keep = [q for q in query.split("&") if q and not q.startswith("utm_")]
    return base + ("?" + "&".join(keep) if keep else "")


def find_entry(row, jobs):
    cands = [(k, v) for k, v in jobs.items() if k.split("#")[0] == row["base"]]
    if len(cands) == 1:
        return cands[0][1]
    for _, v in cands:
        if v.get("rowTitle", v["title"]).lower() == row["title"].lower():
            return v
    return None


def deadline(by, posted):
    m = re.match(r"By ([A-Z][a-z]{2}) (\d{1,2})$", by)
    if not m:
        return None
    month, day = MONTHS[m.group(1)], int(m.group(2))
    year = posted.year
    d = dt.date(year, month, day)
    if d < posted:
        d = dt.date(year + 1, month, day)
    return d


def apply_url(href):
    if "utm_source=" in href or href.startswith("mailto:"):
        return href
    return href + ("&" if "?" in href else "?") + UTM


def fmt_date(d):
    return d.strftime("%b ") + str(d.day) + d.strftime(", %Y")


def place_text(job):
    parts = []
    for loc in job["locations"]:
        region = loc["region"] if loc["country"] in ("US", "CA") else COUNTRY.get(loc["country"], loc["country"])
        parts.append(f'{loc["city"]}, {region}' if loc.get("city") else region)
    return " and ".join(parts)


def json_ld(job, url, valid):
    desc = "<p>" + esc(job["summary"]) + "</p>"
    if job["duties"]:
        desc += "<p>What you would do</p><ul>" + "".join(f"<li>{esc(d)}</li>" for d in job["duties"]) + "</ul>"
    if job["requirements"]:
        desc += "<p>What they look for</p><ul>" + "".join(f"<li>{esc(r)}</li>" for r in job["requirements"]) + "</ul>"
    if job["notes"]:
        desc += "<ul>" + "".join(f"<li>{esc(n)}</li>" for n in job["notes"]) + "</ul>"
    org = {"@type": "Organization", "name": job["org"]}
    if job.get("orgUrl"):
        org["sameAs"] = job["orgUrl"]
    posting = {
        "@type": "JobPosting",
        "@id": url + "#job",
        "title": job["title"],
        "description": desc,
        "datePosted": job["datePosted"],
        "hiringOrganization": org,
        "jobLocation": [{
            "@type": "Place",
            **({"name": loc["place"]} if loc.get("place") else {}),
            "address": {"@type": "PostalAddress",
                        **({"addressLocality": loc["city"]} if loc.get("city") else {}),
                        **({"addressRegion": loc["region"]} if loc.get("region") else {}),
                        "addressCountry": loc["country"]},
        } for loc in job["locations"]],
        "directApply": False,
        "url": url,
    }
    if job.get("visaLd"):
        posting["eligibilityToWorkRequirement"] = job["visaLd"]
    if valid:
        posting["validThrough"] = valid.isoformat() + "T23:59:59"
    if job["employmentType"]:
        posting["employmentType"] = job["employmentType"] if len(job["employmentType"]) > 1 else job["employmentType"][0]
    pay = job.get("pay")
    if pay:
        cur = CURRENCY.get(job["locations"][0]["country"], "USD")
        value = {"@type": "QuantitativeValue", "unitText": pay["unit"]}
        if pay.get("max") and pay["max"] != pay["min"]:
            value["minValue"], value["maxValue"] = pay["min"], pay["max"]
        elif pay.get("max"):
            value["value"] = pay["min"]
        else:
            value["minValue"] = pay["min"]
        posting["baseSalary"] = {"@type": "MonetaryAmount", "currency": cur, "value": value}
    graph = [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "BeMyFrenzy", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "The Frenzy Board", "item": SITE + "/opportunities"},
            {"@type": "ListItem", "position": 3, "name": f'{job["title"]} at {job["org"]}', "item": url},
        ]},
        posting,
    ]
    return ('<script type="application/ld+json">'
            + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
            + "</script>")


def head(title, desc, url, og_type="website"):
    return "\n".join([
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{esc(desc)}">',
        f'<link rel="canonical" href="{url}">',
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:site_name" content="BeMyFrenzy">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(desc)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{SITE}/og.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:site" content="@bemyfrenzy">',
    ])


JOB_CSS = """<style>
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px 24px;margin:22px 0 6px;padding:18px 20px;background:#fff;border:2px solid #1A0A12;border-radius:14px;max-width:760px}
.facts div{font-size:15px;line-height:1.4;color:#3D2A33}
.facts b{display:block;font-size:12px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:#D8125C;margin-bottom:2px}
.apply{margin:22px 0 4px;display:flex;flex-wrap:wrap;gap:12px;align-items:center}
.apply .btn{color:#fff}
.mail-me{margin:18px 0 6px;max-width:560px}.mail-me[hidden]{display:none}.mail-me label{display:block;font-size:15px;font-weight:800;margin:0 0 7px}
.mm-row{display:flex;gap:8px}.mm-row input{font:inherit;font-size:16px;flex:1 1 auto;min-width:0;height:48px;padding:0 13px;border:2px solid #1A0A12;border-radius:4px;background:#fff;color:#1A0A12;box-sizing:border-box}
.mm-row button{font:inherit;font-weight:800;font-size:14px;height:48px;padding:0 18px;border:2px solid #1A0A12;border-radius:4px;background:#C9FF33;color:#1A0A12;cursor:pointer;white-space:nowrap}.mm-row button:disabled{opacity:.6}
.mail-me .mm-ck{display:flex;gap:9px;align-items:flex-start;font-size:14.5px;font-weight:500;margin:10px 0 0;cursor:pointer}.mm-ck input{width:18px;height:18px;margin:2px 0 0;accent-color:#FF2A78}
.mm-hp{position:absolute;left:-9999px}.mm-msg{margin:9px 0 0;font-size:15px;font-weight:700}.mm-msg:empty{display:none}.mail-me.done .mm-row,.mail-me.done .mm-ck{display:none}
.fine{font-size:14px;color:#5A4650;margin:10px 0 0}
{{XCSS}}.jl{list-style:none;padding:0;margin:0}
.jl li{padding:12px 0;border-bottom:1px solid #F6CFDC}
.jl a{font-size:17px;font-weight:800;color:#1A0A12;text-decoration:none}
.jl a:hover{color:#D8125C}
.jl span{display:block;font-size:14.5px;color:#5A4650;margin-top:2px}
</style>"""


EXPAT_CSS = """.facts .xl{display:inline-block;margin:2px 10px 0 0;padding:4px 10px;border-radius:4px;border:1.5px solid #1A0A12;font-size:14px;font-weight:800;color:#1A0A12;background:#fff}
.facts .x-open{background:#1A0A12;color:#C9FF33}.facts .x-maybe{background:#F1FFC9}.facts .x-local,.facts .x-auth{background:#FFE1EB;border-color:#D8125C;color:#A60C45}.facts .x-none{border-color:#B9A6AF;color:#5A4650}
.facts .xc{font-size:13.5px;color:#5A4650}
"""


def visa_fact(job):
    """Visa and citizenship line from the organizer's own page, full width under the other facts"""
    if not job.get("visa"):
        return ""
    return f'<div data-fact="visa" style="grid-column:1/-1"><b>Visa and citizenship</b>{esc(job["visa"])}</div>'


def highlight_block(job, heading):
    """BeMyFrenzy tips for this listing plus links to the matching guides"""
    out = ""
    if job.get("highlight"):
        out += (f"<h2>{heading}</h2><ul>" + "".join(f"<li>{esc(t)}</li>" for t in job["highlight"])
                + "</ul><p>These are tips from BeMyFrenzy, so use only what is true for you</p>")
    if job.get("guides"):
        links = []
        for slug in job["guides"]:
            name = re.search(r"<h1>(.*?)</h1>", read(f"guides/{slug}.html"), re.S).group(1)
            links.append(f'<li><a href="/guides/{slug}">{name}</a></li>')
        out += "<h2>Guides that can help</h2><ul>" + "".join(links) + "</ul>"
    return out


# Email me this listing. Stays hidden on the live site until /email-listing.js has ON = true
EMAIL_BLOCK = """<form class="mail-me" id="mail-me" hidden novalidate>
        <label for="mm-email">Email me this listing</label>
        <div class="mm-row"><input type="email" id="mm-email" name="email" required autocomplete="email" placeholder="Your email"><button type="submit">Send it</button></div>
        <label class="mm-ck"><input type="checkbox" name="weekly"><span>Also send me new Kpop listings, one email a week at most</span></label>
        <input class="mm-hp" type="text" name="website" tabindex="-1" autocomplete="off" aria-hidden="true">
        <p class="mm-msg" role="status" aria-live="polite"></p>
      </form><script src="/email-listing.js" defer></script>"""


REPEATED = set()  # (title, org) pairs listed in more than one city


def city_tag(job):
    if (job["title"], job["org"]) in REPEATED and job.get("locations") and job["locations"][0].get("city"):
        return " in " + job["locations"][0]["city"]
    return ""


def expat_facts(job):
    """Expat label and the wording it rests on, for listings outside the U.S. Entries without an expat block show nothing"""
    x = job.get("expat")
    if not x:
        return ""
    label = "Not stated in the posting" if x["label"] == "Not stated" else x["label"]
    out = (f'<div data-fact="expat" style="grid-column:1/-1"><b>Expat label</b>'
           f'<span class="xl {EXPAT_CLASS[x["label"]]}">{esc(label)}</span></div>')
    for name, key in (("Posting language", "posting"), ("Local language", "local"), ("English", "english"),
                      ("Remote or relocation", "support")):
        out += f"<div><b>{name}</b>{esc(x[key])}</div>"
    return out + (f'<div style="grid-column:1/-1" class="xc">Taken from the wording of the posting, checked {esc(x["checked"])}. '
                  'Confirm visa details with the employer</div>')


def job_page(shell, job, row, url, valid):
    title_full = f'{job["title"]} at {job["org"]}'
    place = place_text(job)
    desc = f'{job["title"]} at {job["org"]} in {place}. {job["payText"]}. Listed on the Frenzy Board by BeMyFrenzy'
    deadline_text = fmt_date(valid) if valid else "Rolling, apply soon"
    vf = ("\n        " + visa_fact(job)) if job.get("visa") else ""
    if job.get("expat"):
        vf += "\n        " + expat_facts(job)
    lists = ""
    if job["duties"]:
        lists += "<h2>What you would do</h2><ul>" + "".join(f"<li>{esc(d)}</li>" for d in job["duties"]) + "</ul>"
    if job["requirements"]:
        lists += "<h2>What they look for</h2><ul>" + "".join(f"<li>{esc(r)}</li>" for r in job["requirements"]) + "</ul>"
    if job["notes"]:
        lists += "<h2>Things to keep in mind</h2><ul>" + "".join(f"<li>{esc(n)}</li>" for n in job["notes"]) + "</ul>"
    lists += highlight_block(job, "Skills and experience to highlight")
    main = f"""<main style="flex: 1 0 auto">
    <header class="page-hd"><div class="w">
      <p class="crumb"><a href="/">BeMyFrenzy</a> · <a href="/opportunities">Frenzy Board</a></p>
      <h1>{esc(title_full)}</h1>
      <p class="lede">{esc(job["summary"])}</p>
      <div class="facts">
        <div><b>Pay</b>{esc(job["payText"])}</div>
        <div><b>Where</b>{esc(job["workplace"])}</div>
        <div><b>Type</b>{esc(job["typeText"])}</div>
        <div><b>Apply by</b>{esc(deadline_text)}</div>{vf}
      </div>
      <div class="apply"><a class="btn btn-pink" href="{esc(apply_url(row["href"]))}" rel="noopener">Apply on {esc(job.get("applyOn") or ("the " + job["org"] + " site"))}</a></div>
      {EMAIL_BLOCK}
      <p class="fine">BeMyFrenzy lists this role and does not hire for it. Details were checked on the employer's own page, which has the final word</p>
    </div></header>
    <article><div class="w"><div class="prose">
      {lists}
      <p class="more">Listed {esc(fmt_date(dt.date.fromisoformat(job["datePosted"])))}. <a href="/opportunities">Back to every opening on the Frenzy Board</a></p>
    </div></div></article>
  </main>"""
    return (shell.replace("{{HEAD}}", head(f"{title_full}{city_tag(job)} | BeMyFrenzy", desc, url))
                 .replace("{{LD}}", JOB_CSS.replace("{{XCSS}}", EXPAT_CSS if job.get("expat") else "") + "\n" + json_ld(job, url, valid))
                 .replace("{{MAIN}}", main))


LANE_NAME = {"work": "Jobs and internships", "create": "Creative calls", "vend": "Vendor tables"}


def listing_ld(job, url):
    graph = [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "BeMyFrenzy", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "The Frenzy Board", "item": SITE + "/opportunities"},
            {"@type": "ListItem", "position": 3, "name": f'{job["title"]} from {job["org"]}', "item": url},
        ]},
        {"@type": "WebPage", "@id": url, "url": url, "name": f'{job["title"]} from {job["org"]}',
         "description": job["summary"], "datePublished": job["datePosted"],
         "isPartOf": {"@id": SITE + "/#site"}, "publisher": ORG_REF},
    ]
    return ('<script type="application/ld+json">'
            + json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
            + "</script>")


def listing_page(shell, job, row, url, valid):
    title_full = f'{job["title"]} from {job["org"]}'
    if valid:
        deadline_text = fmt_date(valid)
    else:
        deadline_text = job.get("deadlineText", "Rolling, apply soon")
    desc = f'{job["title"]} from {job["org"]}, {job["where"]}. Apply by {deadline_text}. Listed on the Frenzy Board by BeMyFrenzy'
    facts = "".join(f"<div><b>{esc(k)}</b>{esc(v)}</div>" for k, v in job["facts"])
    facts += f"<div><b>Apply by</b>{esc(deadline_text)}</div>"
    facts += visa_fact(job)
    lists = ""
    if job["duties"]:
        lists += "<h2>What it is</h2><ul>" + "".join(f"<li>{esc(d)}</li>" for d in job["duties"]) + "</ul>"
    if job["requirements"]:
        lists += "<h2>Requirements</h2><ul>" + "".join(f"<li>{esc(r)}</li>" for r in job["requirements"]) + "</ul>"
    if job["notes"]:
        lists += "<h2>Things to keep in mind</h2><ul>" + "".join(f"<li>{esc(n)}</li>" for n in job["notes"]) + "</ul>"
    lists += highlight_block(job, "What to highlight in your application" if row["lane"] == "vend"
                             else "Skills and experience to highlight")
    go = "Apply on the organizer's page" if not row["href"].startswith("https://x.com") else "Open the post on X"
    main = f"""<main style="flex: 1 0 auto">
    <header class="page-hd"><div class="w">
      <p class="crumb"><a href="/">BeMyFrenzy</a> · <a href="/opportunities">Frenzy Board</a> · {esc(LANE_NAME.get(row["lane"], "Listings"))}</p>
      <h1>{esc(title_full)}</h1>
      <p class="lede">{esc(job["summary"])}</p>
      <div class="facts">{facts}</div>
      <div class="apply"><a class="btn btn-pink" href="{esc(apply_url(row["href"]))}" rel="noopener">{esc(go)}</a></div>
      {EMAIL_BLOCK}
      <p class="fine">BeMyFrenzy lists this and is not the organizer. Details were checked on the organizer's own page, which has the final word</p>
    </div></header>
    <article><div class="w"><div class="prose">
      {lists}
      <p class="more">Listed {esc(fmt_date(dt.date.fromisoformat(job["datePosted"])))}. <a href="/opportunities">Back to everything on the Frenzy Board</a></p>
    </div></div></article>
  </main>"""
    return (shell.replace("{{HEAD}}", head(f"{title_full} | BeMyFrenzy", desc, url))
                 .replace("{{LD}}", JOB_CSS.replace("{{XCSS}}", "") + "\n" + listing_ld(job, url))
                 .replace("{{MAIN}}", main))


def index_page(shell, built):
    url = SITE + "/jobs"
    title = "Paid Kpop jobs | BeMyFrenzy"
    desc = "Paid Kpop jobs and internships from the Frenzy Board, with pay, location and how to apply. Checked by BeMyFrenzy"
    items = "".join(
        f'<li><a href="/jobs/{j["slug"]}">{esc(j["title"])} at {esc(j["org"])}</a>'
        f'<span>{esc(place_text(j))} · {esc(j["payText"])}</span></li>' for j, _ in built)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "BeMyFrenzy", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "The Frenzy Board", "item": SITE + "/opportunities"},
            {"@type": "ListItem", "position": 3, "name": "Paid Kpop jobs", "item": url}]},
        {"@type": "CollectionPage", "@id": url, "url": url, "name": "Paid Kpop jobs",
         "isPartOf": {"@id": SITE + "/#site"}, "publisher": ORG_REF,
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(built), "itemListElement": [
             {"@type": "ListItem", "position": i + 1, "url": f'{SITE}/jobs/{j["slug"]}'}
             for i, (j, _) in enumerate(built)]}}]}
    main = f"""<main style="flex: 1 0 auto">
    <header class="page-hd"><div class="w">
      <p class="crumb"><a href="/">BeMyFrenzy</a> · <a href="/opportunities">Frenzy Board</a></p>
      <h1>Paid Kpop jobs</h1>
      <p class="lede">The paid jobs and internships on the Frenzy Board, each with pay, location and a link to apply on the employer's own site. Volunteer roles, creative calls and vendor tables are on the <a href="/opportunities">full board</a></p>
    </div></header>
    <article><div class="w"><div class="prose"><ul class="jl">{items}</ul></div></div></article>
  </main>"""
    return (shell.replace("{{HEAD}}", head(title, desc, url))
                 .replace("{{LD}}", JOB_CSS.replace("{{XCSS}}", "") + '\n<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>")
                 .replace("{{MAIN}}", main))


def update_board_rows(src, slug_for):
    """Point rows that have a job page at /jobs/<slug>; restore the rest to the employer link."""
    pat = re.compile(r'<a class="row" href="([^"]+)"([^>]*)>(.*?)</a>', re.S)

    def fix(m):
        href, attrs, body = m.group(1), m.group(2), m.group(3)
        am = re.search(r'\s*data-apply="([^"]+)"', attrs)
        employer = am.group(1) if am else href
        attrs = attrs.replace(am.group(0), "") if am else attrs
        title = re.search(r"<b>(.*?)</b>", body, re.S)
        title = html.unescape(re.sub(r"<i[^>]*>.*?</i>", "", title.group(1) if title else "").strip())
        path = slug_for.get((html.unescape(employer), title))
        if path:
            return f'<a class="row" href="{path}" data-apply="{employer}"{attrs}>{body}</a>'
        return f'<a class="row" href="{employer}"{attrs}>{body}</a>'

    src = pat.sub(fix, src)
    # the board's ItemList points at our pages where they exist, in row order
    ld = re.search(r'(<script type="application/ld\+json">)(.*?)(</script>)', src, re.S)
    if ld:
        data = json.loads(ld.group(2))
        rows = board_rows(src)
        for node in data.get("@graph", []):
            items = node.get("mainEntity", {}).get("itemListElement") if isinstance(node.get("mainEntity"), dict) else None
            if items and len(items) == len(rows):
                for item, row in zip(items, rows):
                    path = slug_for.get((row["href"], row["title"]))
                    item["url"] = SITE + path if path else row["base"]
        new = json.dumps(data, ensure_ascii=False)
        src = src[:ld.start(2)] + new + src[ld.end(2):]
    return src


def update_board_link(src, count):
    # Kelly, Dec 21: no text links under the board header. Remove any old one and add nothing.
    return re.sub(r"\s*" + re.escape(LINK_START) + ".*?" + re.escape(LINK_END), "", src, flags=re.S)


def update_sitemap(src, paths, today):
    src = re.sub(r"\s*<url><loc>https://bemyfrenzy\.com/(jobs|listings)[^<]*</loc>.*?</url>", "", src, flags=re.S)
    entries = [f"  <url><loc>{SITE}{p}</loc><lastmod>{today}</lastmod><priority>0.6</priority></url>" for p in paths]
    return src.replace("</urlset>", "\n".join(entries) + "\n</urlset>")


def main():
    check = "--check" in sys.argv
    today = dt.date.today()
    data = json.loads(read("jobs/data.json"))
    jobs, shared = data["jobs"], data.get("shared", {})
    shell = read("scripts/job_shell.html")
    pairs = [(j["title"], j["org"]) for j in (jobs.values() if isinstance(jobs, dict) else jobs)]
    REPEATED.update(p for p in pairs if pairs.count(p) > 1)
    board = read("opportunities.html")

    built, skipped, slugs = [], [], set()
    for row in board_rows(board):
        entry = find_entry(row, jobs)
        if not entry:
            skipped.append(f'{row["title"]} (no entry in jobs/data.json)')
            continue
        job = dict(entry)
        if job["slug"] in slugs:
            skipped.append(f'{row["title"]} (slug {job["slug"]} already used, add a #name key with rowTitle)')
            continue
        for key in ("duties", "requirements"):
            if isinstance(job[key], str):
                job[key] = shared[job[key]]
        valid = deadline(row["by"], dt.date.fromisoformat(job["datePosted"]))
        if valid and valid < today:
            skipped.append(f'{row["title"]} (deadline passed)')
            continue
        if job.get("until") and dt.date.fromisoformat(job["until"]) < today:
            skipped.append(f'{row["title"]} (event date passed)')
            continue
        is_job = row["paid"] == "1" and "locations" in job
        slugs.add(job["slug"])
        if not job.get("highlight"):
            print(f'  reminder: {row["title"]} has no highlight tips or guides')
        built.append((job, (row, valid, ("/jobs/" if is_job else "/listings/") + job["slug"])))

    outputs = {}
    mail = {}
    for job, (row, valid, path) in built:
        facts = dict(job.get("facts") or [])
        mail[path] = {"title": job["title"], "org": job["org"],
                      "pay": job.get("payText") or facts.get("Pay") or facts.get("Cost") or "",
                      "where": job.get("workplace") or job.get("where") or "",
                      "by": fmt_date(valid) if valid else job.get("deadlineText", "Rolling, apply soon"),
                      "tips": job.get("highlight", [])}
    outputs["api/_listings.json"] = json.dumps(mail, ensure_ascii=False, indent=0) + "\n"
    for job, (row, valid, path) in built:
        url = SITE + path
        page = job_page if path.startswith("/jobs/") else listing_page
        outputs[path.lstrip("/") + ".html"] = page(shell, job, row, url, valid)
    slug_for = {(row["href"], row["title"]): path for job, (row, _, path) in built}
    outputs["opportunities.html"] = update_board_rows(update_board_link(board, len(built)), slug_for)
    sitemap = read("sitemap.xml")
    new_sitemap = update_sitemap(sitemap, [path for _, (_, _, path) in built], today.isoformat())
    # only bump lastmod when the set of job URLs changes
    if re.sub(r"<lastmod>[^<]*</lastmod>", "", new_sitemap) != re.sub(r"<lastmod>[^<]*</lastmod>", "", sitemap):
        outputs["sitemap.xml"] = new_sitemap

    keep = set(outputs)
    os.makedirs(os.path.join(ROOT, "listings"), exist_ok=True)
    stale = [f"{d}/{f}" for d in ("jobs", "listings") for f in os.listdir(os.path.join(ROOT, d))
             if f.endswith(".html") and f"{d}/{f}" not in keep]

    changed = []
    for path, text in outputs.items():
        full = os.path.join(ROOT, path)
        old = open(full, encoding="utf-8").read() if os.path.exists(full) else None
        if old != text:
            changed.append(path)
            if not check:
                with open(full, "w", encoding="utf-8") as f:
                    f.write(text)
    for path in stale:
        changed.append(path + " (removed)")
        if not check:
            os.remove(os.path.join(ROOT, path))

    n_jobs = sum(1 for _, (_, _, p) in built if p.startswith("/jobs/"))
    print(f"{n_jobs} job pages, {len(built) - n_jobs} listing pages")
    for s in skipped:
        print("  no page:", s)
    for c in changed:
        print("  changed:", c)
    if check and changed:
        sys.exit(1)


if __name__ == "__main__":
    main()
