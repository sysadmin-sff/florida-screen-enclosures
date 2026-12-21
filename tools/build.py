"""Compile the editorial CSVs into linked Markdown, JSON and the offline explorer."""
import argparse
import base64
from collections import Counter, defaultdict
import csv
from datetime import date
import json
from pathlib import Path
import re
from statistics import median
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SFF = 'https://screen-factory-florida.com/'
ALLOWED = {'www.thumbtack.com','screen-factory-florida.com','www.bbb.org','www.trustindex.io','www.myfloridalicense.com','search.sunbiz.org'}
SCHEMA = json.loads((ROOT/'templates/fields.json').read_text(encoding='utf8'))
OUT = {}
def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def read(name):
    rows = []
    with (ROOT/'data'/f'{name}.csv').open(encoding='utf-8-sig', newline='') as f:
        rd = csv.DictReader(f, strict=True)
        check(rd.fieldnames==SCHEMA[name], 'Unexpected field names in '+name)
        for row in rd:
            label = f'{name}:{rd.line_num}'
            check(None not in row and None not in row.values(), 'Column count in '+label)
            for key,val in row.items():
                if not val:
                    row[key] = None
                    continue
                check(val == val.strip() and not re.search(r'[<>|\x00-\x1f]|^[=+@-]',val),f'Unsafe field {key} in {label}')
                if key.endswith('url') or key=='source':
                    link = urlsplit(val)
                    check(link.scheme=='https' and link.netloc in ALLOWED and not re.search(r'[\s()\\]',val), 'Verify link '+label)
                if key in ('completed_on','date','checked_on'):
                    check(re.fullmatch(r'\d{4}(?:-\d{2}(?:-\d{2})?)?',val), 'Date format '+label)
                    date.fromisoformat(val+'-01-01'[0:max(0,10-len(val))])
                if key.endswith(('_usd','_sqft')) or key=='review_count':
                    check(re.fullmatch(r'\d+(?:\.\d+)?',val) and float(val)>0,'Positive number required '+label)
                    row[key] = float(val) if '.' in val else int(val)
            if name=='projects':
                pid=row['project_id']
                check(pid and pid.isdigit() and row['source_url'].startswith(SFF+'projects/'),label)
                check(row['market'] in ('Gulf Coast','Other Florida') and row['state']=='FL',label)
                check(row['city'] and row['service'] and row['scope'] and row['completed_on']<=row['checked_on'],label)
                check((row['value_basis']=='scope unresolved')==(row['approx_value_usd'] is None),label)
                check(not re.search(r'\b\d{3}[- .]\d{3}[- .]\d{4}\b|@',str(row)),'Review contact text '+label)
                suffix=re.search(r'-(\d+)/$',row['source_url'])
                check(not suffix or pid==suffix[1], 'Project ID disagrees with link '+label)
            if name=='prices':
                check(row['unit'] in ('sq ft','project','system','panel') and row['qualifier'] in ('range','range-plus'),label)
                check(0<row['low_usd']<=row['high_usd'] and row['service']!='Screen repair','Verify price '+label)
            if name=='comparisons':
                row['projects']=row['projects'].split()
            rows.append(row)
    check(rows,'Empty file '+name)
    return rows

def unique(records, fields):
    keys = [tuple(x[k] for k in fields) for x in records]
    check(len(keys)==len(set(keys)), 'Duplicate keys '+str(fields))

def slug(s):
    return re.sub('[^a-z0-9]+','-',s.lower()).strip('-')

def cash(v):
    if v is None:
        return 'Verify scope'
    return f'${v:,.0f}' if float(v).is_integer() else f'${v:,.2f}'

def band(p):
    return cash(p['low_usd'])+' to '+cash(p['high_usd'])+('+' if p['qualifier']=='range-plus' else '')

def link(t,url):
    return f'[{t}]({url})'

def table(cols,rows):
    fmt=lambda row:'| '+' | '.join(str(x or 'N/A') for x in row)+' |'
    return '\n'.join([fmt(cols),fmt(['---']*len(cols))]+[fmt(row) for row in rows])

def add(path,blocks):
    OUT[path]='\n\n'.join(x for x in blocks if x).strip()+'\n'

