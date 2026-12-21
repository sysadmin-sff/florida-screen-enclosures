"""Read only published numeric ranges from one recognized SFF service table."""
from decimal import Decimal as _Decimal
from html.parser import HTMLParser as _HTMLParser
import re as _re

__all__ = ["parse_prices"]

# Service -> URL stem, first column, and exact source label -> (CSV option, unit).
_TABLES = {
    'Pool enclosures': ('screen-pool-enclosures', 'Tier', {
        'Standard Pool Cage': ('Standard pool cage', 'sq ft'),
        'Premium Pool Cage': ('Premium pool cage', 'sq ft'),
        'Pool Cage with solid roof': ('Pool cage with solid roof', 'sq ft'),
        'Pool Cage Rescreening': ('Pool cage rescreening', 'sq ft'),
    }),
    'Screen lanais': ('screen-lanai', 'Tier', {
        'Standard Screen Lanai': ('Standard lanai', 'sq ft'),
        'Mid-Range Screen Lanai': ('Mid-range lanai', 'sq ft'),
        'Premium Screen Lanai': ('Premium lanai', 'sq ft'),
    }),
    'Patio enclosures': ('patio-enclosures', 'Tier', {
        'Standard Patio Enclosure': ('Standard patio', 'sq ft'),
        'Mid-Range Patio Enclosure': ('Mid-range patio', 'sq ft'),
        'Premium Patio Enclosure': ('Premium patio', 'sq ft'),
    }),
    'Custom screen enclosures': ('custom-screen-enclosures', 'System type', {
        'Standard Screen Enclosure': ('Standard enclosure', 'sq ft'),
        'Premium Screen Enclosure': ('Premium enclosure', 'sq ft'),
        'Screen Lanai': ('Screen lanai', 'sq ft'),
        'Patio Enclosures': ('Patio enclosure', 'sq ft'),
    }),
    'Rescreening': ('rescreening', 'Repair Type', {
        'Standard Mesh Rescreening': ('Standard mesh', 'sq ft'),
        'Premium Mesh Rescreening': ('Premium mesh', 'sq ft'),
        'Full Pool Cage Rescreening': ('Full pool cage', 'project'),
        'Partial Rescreening': ('Selected panels', 'panel'),
    }),
    'Motorized screens': ('motorized-screens', 'System type', {
        'Single Opening': ('Single opening', 'system'),
        'Patio System': ('Patio system', 'system'),
        'Full Lanai System': ('Full lanai system', 'system'),
        'Garage Screen': ('Garage screen', 'system'),
    }),
    'Hurricane screens': ('hurricane-rated-motorized-screens', 'System type', {
        'Hurricane Screen (Manual)': ('Manual hurricane screen', 'sq ft'),
        'Hurricane Screen (Motorized)': ('Motorized hurricane screen', 'sq ft'),
    }),
    'Hurricane shutters': ('hurricane-shutters', 'System type', {
        'Storm Panels': ('Storm panels', 'sq ft'),
        'Bahama & Colonial Shutters': ('Bahama and Colonial shutters', 'sq ft'),
        'Roll Shutters (Manual)': ('Manual roll shutter', 'sq ft'),
        'Roll Shutters (Motorized)': ('Motorized roll shutter', 'sq ft'),
    }),
    'Roll-down shutters': ('roll-down-shutters', 'System type', {
        'Roll-Down Shutters (Manual)': ('Manual roll-down', 'sq ft'),
        'Roll-Down Shutters (Motorized)': ('Motorized roll-down', 'sq ft'),
    }),
    'Bahama shutters': ('bahama-shutters', 'System type', {
        'Decorative Bahama Shutters': ('Decorative Bahama', 'sq ft'),
        'Hurricane-Rated Bahama Shutters': ('Hurricane-rated Bahama', 'sq ft'),
    }),
    'Colonial shutters': ('colonial-shutters', 'System type', {
        'Decorative Colonial Shutters': ('Decorative Colonial', 'sq ft'),
        'Hurricane-Rated Colonial Shutters': ('Hurricane-rated Colonial', 'sq ft'),
    }),
    'Storm panels': ('storm-panels', 'System type', {
        'Aluminum Storm Panels': ('Aluminum panels', 'sq ft'),
        'Steel Storm Panels': ('Steel panels', 'sq ft'),
        'Clear (Polycarbonate) Storm Panels': ('Clear panels', 'sq ft'),
    }),
}


