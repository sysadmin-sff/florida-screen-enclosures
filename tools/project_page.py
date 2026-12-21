"""Read only the small, typed subset of a published project used by the catalogue."""
from datetime import date, datetime
from html.parser import HTMLParser
import re

COLUMNS = ("project_id city state market service completed_on approx_value_usd value_basis "
           "dimensions_ft footprint_sqft structure_sqft screen_sqft other_area_sqft mesh scope "
           "construction permit_review installation source_url checked_on").split()
CATEGORIES = {
    "Screen Pool Enclosure": ("Pool enclosure", "Pool replacement", "Pool extension"),
    "Patio Enclosures": ("Patio enclosure", "Patio screens", "Patio extension"),
    "Custom Screen Enclosures": ("Balcony screens", "Patio screens"),
    "Motorized Screens": ("Motorized screens", "Motorized and rescreen"),
    "Screen Lanai": ("Screen lanai",),
    "Screen Repair": ("Screen repair",),
    "Rescreening": ("Rescreening",),
}
SLUG_WORDS = frozenset((
    "screen screens pool cage enclosure enclosures patio motorized picture view mansard lanai footing "
    "two story rescreen balcony wind abatement solar small retractable rescreening giant panoramic "
    "replacement installation rebuild repair new project florida fl roof insulated custom aluminum"
).split())
MONEY = r"(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)"


def require(condition):
    if not condition:
        raise ValueError("Review project source")


def one(items):
    require(len(items) == 1)
    return items[0]


class ProjectHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.bodies = []
        self.stack = []
        self.sections = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get('class') or '').split()
        if tag == 'body':
            self.bodies.append(classes)
        if tag == 'link' and 'canonical' in (attrs.get('rel') or '').split():
            self.canonical.append(attrs.get('href'))
        if tag == 'img':
            for _, block in reversed(self.stack):
                if block and block[0] == 'tag':
                    block[1] = attrs.get('alt')
                    break
        if tag not in ('main', 'div', 'h1', 'p', 'li', 'td', 'section', 'article'):
            return
        key = None
        if tag == 'h1':
            key = 'title'
        elif 'project-detail__tags' in classes:
            key = 'tags'
        elif (self.stack and self.stack[-1][1] and self.stack[-1][1][0] == 'tags'
              and tag == 'div'):
            key = 'tag'
        elif 'project-detail__info-price' in classes:
            key = 'price'
        elif 'project-detail__info-text' in classes:
            key = 'intro'
        elif tag in ('p', 'li', 'td') and any(t == 'main' for t, _ in self.stack):
            key = 'body'
        block = [key, '', []] if key else None
        if block:
            self.sections.append(block)
        self.stack.append((tag, block))

    def handle_data(self, value):
        for _, block in self.stack:
            if block and block[0] != 'tags':
                block[2].append(value)

    def handle_endtag(self, tag):
        if tag not in ('main', 'div', 'h1', 'p', 'li', 'td', 'section', 'article'):
            return
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def fields(self, key, alt=''):
        return [' '.join(''.join(bits).split()) for field, icon, bits in self.sections
                if field == key and icon == alt]


def classify(category, intro):
    """Only assign a new work type where the published scope is sufficiently narrow."""
    intro = intro.lower()
    require(not re.search(r'\b(?:rebuild\w*|replacement|extension|expan\w*|addition|'
                          r'new section|existing (?:pool |patio )?(?:screen )?(?:cage|enclosure)|'
                          r'convers\w*|convert\w*|wind abatement|also added|also installed|'
                          r'combined|upgrade\w*|balcon\w*|reconstruct\w*)\b', intro))
    if category not in ('Rescreening', 'Screen Repair'):
        require(not re.search(r'\b(?:rescreen\w*|re-screen\w*|renew\w*|repair\w*)\b', intro))
    if category != 'Motorized Screens':
        require('motorized' not in intro)
    if category in ('Screen Pool Enclosure', 'Patio Enclosures'):
        require('roof' in intro and re.search(r'\b(?:cage|enclosure)\b', intro))
        require(not re.search(r'\b(?:replac\w*|demoli\w*|remov\w*|rebu\w*)\b', intro))
    elif category == 'Motorized Screens':
        require('motorized' in intro and 'screen' in intro)
    elif category == 'Rescreening':
        require('rescreen' in intro)
    elif category == 'Screen Repair':
        require('repair' in intro)
    elif category == 'Screen Lanai':
        require('lanai' in intro)
    else:
        raise ValueError('Review work type')
    return CATEGORIES[category][0]


