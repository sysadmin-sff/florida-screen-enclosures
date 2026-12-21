"""End-to-end tests on a disposable copy. No public site, repository or credentials needed."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync
from test_projects import HTML, URL
from test_prices import _MARKUP, _URL

STAMP = '2025-08-04T12:00:00'
POST = 'https://screen-factory-florida.com/blog/choosing-a-test-screen/'


def inventory_fixture():
    records = {
        'projects':{'902':{'link':URL}},
        'posts':{'903':{'link':POST,'date':STAMP,'title':{'rendered':'Choosing screen mesh for a sample patio'}}},
        'pages':{},
        'services':{sync.fingerprint(_URL):{'link':_URL}}
    }
    stamps = {k:{i:([STAMP,STAMP,sync.fingerprint(v['link'])] if k in ('projects','posts') else STAMP)
               for i,v in group.items()} for k,group in records.items()}
    return records,stamps


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'catalog'
        for folder in ('sync','tools','assets','templates','data','docs','exports'):
            shutil.copytree(sync.ROOT/folder,self.path/folder)
        for file in ('README.md','CONTRIBUTING.md','index.html'):
            shutil.copyfile(sync.ROOT/file,self.path/file)
        self.before = sync.read_tables(self.path)
        self.state = self.path/'sync/tracked.json'
        self.records,self.stamps = inventory_fixture()
        self.state.write_text(json.dumps({k:{} for k in self.stamps}))
        self.summary = self.path.parent/'review.md'

    def simulate(self,project=HTML,write=True):
        def fetch(url):
            return {URL:project,_URL:_MARKUP}[url],{}
        with patch.object(sync,'inventory',return_value=(self.records,self.stamps)):
            with contextlib.redirect_stdout(io.StringIO()):
                sync.run(root=self.path,fetch=fetch,write=write,summary=self.summary)

    def test_add_rebuild_repeat_reprice_and_preserve(self):
        # The fixture is fictional. Avoid collisions if the live catalog grows.
        if any(p['project_id']=='9001' for p in self.before['projects']):
            self.skipTest('Update fictional fixture ID')
        self.simulate(write=False)
        self.assertEqual(sync.read_tables(self.path),self.before)
        self.simulate()
        after=sync.read_tables(self.path)
        self.assertEqual(len(after['projects']),len(self.before['projects'])+1)
        self.assertEqual(len(after['articles']),len(self.before['articles'])+1)
        self.assertTrue((self.path/'docs/projects/9001.md').exists())
        self.assertTrue(any(x['url']==POST for x in after['articles']))
        self.assertTrue(any(x['url']==_URL and x['low_usd']=='121' for x in after['prices']))
        sample=(self.path/'index.html').read_text()
        self.assertIn(POST,sample)
        self.assertNotIn('123 Example Road',sample)
        self.assertNotIn('Example Family',sample)
        self.simulate()
        self.assertEqual(sync.read_tables(self.path),after)
        self.stamps['projects']['902'][0]='2025-08-06T14:00:00'
        self.simulate(HTML.replace('15,000','16,000'))
        current=sync.read_tables(self.path)
        matching=[p for p in current['projects'] if p['project_id']=='9001']
        self.assertEqual(len(matching),1)
        self.assertEqual(matching[0]['approx_value_usd'],'16000')
        self.stamps['projects']={}
        self.simulate()
        self.assertEqual(sync.read_tables(self.path),current)
        self.assertIn('disappeared',self.summary.read_text())

    def test_review_instead_of_import(self):
        self.records['posts']['903']['title']['rendered']='Contact sample@example.invalid'
        self.simulate(HTML.replace('cost $15,000','cost $32,000'))
        d=sync.read_tables(self.path)
        self.assertEqual(d['projects'],self.before['projects'])
        self.assertEqual(d['articles'],self.before['articles'])
        self.assertNotIn('@example',self.summary.read_text())
        self.assertEqual(len(sync.read_csv(self.path/'sync/review.csv')),2)
        self.simulate()
        self.assertEqual(len(sync.read_csv(self.path/'sync/review.csv')),2)

    def test_mass_removal(self):
        old=deepcopy(self.stamps)
        old['projects'].update({str(n):['old'] for n in range(6)})
        self.state.write_text(json.dumps(old))
        with self.assertRaises(sync.SourceFailure):
            self.simulate()
        self.assertEqual(json.loads(self.state.read_text()),old)
        self.assertEqual(sync.read_tables(self.path),self.before)

    def test_pagination_and_duplicate_protection(self):
        def fixture(url,duplicate=False):
            p='&page=2' in url and not duplicate
            item={'id':2 if p else 1, 'status':'publish', 'modified_gmt':STAMP,
                  'link':sync.SITE+('blog/b/' if p else 'blog/a/')}
            return json.dumps([item]),{'X-WP-TotalPages':2,'X-WP-Total':2}
        self.assertEqual(len(sync.wp('posts',fixture)),2)
        with self.assertRaises(sync.SourceFailure):
            sync.wp('posts',lambda u:fixture(u,True))

    def test_no_fetch_of_external_urls(self):
        for url in ('https://screen-factory-florida.com.example.invalid/', 'http://example.invalid/'):
            with self.assertRaises(sync.SourceFailure):
                sync.get(url)

if __name__=='__main__':
    unittest.main()
