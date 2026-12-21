"""Propose changes to the Screen Factory Florida public library. No Git credentials."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
SITE = 'https://screen-factory-florida.com/'
TIMES = ROOT / 'sync/tracked.json'
QUEUE = ROOT / 'sync/review.csv'
STATE_REVIEW = ['source', 'reference', 'reason', 'noticed']
ADDRESS = re.compile(r'(?i)\b(?:street|st|avenue|ave|dr|drive|rd|road|boulevard|blvd|circle|court|way|lane|ln|terrace|trl|ct|apt|unit)\b')
LIMIT = 30  # Limit detail page requests per run. The next run picks up the rest.


class SourceFailure(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise SourceFailure('Redirected source. Verify site URLs before continuing.')


def get(url):
    """Only the fixed public host. Never send a WordPress or GitHub credential."""
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.netloc != 'screen-factory-florida.com':
        raise SourceFailure('Unapproved host')
    opener = build_opener(NoRedirect())
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent': 'SFF-Public-Library/1.0'})
            with opener.open(req, timeout=22) as response:
                raw = response.read(4_000_001)
                if response.status != 200 or not 0 < len(raw) <= 4_000_000:
                    raise SourceFailure('Unexpected source response')
                return raw.decode('utf-8-sig'), response.headers
        except (OSError, UnicodeError):
            if attempt == 2:
                raise SourceFailure('Public site unavailable. Check access and retry.') from None
            time.sleep(2 ** attempt)


def wp(kind, fetch=get):
    fields = ('id,modified_gmt,status,link,projects_categories' if kind == 'projects'
              else 'id,title,date,link,modified_gmt,status,categories')
    base = SITE + 'wp-json/wp/v2/' + kind + '?per_page=100&_fields=' + fields
    by_id = {}
    pages = count = None
    for page in range(1, 101):
        body, headers = fetch(base + (f'&page={page}' if page > 1 else ''))
        n = int(headers['X-WP-TotalPages'])
        total = int(headers['X-WP-Total'])
        if page == 1:
            pages, count = n, total
        if not (0 < pages <= 100 and pages == n and count == total):
            raise SourceFailure('Unstable WordPress pagination')
        items = json.loads(body)
        if not isinstance(items, list) or not items:
            raise SourceFailure('Incomplete WordPress response')
        for item in items:
            key = str(item['id'])
            url = item['link']
            expected = SITE + ('projects/' if kind == 'projects' else 'blog/')
            if (not key.isdigit() or key in by_id or item['status'] != 'publish'
                    or not re.fullmatch(re.escape(expected) + '[a-z0-9-]+/', url)):
                raise SourceFailure('Check duplicate IDs, status or URL format in WordPress')
            datetime.fromisoformat(item['modified_gmt'])
            by_id[key] = item
        if page == pages:
            break
    if len(by_id) != count or len({r['link'] for r in by_id.values()}) != count:
        raise SourceFailure('WordPress item count mismatch')
    return by_id


def sitemap(kind, fetch=get):
    body, _ = fetch(SITE + kind + '-sitemap.xml')
    if re.search(r'<!DOCTYPE|<!ENTITY', body, re.I):
        raise SourceFailure('Invalid sitemap')
    rows = {}
    root = ET.fromstring(body)
    for entry in root.findall('{*}url'):
        link, stamp = entry.findtext('{*}loc'), entry.findtext('{*}lastmod')
        if (not link or not stamp or link in rows or not link.startswith(SITE)
                or not re.fullmatch(r'(?:[a-z0-9-]+/)*', link[len(SITE):])):
            raise SourceFailure('Invalid sitemap record')
        datetime.fromisoformat(stamp)
        rows[link] = stamp
    if not rows:
        raise SourceFailure('Empty sitemap')
    return rows


def fingerprint(url):
    return hashlib.sha256(url.encode()).hexdigest()[:20]


def inventory(fetch=get):
    """Cross-check WordPress against sitemaps. Source IDs and timestamps only."""
    records, stamps = {}, {}
    for kind, mapname, index in [('projects', 'projects', 'projects/'), ('posts', 'post', 'blog/')]:
        records[kind] = wp(kind, fetch)
        urls = sitemap(mapname, fetch)
        urls.pop(SITE + index, None)
        if set(urls) != {r['link'] for r in records[kind].values()}:
            raise SourceFailure('Sitemap and WordPress differ. Retry after the site cache refreshes.')
        stamps[kind] = {key: [row['modified_gmt'], urls[row['link']], fingerprint(row['link'])]
                        for key, row in records[kind].items()}
    for kind, mapname in [('services','services'), ('pages','page')]:
        urls = sitemap(mapname, fetch)
        # Keys for non-catalog pages never include a raw, newly discovered URL.
        records[kind] = {fingerprint(url): {'link':url} for url in urls}
        stamps[kind] = {fingerprint(url): stamp for url, stamp in urls.items()}
    return records, stamps


def read_csv(path):
    with path.open(newline='',encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, columns):
    with path.open('w',newline='',encoding='utf-8') as f:
        wr = csv.DictWriter(f, fieldnames=columns, lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)


def read_tables(root):
    return {name:read_csv(root / 'data' / (name+'.csv')) for name in
            ['projects','articles','cities','prices','stories','article_projects','services','company']}


def safe_title(string):
    title = ' '.join(html.unescape(string).replace('–','-').replace('—','-').split())
    if (not 5 <= len(title) <= 180 or re.search(r'[<>@|\[\]\\*`{}]|^[+=-]|\d{7}|https?:|www\.',title,re.I)
            or re.search(r'(?:\d[.\s()\-]*){9}', title) or
            (ADDRESS.search(title) and re.search(r'\b\d{1,5}\b',title))):
        raise ValueError('Review article title')
    return title


def check_slug(url, project=False):
    slug = url.rstrip('/').split('/')[-1]
    if (len(slug)>160 or re.search(r'\d{7}|(?:\d+-){3}\d+',slug)
            or (re.search(r'(?<![a-z])\d+(?:th|st|nd|rd)?-',slug) and ADDRESS.search(slug))
            or (project and not re.search(r'-[1-9]\d{2,5}$',slug))):
        raise ValueError('Review URL')


def topic_for(title):
    for condition,topic in [
        (r'\bcounty\b|\bcounties\b|areas we serve','Local guides'),
        (r'cost|budget|price|financ|payment','Costs & payments'),
        (r'motorized|retractable','Motorized screens'),
        (r'rescreen|repair|maintenance','Repair & upkeep'),
        (r'permit|hoa|setback|easement','Permits & planning'),
        (r'hurricane|storm','Storm preparation'),
        (r'before and after|case study|project #','Project stories'),
        (r'roof|mesh|design|aluminum','Design & materials')]:
        if re.search(condition,title,re.I):
            return topic
    return 'Homeowner guides'


def band(record):
    return '$'+record['low_usd']+' to $'+record['high_usd']+('+' if record['qualifier']=='range-plus' else '')


def prepare(tables, prior, current, records, queue, today, fetch=get):
    """Update only unambiguous fields. Keep manual exceptions visible until resolved."""
    from project_page import parse_project
    from price_table import parse_prices
    seen = {k:dict(v) for k,v in prior.items()}
    changes, notes = [], []
    known = {p['city']:p['market'] for p in tables['projects']}
    known.update({c['city']:'Gulf Coast' for c in tables['cities']})
    projects = {p['source_url']:p for p in tables['projects']}
    pids = {p['project_id'] for p in tables['projects']}
    articles = {a['url']:a for a in tables['articles']}
    service_links = {s['url'] for s in tables['services']} | {r['url'] for r in tables['prices']}
    pages = {r['url'] for r in tables['cities']+tables['company']} | {
        SITE + p + '/' for p in ['reviews','motorized-screens-cost','screen-repair-cost',
                                 'custom-screen-enclosures-cost','hurricane-shutters-cost']}
    references = {fingerprint(url):url[len(SITE):].rstrip('/') for url in pages|service_links if url.startswith(SITE)}
    changed = 0
    def flag(kind, key, reason):
        ref = references.get(key,key) if kind in ('services','pages') else key
        item = {'source':kind,'reference':ref,'reason':reason,'noticed':today}
        if not any((x['source'],x['reference'],x['reason'])==(kind,ref,reason) for x in queue):
            queue.append(item)
        notes.append(f'{kind} {ref} - {reason}')
    for kind in ('projects','posts','services','pages'):
        old, new = prior[kind], current[kind]
        missing = set(old)-set(new)
        if len(missing)>max(3,len(old)//10):
            raise SourceFailure('Many items are missing. No records will be deleted.')
        for key in sorted(missing):
            flag(kind,key,'Source disappeared. Check manually. Catalog record retained.')
            del seen[kind][key]
        for key in sorted(new):
            if new[key] == old.get(key):
                continue
            if changed >= LIMIT:
                continue
            changed += 1
            seen[kind][key] = new[key]
            src = records[kind][key]
            url = src['link']
            if kind in ('projects','posts') and key in old and old[key][-1]!=fingerprint(url):
                flag(kind,key,'Permalink changed. Check links and update the catalog manually.')
                continue
            if kind=='pages':
                if url in pages:
                    flag(kind,key,'Check contact, service area, company or pricing information.')
                continue
            if kind=='services':
                rows = [r for r in tables['prices'] if r['url']==url]
                if not rows:
                    flag(kind,key,'New or excluded service. Check scope and unit manually.')
                    continue
                raw, _ = fetch(url)
                try:
                    revised = parse_prices(raw, [dict(r) for r in rows])
                    if len(rows)!=len(revised):
                        raise ValueError()
                    for a,b in zip(rows,revised):
                        if set(a)!=set(b) or any(a[k]!=b[k] for k in a if k not in ('low_usd','high_usd','qualifier')):
                            raise ValueError()
                except ValueError:
                    flag(kind,key,'Check table format, options, units and price ranges.')
                    continue
                for a,b in zip(rows,revised):
                    if b!=a:
                        changes.append(f"Price guide - {a['city']}, {a['service']}, {a['option']} ({a['unit']}) from {band(a)} to {band(b)}")
                        a.update(b,checked_on=today)
                continue
            if kind=='posts':
                previous = articles.get(url)
                try:
                    check_slug(url)
                    name = safe_title(src['title']['rendered'])
                    dt = datetime.fromisoformat(src['date']).date().isoformat()
                    if dt > today:
                        raise ValueError()
                except (ValueError,KeyError,TypeError):
                    flag(kind,key,'Check blog title, published date or URL.')
                    continue
                if previous:
                    if (previous['title'],previous['date']) != (name,dt):
                        previous.update(title=name,date=dt)
                        changes.append('Blog title or date updated, WP '+key)
                    flag(kind,key,'Check existing editorial summary and linked projects.')
                else:
                    article = dict(title=name,topic=topic_for(name),date=dt,url=url,
                                   takeaway='Read the original article for the full details.')
                    tables['articles'].insert(0,article)
                    changes.append('Blog article added, WP '+key)
                continue
            previous = projects.get(url)
            try:
                if not previous:
                    check_slug(url,project=True)
                page, _ = fetch(url)
                rec = parse_project(page,int(key),url,known,dict(previous) if previous else None)
                if (set(rec)!=set(tables['projects'][0]) or rec['source_url']!=url
                        or not rec['completed_on'] or rec['completed_on']>today
                        or not rec['approx_value_usd'] or not re.fullmatch(r'[1-9]\d{2,5}',rec['project_id'])):
                    raise ValueError()
                pid = rec['project_id']
                if previous:
                    if previous['project_id']!=pid or previous['value_basis']!='reported project value':
                        raise ValueError()
                    if previous['approx_value_usd']!=rec['approx_value_usd'] and any(
                            a['project_id']==pid and a['approx_value_usd'] for a in tables['stories']):
                        raise ValueError()
                elif pid in pids or not url.endswith('-'+pid+'/'):
                    raise ValueError()
            except ValueError:
                flag(kind,key,'Review project ID, location, category, completion date and price.')
                continue
            if previous:
                if any(rec[k]!=previous[k] for k in rec if k!='checked_on'):
                    changes.append('Project #'+pid+' - $'+previous['approx_value_usd']+' to $'+rec['approx_value_usd'])
                    previous.update(rec,checked_on=today)
            else:
                rec['checked_on']=today
                pids.add(pid)
                tables['projects'].insert(0,rec)
                changes.append('Project #'+pid+' added - '+rec['city']+', '+rec['service']+', $'+rec['approx_value_usd'])
    if any(line.startswith('Project #') for line in changes):
        tables['projects'].sort(key=lambda p:p['completed_on'],reverse=True)
    if any(line.startswith('Blog ') for line in changes):
        tables['articles'].sort(key=lambda p:p['date'],reverse=True)
    waiting=sum(sum(seen[k].get(i)!=v for i,v in current[k].items()) for k in current)
    return seen, changes, notes, waiting


def report(stamps, changes, notes, waiting):
    lines = ['## WordPress catalog review', '',
             'Public records checked - '+', '.join(f'{len(stamps[k])} {k}' for k in sorted(stamps))+'.','',
             'Check approved project values against the page, price units and the absence of customer information before merging. Public branches are visible before merge.','','### Catalog changes','']
    lines += ['- '+s for s in changes] or ['No automatic catalog edits.']
    lines += ['','### Needs an editor','']
    lines += ['- '+s for s in notes] or ['No new manual checks.']
    if waiting:
        lines += ['',f'{waiting} more changes will be examined after the next run.']
    return '\n'.join(lines)+'\n'


def lookup(key):
    if not re.fullmatch(r'[a-f0-9]{20}',key):
        raise SourceFailure('Provide a 20-character reference from the review CSV.')
    for group in ['services','page']:
        for url in sitemap(group):
            if fingerprint(url)==key:
                print(url)
                return
    raise SourceFailure('Reference missing from current sitemaps. See the previous snapshot.')


def run(root=ROOT, fetch=get, write=False, summary=None):
    old = json.loads((root/'sync/tracked.json').read_text(encoding='utf-8'))
    data = read_tables(root)
    queue = read_csv(root/'sync/review.csv')
    records, stamps = inventory(fetch)
    today=datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    seen, changes, notes, waiting = prepare(data,old,stamps,records,queue,today,fetch)
    note = report(stamps,changes,notes,waiting)
    if summary:
        Path(summary).write_text(note,encoding='utf8')
    else:
        print(note)
    print('Public inventory:',{k:len(v) for k,v in stamps.items()})
    print('Catalog edits:',len(changes),'New review events:',len(notes),'Deferred:',waiting)
    if seen==old:
        print('Inventory unchanged.')
        return
    if not write:
        print('Preview only. No files changed.')
        return
    for key in ('projects','articles','prices'):
        file = root/'data'/(key+'.csv')
        if read_csv(file) != data[key]:
            write_csv(file,data[key],list(data[key][0]))
    write_csv(root/'sync/review.csv',queue,STATE_REVIEW)
    if changes:
        subprocess.run([sys.executable,'-I','tools/build.py'],check=True,cwd=root)
    subprocess.run([sys.executable,'-I','tools/build.py','--check'],check=True,cwd=root)
    (root/'sync/tracked.json').write_text(json.dumps(seen,indent=2,sort_keys=True)+'\n',encoding='utf8')


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--apply',action='store_true',help='Write proposed files in this working copy')
    args.add_argument('--summary',help='Path for a short Markdown review report')
    args.add_argument('--lookup',help='Look up the public URL for a service or page reference')
    a=args.parse_args()
    try:
        if a.lookup:
            lookup(a.lookup)
        else:
            run(write=a.apply, summary=a.summary)
    except SourceFailure as err:
        sys.exit(str(err))
    except Exception as err:
        sys.exit('Sync stopped. Check public source format and validation. Error type: '+type(err).__name__)
