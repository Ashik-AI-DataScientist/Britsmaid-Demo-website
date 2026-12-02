# Britsmaid website SEO and interface review

Reviewed and updated locally on 2 December 2026. The public website and Flask admin are the scope of this update. The separate mobile app and its Render deployment were not changed or connected.

## What changed

- Shorter homepage with a clear owner/guest choice, three service summaries, real villa cards, a compact feedback invitation, About copy and the existing anonymous calculator.
- Preserved the premium villa hero photograph and the transparent logo. Retained subtle pointer motion with a still presentation on touch devices and reduced-motion settings.
- Unified public navigation, colour palette, spacing, form controls, keyboard focus and mobile navigation. Added a skip link and one main landmark per page.
- Self-hosted Inter and Fraunces font files with their open-font licences, including the admin typography. Public pages no longer depend on Google Fonts requests.
- Added distinct property-management, Airbnb-management and short-term-rental service content, with useful FAQs and internal links. The existing `/property-management.html` address remains valid.
- Improved search titles and descriptions, social sharing metadata, canonical URLs, structured data, service-page discovery and sitemap coverage. Retained owner-written property SEO; only known truncated starter descriptions and starter titles receive improved defaults.
- Kept preview/staging protection: with no final site origin configured, HTML remains noindex, robots blocks crawling and the sitemap is empty. Admin, APIs, feedback and error responses remain excluded from indexing appropriately. Robots rules are not access controls.
- Added a property-specific WhatsApp link that works without JavaScript. With JavaScript, it carries the entered dates, guest count and notes. Saved enquiries still enter Bookings, with an explicit second click to send via WhatsApp/email.
- If online saving fails or times out, offer WhatsApp/email drafts without pretending the enquiry was saved. Server validation failures still require correction. Drafts never contain guest ID documents.
- Added complete-gallery expansion and retained the keyboard-operated photo viewer. Cleaned duplicate starter description sections and badly joined distance labels without changing stored property data.
- Preserved the calculator-to-proposal prefill, CRM submissions, reviews, private guest documents, admin controls and calendar features.
- Updated both static exporters to include the new service pages. Public showcases remain noindex and are not a production backend.

## Search intent and page mapping

| Visitor need | Primary page | Relevant search topics |
| --- | --- | --- |
| An owner seeking a manager | `/property-management.html` | Property management Kerala; villa management; holiday home management; property management Kochi and Thrissur |
| An owner seeking hosting support | `/airbnb-management.html` | Airbnb management Kerala; Airbnb property manager; hosting and guest communication support |
| An owner considering short stays | `/short-term-rental-management.html` | Short term rental management Kerala; vacation rental management; holiday rental operations |
| A guest looking for an actual stay | `/stay.html` | Private villas Kochi; Kerala villa stays; entire-home accommodation |
| An Aluva stay | `/stays/aluva-villa` | Aluva villa near Rajagiri Hospital; private four-bedroom villa; eight-guest villa |
| A Kumbalangi stay | `/stays/kumbalangi-villa` | Divya Villa Kumbalangi Kochi; four-bedroom AC villa; private group stay |
| An owner ready to contact the team | `/partner-with-us.html` | Kerala property management proposal; list a villa for management |

These are relevant content targets, not measured search volumes or guaranteed rankings. Current coverage wording reflects the supplied Kochi/Thrissur information and welcomes enquiries across Kerala. No new operating locations, offices, reviews, ratings or financial claims have been invented.

## Verification

The homepage measures 3,453 pixels at a 1,440 × 900 viewport (about 3.84 screens) with the current two published villas and no approved reviews. New content or an expanded calculator result can increase this height.

Final run: 29 Python checks passed and 9 booking-client cases passed. Public responsive checks covered 390, 768 and 1440 pixel viewport widths. The regenerated GitHub Pages showcase is available locally in `docs/`; it has not been pushed or deployed.

- Existing isolated Python tests cover CMS publishing/archiving, access control, escaping, uploads, settings, property-scoped review ratings and moderation, CRM enquiries/consent, private guest documents, bookings and conflicts, payment-link placeholders, calendar parsing/import/export and static export safety.
- Additional public-page checks cover unique titles, metadata, valid JSON-LD, canonicals, published sitemap entries, noindex behaviour, internal links/assets, self-hosted font files and property-specific WhatsApp links without JavaScript.
- Client tests exercise real booking scripts with a simulated DOM/network: successful saved drafts, network failure, timeout, non-JSON outage, validation error, email selection, edited answers invalidating old links, reversed dates and absent contact details. These do not contact WhatsApp, email or a live service.
- Browser checks use an isolated database at port 8018: full gallery and viewer navigation, saved booking draft contents, anonymous calculator, dismissible proposal invitation, permanent proposal button, prefilled location/bedrooms/pool, submitted enquiry appearing in CRM and access to all eight admin tabs.
- Responsive checks inspect main public pages at mobile, tablet and desktop widths for horizontal overflow, broken images and heading count. These are browser viewport checks, not a claim of physical-device certification or a complete accessibility audit.
- No messages were sent, no OTA feeds were fetched for testing, and no synthetic enquiries were written into the real local database.

Run the checks with a Python environment containing `requirements.txt`:

```powershell
python -m unittest discover -s tests -p 'test_*.py' -v
node tests/test_booking_client.cjs
```

## Required when publishing the real site

1. Deploy the complete Flask application to the intended production host with HTTPS, persistent storage, secrets and backups. GitHub Pages can show the static showcase only.
2. Confirm the canonical business website origin, including the chosen `www` or non-`www` version. Set that origin in Admin → Website & SEO. Do not set it on a public staging copy merely to make it indexable.
3. Check the production homepage and property pages have the correct canonical tags and no accidental noindex header. Check `robots.txt` and `sitemap.xml` at the live domain. Keep admin, APIs, private media, capability links and test copies protected.
4. Add the domain to the business-owned Google Search Console account, complete its requested DNS verification and submit the sitemap. Verify the real pages in URL Inspection and Google Rich Results Test. Structured data does not guarantee a rich result.
5. Confirm the legal business name and any genuine business address, hours, public profiles and location information before adding them. Maintain an eligible, accurate Google Business Profile; do not invent branch addresses or duplicate service-area profiles.
6. Review mobile performance against the live host using PageSpeed Insights. Local measurements do not establish production Core Web Vitals. Optimise future uploaded photographs and keep descriptive alt text meaningful.
7. Google Analytics is not installed. If wanted, provide a business-owned measurement ID and implement optional analytics through the consent controls; never send form answers, contact details, booking references or ID information into analytics.
8. Email alerts, Google Sheets/Zoho transfers, payment processing and app–website data synchronisation remain separate integrations. A custom domain or iCal link does not connect the app and website databases. A future shared API must enforce role access and a single authoritative booking/property record.

## Official references

- [Google Search Essentials](https://developers.google.com/search/docs/essentials)
- [Google SEO Starter Guide](https://developers.google.com/search/docs/fundamentals/seo-starter-guide)
- [Helpful people-first content](https://developers.google.com/search/docs/fundamentals/creating-helpful-content)
- [Organization structured data](https://developers.google.com/search/docs/appearance/structured-data/organization)
- [Vacation rental structured data and eligibility](https://developers.google.com/search/docs/appearance/structured-data/vacation-rental)

The site uses honest Organization, Service, ItemList, LodgingBusiness/Accommodation and breadcrumb descriptions where applicable. It does not claim eligibility for Google's restricted vacation-rental integration, invent geographic coordinates or publish unverified aggregate ratings in structured data.
