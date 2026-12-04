"""Public SEO and navigation regression checks, using the isolated CMS database."""
import json
import re
import unittest
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
import test_cms as baseline
cms=baseline.cms

class Elements(HTMLParser):
    def __init__(self,source):
        super().__init__();self.tags=[];self.feed(source)
    def handle_starttag(self,tag,attrs):self.tags.append((tag,dict(attrs)))

class SearchAndUI(unittest.TestCase):
    def test_hero_is_prioritised_and_public_logo_is_small(self):
        source=self.client.get('/').text
        self.assertIn('as="image" fetchpriority="high" href="/assets/premium-villa-with-pool.webp"',source)
        self.assertIn('src="/assets/britsmaid-mark.webp"',source)
        response=self.client.get('/assets/britsmaid-mark.webp')
        self.assertEqual(response.status_code,200);self.assertLess(len(response.data),20000);response.close()

    def test_readable_property_photos_preserve_originals_and_reject_unlisted_files(self):
        with cms.app.app_context():p=cms.property_rows()[0]
        photo=p['photos'][0];alias=cms.public_photo_url(p,photo)
        self.assertIn('/property-photos/'+p['slug']+'/',alias)
        aliased=self.client.get(alias);original=self.client.get(photo['url'],follow_redirects=True)
        self.assertEqual(aliased.status_code,200)
        self.assertEqual(aliased.data,original.data)
        aliased.close();original.close()
        self.assertIn(alias,self.client.get('/stays/'+p['slug']).text)
        self.assertEqual(self.client.get('/property-photos/'+p['slug']+'/private-id.webp').status_code,404)
        self.assertEqual(self.client.get(alias.replace(p['slug'],'unpublished-property',1)).status_code,404)
        for old,new in [('interior.jpg','holiday-home-living-space.jpg'),('villa-exterior.jpg','premium-villa-with-pool.jpg')]:
            response=self.client.get('/assets/'+old)
            self.assertEqual(response.status_code,301)
            self.assertEqual(response.headers['Location'],'/assets/'+new)
            response=self.client.get(response.headers['Location']);self.assertEqual(response.status_code,200);response.close()
    def test_daily_rental_search_intent_has_content_and_internal_link(self):
        page=self.client.get('/short-term-rental-management.html').text
        self.assertIn('Daily Rental Management Kerala',page)
        self.assertIn('Do you provide daily rental management in Kerala?',page)
        self.assertIn('daily rental management',self.client.get('/').text)
        self.assertIn('Short-term &amp; daily rentals',self.client.get('/').text)

    def test_owner_homecoming_is_concise_linked_and_scoped_to_management(self):
        home=self.client.get('/').text
        self.assertEqual(home.count('id="owner-use"'),1)
        self.assertLess(home.index('id="owner-use"'),home.index('id="stay"'))
        self.assertIn('28 days of owner use each year',home)
        self.assertIn('href="/nri-property-management-kerala.html"',home)
        management=self.client.get('/property-management.html').text
        self.assertIn('id="owner-use"',management)
        self.assertIn('Can I stay in my own home when I return to Kerala?',management)
        self.assertIn('preparation or utility charges',management)
        self.assertNotIn('id="owner-use"',self.client.get('/airbnb-management.html').text)
        self.assertIn('NRI Owners',management)
        self.assertIn('sizes="(max-width: 760px) 100vw, 48vw"',home)
        self.assertIn('Homecoming inspiration',home)
    def test_nri_page_prioritises_owner_questions_and_proposals(self):
        self.origin()
        source=self.client.get('/nri-property-management-kerala.html').text
        self.assertIn('NRI property management in Kerala',source)
        self.assertIn('28 days of owner use',source)
        self.assertIn('Can you assess a vacant home for short-term rentals?',source)
        self.assertIn('Get my tailored proposal',source)
        self.assertIn('https://britsmaid.example/nri-property-management-kerala.html',source)
        self.assertIn('/nri-property-management-kerala.html',self.client.get('/sitemap.xml').text)

    def test_card_highlights_and_calculator_word_spacing(self):
        property_data = dict(slug='features-test', name='Feature test', location='Kerala',
                             bedrooms=4, guests=8, bathrooms=4, photos=[],
                             amenities=['Feature '+str(n) for n in range(1,9)])
        with cms.app.test_request_context('/'):
            from flask import render_template
            card = render_template('cards.html', properties=[property_data])
        self.assertIn('Feature 6', card)
        self.assertNotIn('Feature 7', card)
        self.assertIn('+2 more', card)
        for path in ['/', '/partner-with-us.html']:
            source = self.client.get(path).text
            self.assertIn('What could your home earn?</h2>', source)
            self.assertNotIn('What could your<br>', source)

    def setUp(self):
        self.client=cms.app.test_client()
        with cms.app.app_context():
            cms.db().execute("DELETE FROM settings WHERE key='site_url'");cms.db().commit()
    def origin(self):
        with cms.app.app_context():
            cms.db().execute("INSERT OR REPLACE INTO settings(key,value) VALUES('site_url',?)",(json.dumps('https://britsmaid.example'),));cms.db().commit()
    def test_service_pages_are_unique_crawlable_and_linked(self):
        titles=[]
        for name in cms.SERVICE_PAGES:
            response=self.client.get('/'+name)
            self.assertEqual(response.status_code,200)
            self.assertEqual(len(re.findall(r'<h1\b',response.text)),1)
            title=re.search(r'<title>(.*?)</title>',response.text).group(1)
            titles.append(title);self.assertLessEqual(len(title),70)
            self.assertIn('Kerala',response.text)
            self.assertIn('Get my tailored proposal',response.text)
            self.assertIn('Property management' if name=='property-management.html' else 'management',response.text)
            self.assertIn('/'+name,self.client.get('/').text)
        self.assertEqual(len(set(titles)),len(titles))
    def test_management_scope_owner_reporting_and_property_options(self):
        home=self.client.get('/').text
        self.assertIn('live income',home.lower())
        for path in ['/property-management.html','/airbnb-management.html','/short-term-rental-management.html','/partner-with-us.html']:
            source=self.client.get(path).text
            self.assertEqual(source.count('id="owner-app"'),1)
            for phrase in ['additional revenue','taxes','charges','synchronised calendar','before-and-after']:
                self.assertIn(phrase,source.lower(),(path,phrase))
            self.assertIn('agreed payout schedule',source)
            self.assertEqual(len(re.findall(r'<h1\b',source)),1)
        proposal=self.client.get('/partner-with-us.html').text
        self.assertIn('<option>Farm stay</option>',proposal)
        self.assertIn('<option>Resort</option>',proposal)
        self.assertIn('name="bedrooms" required min="1" max="500"',proposal)
    def test_canonicals_sitemap_and_private_indexing(self):
        self.origin()
        for path in ['/','/index.html','/stay.html',*('/'+p for p in cms.SERVICE_PAGES),'/stays/aluva-villa']:
            response=self.client.get(path+'?utm_source=test')
            self.assertNotIn('X-Robots-Tag',response.headers)
            canonical=re.search(r'<link rel="canonical" href="([^"]+)"',response.text).group(1)
            self.assertEqual(canonical,'https://britsmaid.example'+('/' if path=='/index.html' else path))
            self.assertEqual(len(re.findall(r'<meta name="description"',response.text)),1)
            self.assertIn('twitter:card',response.text)
            for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>',response.text,re.S):json.loads(raw)
        for name in cms.SERVICE_PAGES:self.assertIn('/'+name,self.client.get('/sitemap.xml').text)
        for path in ['/feedback','/missing-page','/admin','/api/properties']:
            self.assertIn('noindex',self.client.get(path).headers.get('X-Robots-Tag',''))
        self.assertIn('Disallow: /calendar/',self.client.get('/robots.txt').text)
    def test_preview_remains_noindex(self):
        self.assertIn('noindex',self.client.get('/').headers['X-Robots-Tag'])
        self.assertEqual(self.client.get('/robots.txt').text,'User-agent: *\nDisallow: /\n')
        self.assertNotIn('<loc>',self.client.get('/sitemap.xml').text)
    def test_property_sitemap_images_modified_dates_and_private_routes(self):
        import xml.etree.ElementTree as ET
        self.origin()
        root=ET.fromstring(self.client.get('/sitemap.xml').text)
        ns={'s':'http://www.sitemaps.org/schemas/sitemap/0.9','i':'http://www.google.com/schemas/sitemap-image/1.1'}
        listings=[x for x in root.findall('s:url',ns) if '/stays/' in x.find('s:loc',ns).text]
        self.assertTrue(listings)
        for listing in listings:
            self.assertTrue(listing.find('s:lastmod',ns).text)
            self.assertTrue(listing.findall('i:image/i:loc',ns))
        for path in ['/calendar/invalid.ics','/health']:
            self.assertIn('noindex',self.client.get(path).headers.get('X-Robots-Tag',''))
    def test_public_links_and_self_hosted_fonts(self):
        paths=['/','/stay.html',*('/'+p for p in cms.SERVICE_PAGES),'/partner-with-us.html','/sell-your-property.html','/stays/aluva-villa','/stays/kumbalangi-villa']
        checked=set()
        for path in paths:
            source=self.client.get(path).text
            self.assertNotIn('fonts.googleapis.com',source)
            self.assertNotIn('fonts.gstatic.com',source)
            self.assertIn('Skip to content',source)
            self.assertEqual(source.count('id="main-content"'),1)
            self.assertIn('/assets/professional.css',source)
            for tag,attrs in Elements(source).tags:
                target=attrs.get('href') or attrs.get('src','')
                if not target.startswith('/') or target.startswith('//'):continue
                route=urlsplit(target).path
                if route in checked:continue
                response=self.client.get(route,follow_redirects=True)
                self.assertEqual(response.status_code,200,(path,target,response.status_code))
                response.close();checked.add(route)
        response=self.client.get('/assets/fonts/fonts.css');font_css=response.text;response.close()
        for filename in re.findall(r'url\(\./([^)]+)\)',font_css):
            response=self.client.get('/assets/fonts/'+filename)
            self.assertEqual(response.status_code,200);response.close()
    def test_villa_whatsapp_is_property_specific_without_javascript(self):
        with cms.app.app_context():
            names={p['slug']:p['name'] for p in cms.property_rows(True)}
            whatsapp=cms.settings()['whatsapp']
        for slug in ('aluva-villa','kumbalangi-villa'):
            name=names[slug]
            source=self.client.get('/stays/'+slug).text
            links=[a['href'] for tag,a in Elements(source).tags if tag=='a' and 'data-property-whatsapp' in a]
            self.assertEqual(len(links),2)
            for link in links:
                self.assertIn('wa.me/'+whatsapp,link)
                self.assertIn(name,parse_qs(urlsplit(link).query)['text'][0])
            self.assertIn('aria-controls="villa-photographs"',source)
            self.assertIn('fetchpriority="high"',source)
            self.assertNotIn('ILLUSTRATIVE IMAGE',source)

if __name__=='__main__':unittest.main(verbosity=2)