def parse_project(html_text, wp_id, url, known_cities, old=None):
    require(type(wp_id) is int and wp_id > 0)
    require(re.fullmatch(r'https://screen-factory-florida\.com/projects/[a-z0-9-]{1,145}/', url))
    doc = ProjectHTML()
    doc.feed(html_text)
    doc.close()
    require(one(doc.canonical) == url)
    classes = one(doc.bodies)
    require('single-projects' in classes and [c for c in classes if c.startswith('postid-')] == [f'postid-{wp_id}'])
    title = one(doc.fields('title'))
    pid = one(re.findall(r'#([1-9]\d{2,5})\b', title))
    require(pid not in {'3189', '4367'})
    suffix = re.search(r'-(\d+)/$', url)
    require(not suffix or suffix[1] == pid)
    city = one(doc.fields('tag', 'map_check_alt')).removesuffix(', FL')
    require(city in known_cities and known_cities[city] in ('Gulf Coast', 'Other Florida'))
    try:
        completed = datetime.strptime(one(doc.fields('tag', 'calendar_alt')), '%B %d, %Y').date()
    except ValueError:
        raise ValueError('Review completion date') from None
    require(date(2000, 1, 1) <= completed <= date.today())
    categories = []
    for key, icon, bits in doc.sections:
        if key == 'tag':
            if icon:
                break
            categories.append(' '.join(''.join(bits).split()))
    category = one(categories)
    require(category in CATEGORIES)
    intro = one(doc.fields('intro'))
    require(intro and len(intro) <= 3000)
    price = one(doc.fields('price'))
    amount = re.fullmatch(r'Project Value:\s*(?:(?:Around|About)\s+)?\$(' + MONEY + ')', price, re.I)
    require(amount)
    value = amount[1].replace(',', '')
    require(100 <= int(value) <= 999999)
    # Ignore unrelated service cards but flag competing amounts in project prose.
    for text in [intro, *doc.fields('body')]:
        for figure in re.findall(r'\$\s*([\d,]+(?:\.\d+)?)', text):
            require(figure.replace(',', '') == value)
    # Existing reviewed links may predate the current slug format.
    if old is None or old['source_url'] != url:
        words = set(url.split('/')[-2].split('-')[:-1])
        city_words = set(city.lower().replace(".", "").replace("'", "").split())
        require(suffix and words and words <= SLUG_WORDS | city_words)
    if old is not None:
        require(old['project_id'] == pid and old['city'] == city and old['market'] == known_cities[city])
        require(old['completed_on'] == completed.isoformat() and old['service'] in CATEGORIES[category])
        require(old['value_basis'] == 'reported project value')
        return dict(old, source_url=url, approx_value_usd=value)

    # Keep new project slugs conservative. No owner names, narrative or street fields.
    service = classify(category, title.split('#')[0] + ' ' + intro)
    area = one(doc.fields('tag', 'size_alt'))
    result = dict.fromkeys(COLUMNS, '')
    result.update(project_id=pid, city=city, state='FL', market=known_cities[city], service=service,
                  completed_on=completed.isoformat(), approx_value_usd=value,
                  value_basis='reported project value', source_url=url,
                  scope=service + ' in ' + city)
    labels = {'footprint_sqft': r'footprint|base area', 'structure_sqft': r'structure area',
              'screen_sqft': r'of screen|screen area'}
    for field, label in labels.items():
        figures = re.findall(r'(?<![\d,.])(' + MONEY + r')\s+sq\.?\s*ft\.?\s+(?:' + label + r')\b', area, re.I)
        if figures:
            number = one(figures).replace(',', '')
            require(int(number) <= 100000)
            result[field] = number
    return result
