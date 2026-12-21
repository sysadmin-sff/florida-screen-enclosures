"""Offline regression tests for project extraction using fictional fixtures."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_page import COLUMNS, parse_project

URL = 'https://screen-factory-florida.com/projects/pool-cage-naples-9001/'
HTML = f"""
<html><head><link rel="canonical" href="{URL}"></head>
<body class="single-projects postid-902"><main>
<h1>Screen Pool Cage (#9001) at 123 Example Road</h1>
<div class="project-detail__tags">
 <div>Screen Pool Enclosure</div>
 <div><img alt="calendar_alt"><span>July 3, 2025</span></div>
 <div><img alt="map_check_alt"><span>Naples, FL</span></div>
 <div><img alt="size_alt"><span>1,344 sq. ft. structure area and 655 sq. ft. footprint</span></div>
</div>
<div class="project-detail__info-price">Project Value: About $15,000</div>
<div class="project-detail__info-text">A pool cage with a hip roof for Example Family.</div>
<p>The completed project cost $15,000, including all work.</p>
</main></body></html>
"""


def read(source=HTML, old=None, url=URL):
    return parse_project(source, 902, url, {'Naples': 'Gulf Coast'}, old)


class TestProjects(unittest.TestCase):
    def test_fields(self):
        row = read()
        self.assertEqual(set(row), set(COLUMNS))
        self.assertEqual(row['project_id'], '9001')
        self.assertEqual(row['completed_on'], '2025-07-03')
        self.assertEqual(row['approx_value_usd'], '15000')
        self.assertEqual(row['structure_sqft'], '1344')
        self.assertEqual(row['footprint_sqft'], '655')
        self.assertNotIn('Example', str(row))

    def test_manual_fields_retained(self):
        old = dict(read(), scope='Approved summary', mesh='Reviewed mesh')
        updated = read(HTML.replace('15,000', '17,000'), old)
        self.assertEqual(updated, dict(old, approx_value_usd='17000'))
        self.assertEqual(old['approx_value_usd'], '15000')
        for k, v in [('project_id','5000'), ('city','Estero'), ('service','Screen repair'),
                     ('completed_on','2024-07-03')]:
            with self.assertRaises(ValueError):
                read(HTML, dict(old, **{k:v}))

    def test_untrusted_fields(self):
        for before, after in [
            ('postid-902', 'postid-403'), ('#9001', '#8080'), ('#9001', '#9001 #9011'),
            ('Naples, FL', 'Unlisted'), ('July 3, 2025', 'July 2025'),
            ('July 3, 2025', 'March 35, 2025'), ('July 3, 2025', 'July 3, 2999'),
            ('About $15,000', '$12,000 plus $3,000'),
            ('cost $15,000', 'cost $18,000'),
            ('a hip roof', 'a hip roof and rescreening'),
            ('a hip roof', 'a hip roof replacement'),
            ('<div>Screen Pool Enclosure', '<div>Screen Lanai</div><div>Screen Pool Enclosure'),
            ('rel="canonical"', 'rel="changed"')
        ]:
            with self.subTest(case=after), self.assertRaises(ValueError):
                read(HTML.replace(before, after))
        for suffix in ['homeowner-name-naples-9001', 'pool-123-example-road-9001', 'pool-naples-9900']:
            url = URL.replace('pool-cage-naples-9001', suffix)
            with self.assertRaises(ValueError):
                read(HTML.replace(URL, url), url=url)


if __name__ == '__main__':
    unittest.main()
