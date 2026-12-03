"""Public export must use real contact handoffs, never simulated delivery."""
import re
import subprocess
import sys
import unittest
from pathlib import Path
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]

class VisibleText(HTMLParser):
    def __init__(self, source):
        super().__init__(); self.parts=[]; self.depth=0; self.feed(source)
    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'): self.depth+=1
    def handle_endtag(self, tag):
        if tag in ('script','style'): self.depth=max(0,self.depth-1)
    def handle_data(self, data):
        if not self.depth: self.parts.append(data)

class PublicReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable,str(ROOT/'cms/export_showcase.py')],cwd=ROOT,check=True,capture_output=True)
    def test_public_pages_have_business_copy_and_no_simulation_adapter(self):
        for path in (ROOT/'docs').rglob('*.html'):
            if 'admin' in path.parts: continue
            source=path.read_text(encoding='utf-8')
            text=' '.join(VisibleText(source).parts)
            self.assertNotRegex(text,re.compile(r'\b(demo|dummy|preview|prototype|placeholder|fictional|sample)\b',re.I),str(path))
            self.assertIn('Britsmaid Property Management Kerala Private Limited',text)
            self.assertNotIn('src="/Britsmaid-Demo-website/assets/showcase.js"',source)
            self.assertIn('assets/contact-site.js',source)
    def test_public_bookings_do_not_claim_server_storage(self):
        source=(ROOT/'docs/stays/aluva-villa/index.html').read_text(encoding='utf-8')
        self.assertIn('data-managed-booking="false"',source)
        self.assertNotIn('Your request is saved for our team',source)
        self.assertNotIn('id="availability-calendar"',source)
        proposal=(ROOT/'docs/partner-with-us.html').read_text(encoding='utf-8')
        self.assertIn('leadEndpoint:null',proposal)
    def test_admin_demonstration_remains_honestly_labelled(self):
        source=(ROOT/'docs/admin/index.html').read_text(encoding='utf-8')
        self.assertIn('assets/showcase.js',source)

if __name__=='__main__': unittest.main()
