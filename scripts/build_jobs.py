#!/usr/bin/env python3
"""Build one page per paid job on the Frenzy Board, with Google JobPosting markup.

Run from the repo root after every edit to opportunities.html:
    python3 scripts/build_jobs.py

What it does
- Reads the rows on opportunities.html. A row gets a job page when it is marked
  paid (data-paid="1") and has an entry in jobs/data.json.
- Writes jobs/<slug>.html for each. On the board, that row then links to its
  job page (the employer link moves to data-apply and becomes the page's Apply
  button). Rows without a page keep linking straight to the employer.
- /jobs redirects to the board (vercel.json), so there is one list of openings.
- Deletes job pages whose row is gone or whose deadline has passed, so no
  expired job markup stays live.
- Keeps the /jobs/<slug> URLs in sitemap.xml in step.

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
COUNTRY = {"US": "United States", "DE": "Germany", "GB": "United Kingdom", "CA": "Canada"}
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
            "base": html.unescape(href).split("?")[0],
            "lane": lane.group(1) if lane else "",
            "paid": paid.group(1) if paid else "0",
            "title": html.unescape(title),
            "by": by.group(1).strip() if by else "Rolling",
        })
    return rows


def find_entry(row, jobs):
    cands = [(k, v) for k, v in jobs.items() if k.split("#")[0] == row["base"]]
    if len(cands) == 1:
        return cands[0][1]
    for _, v in cands:
        if v["title"].lower() == row["title"].lower():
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
        parts.append(f'{loc["city"]}, {region}')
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
            "address": {"@type": "PostalAddress", "addressLocality": loc["city"],
                        "addressRegion": loc["region"], "addressCountry": loc["country"]},
        } for loc in job["locations"]],
        "directApply": False,
        "url": url,
    }
    if valid:
        posting["validThrough"] = valid.isoformat() + "T23:59:59"
    if job["employmentType"]:
        posting["employmentType"] = job["employmentType"] if len(job["employmentType"]) > 1 else job["employmentType"][0]
    pay = job.get("pay")
    if pay:
        cur = "EUR" if job["locations"][0]["country"] == "DE" else "USD"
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
.fine{font-size:14px;color:#5A4650;margin:10px 0 0}
.jl{list-style:none;padding:0;margin:0}
.jl li{padding:12px 0;border-bottom:1px solid #F6CFDC}
.jl a{font-size:17px;font-weight:800;color:#1A0A12;text-decoration:none}
.jl a:hover{color:#D8125C}
.jl span{display:block;font-size:14.5px;color:#5A4650;margin-top:2px}
</style>"""