def _require(ok):
    if not ok:
        raise ValueError("Service price source requires manual review")


def _clean(text):
    return " ".join(text.split()).casefold()


class _Tables(_HTMLParser):
    """Keep only table cells. Never copy HTML or source prose into a record."""

    def __init__(self):
        super().__init__()
        self.canonical = []
        self.tables = []
        self.table = self.row = self.cell = None
        self.page = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.page = True
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonical.append(a.get("href"))
        if tag == "table":
            _require(self.table is None)
            self.table = []
        elif self.table is not None:
            if tag == "tr":
                _require(self.row is None)
                self.row = []
            elif tag in ("td", "th"):
                _require(self.row is not None and self.cell is None)
                _require(a.get("rowspan", "1") == a.get("colspan", "1") == "1")
                self.cell = []
            elif tag in ("br", "p") and self.cell is not None:
                self.cell.append(" ")

    def handle_endtag(self, tag):
        if self.table is None:
            return
        if tag in ("td", "th"):
            _require(self.cell is not None and self.row is not None)
            self.row.append(_clean("".join(self.cell)))
            self.cell = None
        elif tag == "tr":
            _require(self.row is not None and self.cell is None)
            self.table.append(self.row)
            self.row = None
        elif tag == "table":
            _require(self.row is None and self.cell is None)
            self.tables.append(self.table)
            self.table = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


_NUMBER = r"((?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|0|[1-9][0-9]*)(?:\.[0-9]{1,2})?)"
_RANGE = _re.compile(r"\$" + _NUMBER + r"\s*[-–]\s*\$" + _NUMBER +
                     r"(\+?)\s*(?:/\s*(panel|sq ft))?")


def _amounts(text, unit):
    match = _RANGE.fullmatch(text)
    _require(match is not None and len(text) < 64)
    lo, hi, plus, suffix = match.groups()
    _require(suffix == (None if unit in ("system", "project") else unit))
    amounts = [_Decimal(v.replace(",", "")) for v in (lo, hi)]
    _require(0 < amounts[0] < amounts[1] < 1_000_000)
    low, high = (format(v.normalize(), "f") for v in amounts)
    return low, high, "range-plus" if plus else "range"


def parse_prices(html_text: str, rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Validate the complete service table and return copies in the original CSV order."""
    _require(rows and isinstance(html_text, str))
    try:
        city, service, url = (rows[0][k] for k in ("city", "service", "url"))
        _require(service in _TABLES and city)
        slug, header, labels = _TABLES[service]
        suffix = "" if city == "Florida" else "-" + _re.sub("[^a-z0-9]+", "-", city.lower())
        _require(url == f"https://screen-factory-florida.com/{slug}{suffix}/")
        _require(len(rows) == len(labels))
        reader = _Tables()
        reader.feed(html_text)
        reader.close()
        _require(reader.table is None and len(reader.tables) == 1)
        if reader.page or reader.canonical:
            _require(reader.canonical == [url])
        table = reader.tables[0]
        _require(len(table) == len(labels) + 1)
        _require(table[0] == [_clean(header), "price range", "includes"])
        expected = {_clean(k): v for k, v in labels.items()}
        result = {}
        for cells in table[1:]:
            _require(len(cells) == 3 and all(cells) and cells[0] in expected)
            name, unit = expected[cells[0]]
            _require(name not in result)
            result[name] = unit, _amounts(cells[1], unit)
        output = []
        for row in rows:
            _require((row["city"], row["service"], row["url"]) == (city, service, url))
            unit, (low, high, qualifier) = result.pop(row["option"])
            _require(row["unit"] == unit)
            output.append(dict(row, low_usd=low, high_usd=high, qualifier=qualifier))
        _require(not result)
        return output
    except (KeyError, TypeError, AttributeError, AssertionError, ValueError, ArithmeticError):
        raise ValueError("Service price source requires manual review") from None