def grp(items,key):
    groups=defaultdict(list)
    for item in items:
        groups[item[key]].append(item)
    return groups

def dump(value):
    return json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n'

def price_table(rows):
    return table(['Service','Option','USD','Basis','Scope to compare'],
        [(link(p['service'],p['url']),p['option'],band(p),'per '+p['unit'],p['scope']) for p in rows])

def card(p,prefix=''):
    return link('#'+p['project_id'],prefix+'projects/'+p['project_id']+'.md')

def project_table(rows,prefix=''):
    return table(['Project','Locality','Completed','Work','Approx. USD'],[
        (card(p,prefix),p['city'],p['completed_on'],p['scope'],cash(p['approx_value_usd'])) for p in rows])

def compare_table(rows):
    return table(['Project','Location','Work','Approx. USD','Source'],[
        (card(p),p['city'],p['scope'],cash(p['approx_value_usd']),link('Original',p['source_url'])) for p in rows])

def render():
    d={key:read(key) for key in SCHEMA}
    projects,prices,cities,offices,articles = (d[key] for key in ('projects','prices','cities','offices','articles'))
    for name,fields in {'projects':['project_id'],'articles':['url'],'offices':['city'],'cities':['city'],'services':['url'],
        'comparisons':['title'],'stories':['url'],'reviews':['summary'],'article_projects':['project_id','article_url'],
        'prices':['city','service','option']}.items():
        unique(d[name],fields)
    unique(projects,['source_url'])
    by_id={x['project_id']:x for x in projects}
    by_url={x['url']:x for x in articles}
    by_city={x['city']:x for x in cities}
    by_office={x['city']:x for x in offices}
    by_service=grp(d['services'],'city')
    by_price=grp(prices,'city')
    by_job=grp(projects,'city')
    links=grp(d['article_projects'],'project_id')
    alinks=grp(d['article_projects'],'article_url')
    for row in d['article_projects']:
        check(row['project_id'] in by_id and row['article_url'] in by_url,'Invalid cross-reference')
    for row in d['stories']:
        check(row['url'] in by_url and (not row['project_id'] or row['project_id'] in by_id),'Story reference')
        if row['approx_value_usd'] is not None:
            check(row['approx_value_usd']==by_id[row['project_id']]['approx_value_usd'],'Review story price')
    for comp in d['comparisons']:
        check(len(comp['projects'])>=2 and all(i in by_id and by_id[i]['approx_value_usd'] for i in comp['projects']),'Comparison ID')
    check(set(by_city)==set(by_service)==set(by_office)==set(by_price)-{'Florida'},'City coverage differs')
    for city in cities:
        name=city['city']
        city['services']=[{'name':v['name'],'url':v['url']} for v in by_service[name]]
        check(set(p['url'] for p in by_price[name])<={s['url'] for s in city['services']},'Local price URL mismatch '+name)
    for name,records in d.items():
        OUT['exports/'+name+'.json']=dump(records)
    data={k:v for k,v in d.items() if k not in ('services','stories')}
    template=(ROOT/'templates/explorer.html').read_text(encoding='utf-8')
    check(template.count('__SFF_JSON__')==1 and template.count('__SFF_LOGO__')==1,'HTML placeholders')
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    logo=base64.b64encode((ROOT/'assets/sff-logo.png').read_bytes()).decode()
    OUT['index.html']=template.replace('__SFF_JSON__',payload).replace('__SFF_LOGO__',logo)
    date_checked=max(x['checked_on'] for x in projects+prices+d['reputation'])
    gulf=[p for p in projects if p['market']=='Gulf Coast']
    others=[p for p in projects if p['market']!='Gulf Coast']
    total=sum(p['approx_value_usd'] is not None for p in projects)
    region=grp(cities,'county')
    officecount=sum(o['kind']=='office' for o in offices)
    examples=[by_id[n] for n in ['4553','4344','4357','4682','3313','4515','20665']]
    pages=[('Projects','projects.md','Completed jobs, descriptions, published prices and photo links'),
           ('Cost comparisons','comparisons.md','What changed between projects and why the totals differ'),
           ('Price guides','price-guides.md','Local planning ranges, units and inclusions'),
           ('Service areas','locations.md','City pages, contacts and county guides'),
           ('Methods and materials','materials.md','Mesh, roof choices, concrete, drainage and permits'),
           ('Articles','articles.md','Reading list grouped by topic and linked to relevant projects'),
           ('Project stories','stories.md','Before-and-after reports and case studies'),
           ('Customer experience','reviews.md','Dated rating sources and selected review summaries'),
           ('Company records','company.md','Registration, contractor license, credentials and process'),
           ('Data notes','methodology.md','Selection, price rules, source limits and corrections')]
    add('README.md',[
        '![Screen Factory Florida](assets/sff-logo.png)',
        '# Florida screen enclosures and outdoor living',
        'Compare real projects from Naples to Tampa Bay. Start with the type of work, then check the size, materials, completion date and what the price covered. [Screen Factory Florida](https://screen-factory-florida.com/) compiled this library from its published work and linked public records.',
        f'**{len(projects)} project records** · **{len(cities)} service areas** · **{len(prices)} price entries** · **{len(articles)} articles** · Latest source check {date_checked}',
        '## Start with a project',
        project_table(examples,'docs/'),
        'The amounts above are approximate historical job values. Each project page links to the original photos. For a new estimate, compare the scope with your site and [contact the local team](docs/locations.md).',
        '## Browse the library',table(['Section','What you can find'],[(link(label,'docs/'+path),note) for label,path,note in pages]),
        '## A quick price check',
        'In Naples, fitting one motorized solar screen and fitting three independent screens are different jobs. In Sarasota, adding a Picture View wall to a rescreen changes the labor and materials. [See the comparisons](docs/comparisons.md) before applying a unit price to your own plans.',
        f'The public portfolio has {len(gulf)} Gulf Coast examples and {len(others)} other Florida examples. {total} records have a usable approximate amount. We keep the location of the work separate from the company’s service directory.',
        '## Offline explorer and data',
        'Download this repository, unzip it and open **index.html** in a browser. Filters and CSV export work offline. Source links require an internet connection.',
        '[Project CSV](data/projects.csv) · [Local price CSV](data/prices.csv) · [JSON files](exports/) · [Field guide](docs/methodology.md) · [Update instructions](CONTRIBUTING.md)',
        'When citing an example, use the original project link, project ID, date and approximate value. Keep bundled work together.'])
    home='[Library home](../README.md)'
    index=[home,'# Completed projects',f'{len(gulf)} Gulf Coast records across {len(set(p["city"] for p in gulf))} localities. Select a project number to see materials, measurements and the original portfolio link.']
    for key,rows in sorted(grp(gulf,'service').items()):
        index+=['## '+key,project_table(rows)]
    index+=['## Other Florida projects','These records sit outside the Gulf Coast coverage analysis.',project_table(others)]
    add('docs/projects.md',index)
    for p in projects:
        key=p['project_id']
        amount=cash(p['approx_value_usd'])
        if p['approx_value_usd']: amount='About '+amount
        specs=[('Completed',p['completed_on']),('Approximate value',amount),('Dimensions',p['dimensions_ft'])]
        for field,label in [('footprint_sqft','Base area'),('structure_sqft','Structure area'),('screen_sqft','Screen area'),('other_area_sqft','Other reported area')]:
            if p[field]:specs.append((label,f"{p[field]:,} sq ft"))
        specs += [('Mesh',p['mesh']),('Permit review',p['permit_review']),('Reported work period',p['installation'])]
        nearby=link('Local price guide and contact','../cities/'+slug(p['city'])+'.md') if p['city'] in by_city else ''
        refs=[link(by_url[x['article_url']]['title'],x['article_url']) for x in links[key]]
        related=[link(x['title'],'../comparisons.md#'+slug(x['title'])) for x in d['comparisons'] if key in x['projects']]
        add(f'docs/projects/{key}.md',[
            '[Project index](../projects.md) · [How to read prices](../methodology.md)',
            f"# {p['service']} in {p['city']}, Florida", f"**Project #{key}** · {p['scope']}",
            table(['Project detail','Reported information'], [(a,b) for a,b in specs if b]),
            (p['construction'].rstrip('.')+'.') if p['construction'] else '',
            'This example is outside the Gulf Coast service directory.' if p['market']=='Other Florida' else '',
            link('Original project description and photographs',p['source_url'])+' · Checked '+p['checked_on'],
            nearby, '## Further reading' if refs or related else '', '\n'.join('- '+x for x in refs+related)])
    analysis=[home,'# Comparing actual project costs','The database separates completed work from service-page planning guides. These figures reflect one contractor’s selected, published examples across different years. They exclude jobs outside the Gulf Coast and unresolved totals.']
    stats=[]
    for name,rows in sorted(grp(gulf,'service').items()):
        values=[p['approx_value_usd'] for p in rows if p['approx_value_usd']]
        if not values:continue
        stats.append((name,len(values),cash(min(values)),cash(median(values)) if len(values)>=5 else 'Small sample',cash(max(values))))
    analysis += ['## Published examples by scope',table(['Scope','Priced jobs','Lowest','Median','Highest'],stats),'Medians appear only for groups with five or more prices. Even within a group, deck size and extras differ. The table describes this selection and cannot establish the market price of a new job.']
    for x in d['comparisons']:
        analysis+=['## '+x['title'],x['detail'],compare_table([by_id[j] for j in x['projects']])]
    add('docs/comparisons.md',analysis)
    cityindex=[home,'# Local contacts and coverage',f'{len(cities)} markets across {len(region)} counties. The contact directory contains {len(set(o["address"] for o in offices))} different addresses. County guides identify {officecount} offices. Other rows are local contacts, including some in neighboring communities. Call before visiting.']
    grid=[home,'# Published price guides','Choose the city of the work. These are indicative ranges from service pages. Confirm dimensions, measurement basis and inclusions in writing. A plus sign leaves the upper end open.']
    for county,markets in region.items():
        countyguide=next((a for a in articles if a['topic']=='Local guides' and county.lower() in a['title'].lower()),None)
        cityindex+=['## '+county+' County',link(countyguide['title'],countyguide['url']) if countyguide else '']
        contactrows=[]
        for c in markets:
            name=c['city']; o=by_office[name]; path='cities/'+slug(name)+'.md'
            contactrows.append((link(name,path),o['phone'],o['address'],o['kind'].capitalize()))
            local=[p for p in by_job[name] if p['market']=='Gulf Coast']
            region_jobs=[p for p in gulf if p['city']!=name and p['city'] in by_city and by_city[p['city']]['county']==county]
            if countyguide:
                linked_ids={r['project_id'] for r in alinks[countyguide['url']]}
                region_jobs.extend(p for p in gulf if p['project_id'] in linked_ids and p['city'] not in by_city)
            region_jobs.sort(key=lambda p:p['completed_on'],reverse=True)
            preview=[next(row for row in region_jobs if row['city']==locality) for locality in dict.fromkeys(x['city'] for x in region_jobs)][:4]
            profile=['[All locations](../locations.md) · [Guide prices](../price-guides.md) · [Prices explained](../methodology.md)',
                     f'# {name}, Florida',county+' County · '+link('Local service page',c['url']),
                     '## '+('Office' if o['kind']=='office' else 'Local contact'),
                     f"**{o['phone']}** · {o['address']}",o['notes'],(link('Office source',o['source'])+' · ' if o['source']!=SFF+'contacts/' else '')+link('Company directory',SFF+'contacts/'),
                     link(countyguide['title'],countyguide['url']) if countyguide else '',
                     '## Projects in this locality',project_table(local,'../') if local else 'The current selection has no project with this exact locality.',
                     '## Other '+county+' County examples' if preview else '',project_table(preview,'../') if preview else '',
                     '[Browse all completed projects](../projects.md)',
                     '## Services',' · '.join(link(s['name'],s['url']) for s in c['services']),
                     '## Published planning ranges','Compare identical scopes and units. Verify how surface area is measured. Repair quotes depend on the specific work. A plus sign means the final price may exceed the displayed amount.',price_table(by_price[name])]
            add('docs/'+path,profile)
        cityindex+=[table(['Location','Phone','Listed address','Type'],contactrows)]
    add('docs/locations.md',cityindex)
    matrix=[]
    for name in by_city:
        vals={(v['service'],v['option']):v for v in by_price[name]}
        matrix.append([link(name,'cities/'+slug(name)+'.md')]+[band(vals[sel]) if sel in vals else 'See guide' for sel in [
            ('Pool enclosures','Standard pool cage'),('Rescreening','Full pool cage'),('Motorized screens','Single opening')]])
    grid+=['## Three common scopes',table(['Local guide','Standard cage / sq ft','Full rescreen / project','Motorized / system'],matrix),
           'The full rescreen column describes existing cages. For a new structure, the published square-foot rate requires confirmation of the area used. General and model-specific shutter pages quote different configurations. Request a written scope for the exact product.',
           '## Florida overview',price_table(by_price['Florida']),'[All priced rows with sources](../data/prices.csv)']
    add('docs/price-guides.md',grid)
    articles_md=[home,'# Articles and homeowner guides','Publication dates refer to the article. Promotions and office notices are historical records. Prices, codes and product availability can change.']
    for topic,rows in sorted(grp(articles,'topic').items()):
        articles_md+=['## '+topic,table(['Published','Article','What it covers','Projects'],[(a['date'],link(a['title'],a['url']),a['takeaway'],' '.join(card(by_id[x['project_id']]) for x in alinks[a['url']]) or 'No link') for a in rows])]
    add('docs/articles.md',articles_md)
    storypage=[home,'# Field stories','The publication date can differ from completion. Stories may describe the same work as a portfolio record. Count projects by verified project ID only.']
    for row in d['stories']:
        storypage+=['## '+row['title'],' · '.join(x for x in [row['city'],row['date'],card(by_id[row['project_id']]) if row['project_id'] else None] if x),
                    row['scope']+' '+link('Full article',row['url'])]
    add('docs/stories.md',storypage)
    company=[home,'# Screen Factory Florida','The state and accreditation records below link to the organizations that maintain them. The service process and experience figures come from Screen Factory Florida.']
    for row in d['company']:
        company+=['## '+row['title'],row['detail']+' '+link('Source',row['url'])]
    add('docs/company.md',company)
    rev=[home,'# Ratings and customer experience','The platform figures are separate snapshots. Trustindex combines reviews from several platforms, so adding the totals would double count customers. BBB’s letter grade is separate from customer star ratings.',
         table(['Source','Rating','Reviews','Checked','What the figure covers'],[(link(x['platform'],x['url']),x['score'] or 'See source',x['review_count'] or 'See source',x['checked_on'],x['detail']) for x in d['reputation']]),
         '## Feedback by topic','The following entries summarize selected experiences in our own words. They reflect individual experiences. The source links point to public review feeds, which can change. Only explicitly identified dates and locations are included.']
    for topic,group in sorted(grp(d['reviews'],'topic').items()):
        rev+=['### '+topic,'\n'.join('- '+x['summary']+' '+link(' · '.join(filter(None,[x['platform'],x['date'],x['city']])),x['url']) for x in group)]
    add('docs/reviews.md',rev)
    OUT['exports/manifest.json']=dump({'latest_check':date_checked,'publisher':'Screen Factory Florida','datasets':[{'name':name,'records':len(d[name]),'fields':SCHEMA[name]} for name in d]})
    return d

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--check',action='store_true',help='Compare without writing')
    args=cli.parse_args()
    data=render()
    for path,content in OUT.items():
        file=ROOT/path
        if args.check:
            check(file.is_file() and file.read_text(encoding='utf8')==content,'Rebuild '+path)
        else:
            file.parent.mkdir(exist_ok=True,parents=True)
            file.write_text(content,encoding='utf8',newline='\n')
    for file in list((ROOT/'docs').rglob('*.md'))+list((ROOT/'exports').glob('*.json')):
        if file.name not in {'materials.md','methodology.md'}:
            check(file.relative_to(ROOT).as_posix() in OUT,'Check obsolete file '+str(file))
    for file in ROOT.rglob('*.md'):
        for url in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding='utf8')):
            if url.startswith('https://'):
                continue
            dest=(file.parent/url.split('#')[0]).resolve()
            check(dest.is_relative_to(ROOT) and dest.exists(),f'{file.name}: broken link {url}')
    print('Checked '+str(len(OUT))+' generated files. '+', '.join(f'{n} {len(data[n])}' for n in data))

if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,csv.Error,KeyError,TypeError) as exc:
        sys.exit(str(exc))