def job_page(shell, job, row, url, valid):
    title_full = f'{job["title"]} at {job["org"]}'
    place = place_text(job)
    desc = f'{job["title"]} at {job["org"]} in {place}. {job["payText"]}. Listed on the Frenzy Board by BeMyFrenzy'
    deadline_text = fmt_date(valid) if valid else "Rolling, apply soon"
    lists = ""
    if job["duties"]:
        lists += "<h2>What you would do</h2><ul>" + "".join(f"<li>{esc(d)}</li>" for d in job["duties"]) + "</ul>"
    if job["requirements"]:
        lists += "<h2>What they look for</h2><ul>" + "".join(f"<li>{esc(r)}</li>" for r in job["requirements"]) + "</ul>"
    if job["notes"]:
        lists += "<h2>Good to know</h2><ul>" + "".join(f"<li>{esc(n)}</li>" for n in job["notes"]) + "</ul>"
    main = f"""<main style="flex: 1 0 auto">
    <header class="page-hd"><div class="w">
      <p class="crumb"><a href="/">BeMyFrenzy</a> · <a href="/opportunities">Frenzy Board</a></p>
      <h1>{esc(title_full)}</h1>
      <p class="lede">{esc(job["summary"])}</p>
      <div class="facts">
        <div><b>Pay</b>{esc(job["payText"])}</div>
        <div><b>Where</b>{esc(job["workplace"])}</div>
        <div><b>Type</b>{esc(job["typeText"])}</div>
        <div><b>Apply by</b>{esc(deadline_text)}</div>
      </div>
      <div class="apply"><a class="btn btn-pink" href="{esc(apply_url(row["href"]))}" rel="noopener">Apply on the {esc(job["org"])} site</a></div>
      <p class="fine">BeMyFrenzy lists this role and does not hire for it. Details were checked on the employer's own page, which has the final word</p>
    </div></header>
    <article><div class="w"><div class="prose">
      {lists}
      <p class="more">Listed {esc(fmt_date(dt.date.fromisoformat(job["datePosted"])))}. <a href="/opportunities">Back to every opening on the Frenzy Board</a></p>
    </div></div></article>
  </main>"""
    return (shell.replace("{{HEAD}}", head(f"{title_full} | BeMyFrenzy", desc, url))
                 .replace("{{LD}}", JOB_CSS + "\n" + json_ld(job, url, valid))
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
                 .replace("{{LD}}", JOB_CSS + '\n<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>")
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
        slug = slug_for.get((html.unescape(employer), title))
        if slug:
            return f'<a class="row" href="/jobs/{slug}" data-apply="{employer}"{attrs}>{body}</a>'
        return f'<a class="row" href="{employer}"{attrs}>{body}</a>'

    return pat.sub(fix, src)


def update_board_link(src, count):
    # Kelly, Dec 21: no text links under the board header. Remove any old one and add nothing.
    return re.sub(r"\s*" + re.escape(LINK_START) + ".*?" + re.escape(LINK_END), "", src, flags=re.S)


def update_sitemap(src, slugs, today):
    src = re.sub(r"\s*<url><loc>https://bemyfrenzy\.com/jobs[^<]*</loc>.*?</url>", "", src, flags=re.S)
    entries = [f"  <url><loc>{SITE}/jobs/{s}</loc><lastmod>{today}</lastmod><priority>0.6</priority></url>" for s in slugs]
    return src.replace("</urlset>", "\n".join(entries) + "\n</urlset>")


def main():
    check = "--check" in sys.argv
    today = dt.date.today()
    data = json.loads(read("jobs/data.json"))
    jobs, shared = data["jobs"], data.get("shared", {})
    shell = read("scripts/job_shell.html")
    board = read("opportunities.html")

    built, skipped = [], []
    for row in board_rows(board):
        if row["paid"] != "1":
            continue
        entry = find_entry(row, jobs)
        if not entry:
            if row["lane"] == "work":
                skipped.append(f'{row["title"]} (no entry in jobs/data.json)')
            continue
        job = dict(entry)
        for key in ("duties", "requirements"):
            if isinstance(job[key], str):
                job[key] = shared[job[key]]
        valid = deadline(row["by"], dt.date.fromisoformat(job["datePosted"]))
        if valid and valid < today:
            skipped.append(f'{row["title"]} (deadline passed)')
            continue
        built.append((job, (row, valid)))

    outputs = {}
    for job, (row, valid) in built:
        url = f'{SITE}/jobs/{job["slug"]}'
        outputs[f'jobs/{job["slug"]}.html'] = job_page(shell, job, row, url, valid)
    slug_for = {(row["href"], row["title"]): job["slug"] for job, (row, _) in built}
    outputs["opportunities.html"] = update_board_rows(update_board_link(board, len(built)), slug_for)
    sitemap = read("sitemap.xml")
    new_sitemap = update_sitemap(sitemap, [j["slug"] for j, _ in built], today.isoformat())
    # only bump lastmod when the set of job URLs changes
    if re.sub(r"<lastmod>[^<]*</lastmod>", "", new_sitemap) != re.sub(r"<lastmod>[^<]*</lastmod>", "", sitemap):
        outputs["sitemap.xml"] = new_sitemap

    keep = set(outputs)
    stale = [f"jobs/{f}" for f in os.listdir(os.path.join(ROOT, "jobs"))
             if f.endswith(".html") and f"jobs/{f}" not in keep]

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

    print(f"{len(built)} job pages")
    for s in skipped:
        print("  no page:", s)
    for c in changed:
        print("  changed:", c)
    if check and changed:
        sys.exit(1)


if __name__ == "__main__":
    main()
