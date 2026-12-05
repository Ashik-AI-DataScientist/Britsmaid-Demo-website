"""Britsmaid content manager. Run: python app.py (local); waitress for hosting."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
if (ROOT / '.local-deps').exists():
    sys.path.insert(0, str(ROOT / '.local-deps'))
if (ROOT / '.release-deps').exists():
    sys.path.insert(0, str(ROOT / '.release-deps'))
import argparse
import functools
import hashlib
import html
import io
import json
import mimetypes
import os
import re
import secrets
from review_ratings import rating_value, rating_summary
from seo_content import SERVICE_PAGES, PAGE_META, PUBLIC_PAGES, PROPERTY_META
import sqlite3
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse
from flask import Flask, abort, g, jsonify, redirect, render_template, render_template_string, request, send_from_directory, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import RequestEntityTooLarge
from PIL import Image, ImageOps, UnidentifiedImageError
mimetypes.add_type('image/webp','.webp')
mimetypes.add_type('text/css','.css')
mimetypes.add_type('application/javascript','.js')

DATA = Path(os.environ.get('BRITSMAID_DATA_DIR', ROOT / '.data')).resolve()
DATA.mkdir(parents=True, exist_ok=True)
(DATA / 'uploads').mkdir(exist_ok=True)
PRODUCTION = os.environ.get('BRITSMAID_ENV') == 'production'
if PRODUCTION and os.name!='nt':
    os.umask(0o077)
    os.chmod(DATA,0o700)
if PRODUCTION and len(os.environ.get('SECRET_KEY','')) < 32:
    raise RuntimeError('Production requires a separate SECRET_KEY of at least 32 characters.')
if PRODUCTION and not os.environ.get('BRITSMAID_ID_ENCRYPTION_KEY'):
    raise RuntimeError('Production requires BRITSMAID_ID_ENCRYPTION_KEY; keep a separate secure copy.')
if PRODUCTION and not os.environ.get('BRITSMAID_BACKUP_KEY'):
    raise RuntimeError('Production requires a separate BRITSMAID_BACKUP_KEY and an off-site backup copy.')
if PRODUCTION:
    from backup import key_bytes
    key_bytes(os.environ['BRITSMAID_BACKUP_KEY'])
secret_path = DATA / 'session-secret'
if not secret_path.exists():
    secret_path.write_text(secrets.token_hex(48), encoding='utf-8')
app = Flask(__name__, static_folder=None)
if os.environ.get('BRITSMAID_TRUST_PROXY')=='1':
    app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1,x_host=0)
app.config.update(SECRET_KEY=os.environ.get('SECRET_KEY') or secret_path.read_text().strip(), MAX_CONTENT_LENGTH=24*1024*1024,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=PRODUCTION,
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
# Multipart parsing buffers 64 KiB even when file data is streamed to disk.
# A lower form-memory cap rejects ordinary photos before upload() is reached.
app.config.update(MAX_FORM_MEMORY_SIZE=512000, MAX_FORM_PARTS=80)
if PRODUCTION:
    app.config['TRUSTED_HOSTS'] = [x.strip() for x in os.environ.get('BRITSMAID_ALLOWED_HOSTS','britsmaid.in,www.britsmaid.in').split(',') if x.strip()]
    if os.environ.get('RENDER_EXTERNAL_HOSTNAME'): app.config['TRUSTED_HOSTS'].append(os.environ['RENDER_EXTERNAL_HOSTNAME'])
Image.MAX_IMAGE_PIXELS = 10_000_000
LOGIN_DUMMY_HASH=generate_password_hash(secrets.token_urlsafe(32))
DEFAULT_SETTINGS = dict(site_name='Britsmaid', site_url='', hero_title='Exceptional homes.', hero_emphasis='Expertly cared for.',
    hero_intro='End-to-end hosting and property care across Kerala, from apartments and villas to farm stays and resorts. Trained teams on the ground. Live income, bookings and payout reporting in your owner app.',
    hero_image='/assets/villa-exterior.jpg', whatsapp='919495392697', email='contact@britsmaid.in', phone='+91 94953 92697',
    home_seo_title='Property & Airbnb Management in Kerala | Britsmaid', home_seo_description='End-to-end property management in Kerala for local and NRI homeowners. Guest hosting, housekeeping, maintenance coordination and live owner reporting.',ga_measurement_id=os.environ.get('BRITSMAID_GA_MEASUREMENT_ID','').strip())
if DEFAULT_SETTINGS['ga_measurement_id'] and not re.fullmatch(r'G-[A-Z0-9]{6,20}',DEFAULT_SETTINGS['ga_measurement_id']):
    raise RuntimeError('BRITSMAID_GA_MEASUREMENT_ID must be a valid GA4 Measurement ID.')

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATA / 'britsmaid.sqlite3', timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    if 'db' in g:
        g.db.close()

def settings():
    result={**DEFAULT_SETTINGS, **{r['key']:json.loads(r['value']) for r in db().execute('SELECT * FROM settings')}}
    owner_previous={'home_seo_title':'Property & Holiday Home Management Kerala | Britsmaid','home_seo_description':'End-to-end property management in Kerala for apartments, villas, houses, farm stays and resorts. Cleaning, linen, pool care and live owner reporting.'}
    for key,value in owner_previous.items():
        if result.get(key)==value:result[key]=DEFAULT_SETTINGS[key]
    # Upgrade only the known old starter copy, never replace owner-written content.
    legacy={'hero_intro':'UK-standard hospitality management for villas and holiday homes across Kerala — guest bookings, upkeep and reporting, handled end to end.',
            'home_seo_title':'Britsmaid — Villas & Property Management in Kerala',
            'home_seo_description':'Discover private villas in Aluva and Kumbalangi, Kochi. Thoughtful stays and complete property management in Kerala with Britsmaid.'}
    previous={'hero_intro':'Guest enquiries, housekeeping, property care and clear owner reporting for villas and holiday homes in Kerala. One team to look after the details.','home_seo_description':'Property management, Airbnb hosting support and short-term rental management in Kerala. Explore Britsmaid villas in Kochi or request a tailored owner proposal.'}
    for key,value in previous.items():
        if result.get(key)==value:result[key]=DEFAULT_SETTINGS[key]
    management_previous={'hero_intro':'Guest enquiries, housekeeping and property care across Kerala, with live owner updates through the Britsmaid app. One team to look after the details.','home_seo_description':'Property management, Airbnb hosting and short-term rental management across Kerala. Explore our homes and follow your property, bookings and payouts in the Britsmaid app.','home_seo_title':'Property Management Kerala and Private Villas | Britsmaid'}
    for key,value in management_previous.items():
        if result.get(key)==value:result[key]=DEFAULT_SETTINGS[key]
    for key,value in legacy.items():
        if result.get(key)==value:result[key]=DEFAULT_SETTINGS[key]
    return result

def initialise():
    with app.app_context():
        db().executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS properties(id TEXT PRIMARY KEY,slug TEXT UNIQUE NOT NULL,data TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,property_id TEXT REFERENCES properties(id),data TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY,url TEXT NOT NULL,alt TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,record_id TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS login_attempts(address TEXT PRIMARY KEY,attempts INTEGER,started REAL);
        ''')
        if not db().execute('SELECT 1 FROM admins').fetchone():
            email = os.environ.get('ADMIN_EMAIL', 'owner@britsmaid.local')
            password = os.environ.get('ADMIN_PASSWORD')
            if PRODUCTION and (not password or len(password) < 12 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email)):
                raise RuntimeError('Set ADMIN_EMAIL and ADMIN_PASSWORD (12+ characters) before first production start.')
            if not password:
                password = secrets.token_urlsafe(18)
                (DATA / 'local-login.txt').write_text(f'Local admin URL: http://127.0.0.1:8000/admin\nEmail: {email}\nPassword: {password}\n', encoding='utf-8')
            db().execute('INSERT INTO admins(email,password) VALUES(?,?)', (email.lower(), generate_password_hash(password)))
        if not db().execute('SELECT 1 FROM properties').fetchone():
            seed = json.loads((ROOT / 'cms' / 'seed.json').read_text(encoding='utf-8'))
            for p in seed:
                db().execute('INSERT INTO properties(id,slug,data,updated_at) VALUES(?,?,?,?)', (p['id'],p['slug'],json.dumps(p,ensure_ascii=False),now()))
        db().commit()

def csrf():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']

@app.before_request
def protect_mutations():
    g.csp_nonce=secrets.token_urlsafe(24)
    if request.path=='/admin/login' and request.method=='POST' and (request.content_length or 0)>4096:
        abort(413)
    if request.path.startswith('/admin') and request.method not in ('GET','HEAD','OPTIONS'):
        token = request.headers.get('X-CSRF-Token') or request.form.get('csrf')
        if not token or not secrets.compare_digest(token, session.get('csrf','')):
            abort(403, 'Your session expired. Reload the page and try again.')
        origin = request.headers.get('Origin')
        if origin and origin != request.host_url.rstrip('/'):
            abort(403)
        if request.path.startswith('/admin/api/') and request.is_json and not isinstance(request.get_json(silent=True),dict):
            abort(400)

@app.after_request
def headers(response):
    nonce=getattr(g,'csp_nonce',secrets.token_urlsafe(24))
    if response.content_type.startswith('text/html'):
        source=response.get_data(as_text=True)
        source=re.sub(r'<script\b(?![^>]*\bnonce=)', '<script nonce="'+nonce+'"', source, flags=re.I)
        response.set_data(source)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    response.headers['X-Frame-Options']='SAMEORIGIN'
    response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
    public=not request.path.startswith(('/admin','/api/','/calendar/'))
    analytics=" https://www.googletagmanager.com" if public else ''
    collection=" https://www.google-analytics.com https://region1.google-analytics.com" if public else ''
    response.headers['Content-Security-Policy']=("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; script-src 'self' 'nonce-"+nonce+"'"+analytics+"; connect-src 'self'"+collection+"; frame-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
    response.headers['X-Frame-Options']='DENY'
    if PRODUCTION: response.headers['Strict-Transport-Security']='max-age=31536000'
    if request.path.startswith(('/api/','/calendar/')): response.headers['Cache-Control']='no-store, private'
    if request.path.startswith('/admin'):
        response.headers['Cache-Control']='no-store'
        response.headers['X-Robots-Tag']='noindex, nofollow'
    elif response.content_type.startswith('text/html') and (not settings().get('site_url') or response.status_code>=400 or request.path.startswith(('/feedback','/api/'))):
        response.headers['X-Robots-Tag']='noindex, nofollow'
    elif request.path.startswith(('/api/','/calendar/')) or request.path=='/health':
        response.headers['X-Robots-Tag']='noindex, nofollow'
    return response

def authentication_tag(password,identifier):
    security=app.extensions.get('britsmaid_mfa')
    epoch=security['epoch'](identifier) if security else 0
    material=password+('|mfa:'+str(epoch) if epoch else '')
    return hashlib.sha256(material.encode()).hexdigest()

def admin_required(fn):
    @functools.wraps(fn)
    def wrapped(*args,**kwargs):
        if session.get('admin'):
            account=db().execute('SELECT password FROM admins WHERE id=?',(session['admin'],)).fetchone()
            tag=authentication_tag(account['password'],session['admin']) if account else ''
            if not tag or not secrets.compare_digest(tag,session.get('auth_tag','')): session.clear()
        if not session.get('admin'):
            if request.path.startswith('/admin/api/'):
                abort(401)
            return redirect('/admin/login')
        return fn(*args,**kwargs)
    return wrapped

def record(action, identifier):
    db().execute('INSERT INTO audit_log(actor,action,record_id,created_at) VALUES(?,?,?,?)', (session.get('email','system'),action,identifier,now()))

def property_rows(include_drafts=False):
    rows=[]
    for r in db().execute('SELECT * FROM properties ORDER BY updated_at DESC'):
        p=json.loads(r['data']);p['version']=r['version'];p['updated_at']=r['updated_at']
        if include_drafts or p['status']=='published': rows.append(p)
    return sorted(rows,key=lambda p:(not p.get('featured'),p.get('name','')))

def public_photo_url(p,photo):
    # A readable public alias leaves the stored CMS filename and original URL intact.
    label=re.sub(r'[^a-z0-9]+','-',(photo.get('alt') or p['name']).lower()).strip('-')[:85].rstrip('-') or p['slug']
    key=hashlib.sha256(photo['url'].encode()).hexdigest()[:16]
    return '/property-photos/'+p['slug']+'/'+label+'-'+key+'.webp'

app.jinja_env.globals['public_photo_url']=public_photo_url

def reviews_for(property_id=None, all_reviews=False):
    result=[]
    for row in db().execute('SELECT * FROM reviews ORDER BY updated_at DESC'):
        r=json.loads(row['data']);r['id']=row['id'];r['property_id']=row['property_id']
        try:r['rating']=rating_value(r.get('rating'))
        except ValueError:r['rating']=None
        if (all_reviews or r.get('status')=='published' and r.get('permission') is True) and (not property_id or r['property_id']==property_id and r.get('experience_type','guest')=='guest'): result.append(r)
    return result

def text(value, limit=2000):
    if not isinstance(value,str) or len(value)>limit: raise ValueError('Please shorten the text to the field limit.')
    return value.strip()

def media_url(value):
    if not isinstance(value,str) or not re.fullmatch(r'/(?:assets/[a-zA-Z0-9_./-]+|media/[a-f0-9]+\.webp)',value) or '..' in value:
        raise ValueError('Choose a photo from the media library.')
    if value.startswith('/assets/') and not (ROOT / value.lstrip('/')).is_file(): raise ValueError('Photo does not exist.')
    if value.startswith('/media/') and not (DATA / 'uploads' / value.split('/')[-1]).is_file(): raise ValueError('Photo does not exist.')
    return value

def validate_property(data, existing=None):
    p={k:text(data.get(k,''),limit) for k,limit in [('name',140),('slug',100),('location',200),('summary',400),('description',18000),('seo_title',70),('seo_description',180),('category',60)]}
    if not p['name'] or not p['location'] or not p['summary']: raise ValueError('Name, location and short description are required.')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',p['slug']): raise ValueError('Use a URL name with lowercase letters, numbers and hyphens.')
    if existing and p['slug']!=existing['slug']: raise ValueError('Keep the URL name unchanged to preserve existing links. Use a new listing for a different property.')
    for k,lo,hi in [('bedrooms',1,30),('beds',1,60),('bathrooms',1,30),('guests',1,60)]:
        raw=data.get(k)
        if isinstance(raw,bool) or not str(raw).isdigit() or not lo<=int(raw)<=hi: raise ValueError(f'{k.capitalize()} must be between {lo} and {hi}.')
        p[k]=int(raw)
    raw=data.get('nightly_rate','')
    if raw not in ('',None):
        try: price=float(raw)
        except (ValueError,TypeError): raise ValueError('Enter a valid nightly rate.')
        if not 0<price<=1000000: raise ValueError('Nightly rate must be positive and under 1,000,000.')
        p['nightly_rate']=round(price)
    else: p['nightly_rate']=None
    p['status']=data.get('status','draft')
    if p['status'] not in ('draft','published','archived'): raise ValueError('Choose a valid publication status.')
    p['featured']=bool(data.get('featured'))
    amenities=data.get('amenities',[])
    if not isinstance(amenities,list) or len(amenities)>30: raise ValueError('Use up to 30 amenities.')
    p['amenities']=[text(x,120) for x in amenities if isinstance(x,str) and x.strip()]
    photos=data.get('photos',[])
    if not isinstance(photos,list) or len(photos)>40: raise ValueError('Use up to 40 photos.')
    p['photos']=[{'url':media_url(x.get('url')),'alt':text(x.get('alt',''),220)} for x in photos if isinstance(x,dict)]
    if p['status']=='published' and (not p['photos'] or not p['description'] or any(not x['alt'] for x in p['photos'])):
        raise ValueError('Before publishing, add a full description and at least one photo. Give every photo descriptive alt text.')
    p['id']=existing['id'] if existing else secrets.token_hex(12)
    return p

@app.errorhandler(ValueError)
def invalid(error):
    return jsonify(error=str(error)),400

@app.errorhandler(413)
def too_large(error):
    if request.path=='/admin/api/media':
        return jsonify(error='The photo upload exceeded the server limit. Use a JPEG, PNG or WebP photo; each uploaded file must be under 12 MB.'),413
    return jsonify(error='Upload is too large. Property photos: 12 MB each. Guest IDs: 2 MB each and under 24 MB total.'),413

@app.get('/admin/login')
def login_page():
    if session.get('admin'): return redirect('/admin')
    return render_template('login.html',csrf=csrf(),error=None)

@app.post('/admin/login')
def login():
    address=request.remote_addr or 'unknown'; stamp=time.time()
    db().execute('DELETE FROM login_attempts WHERE started<?',(stamp-86400,))
    row=db().execute('SELECT * FROM login_attempts WHERE address=?',(address,)).fetchone()
    if row and row['attempts']>=8 and stamp-row['started']<900:
        return render_template('login.html',csrf=csrf(),error='Too many attempts. Try again in 15 minutes.'),429
    user=db().execute('SELECT * FROM admins WHERE email=?',(request.form.get('email','').strip().lower(),)).fetchone()
    matched=check_password_hash(user['password'] if user else LOGIN_DUMMY_HASH,request.form.get('password',''))
    if not user or not matched or not app.extensions['britsmaid_mfa']['accept_factor'](user['id'],request.form.get('code','')):
        attempts=row['attempts']+1 if row and stamp-row['started']<900 else 1
        started=row['started'] if attempts>1 else stamp
        db().execute('INSERT OR REPLACE INTO login_attempts VALUES(?,?,?)',(address,attempts,started));db().commit()
        return render_template('login.html',csrf=csrf(),error='Sign-in details or verification code not recognised.'),401
    db().execute('DELETE FROM login_attempts WHERE address=?',(address,));db().commit()
    session.clear();session.permanent=True;session['admin']=user['id'];session['email']=user['email'];session['auth_tag']=authentication_tag(user['password'],user['id']);csrf()
    return redirect('/admin')

@app.post('/admin/logout')
@admin_required
def logout():
    session.clear();return redirect('/admin/login')

@app.get('/admin')
@admin_required
def admin_page():
    return render_template('admin.html',csrf=csrf(),email=session['email'])

@app.get('/admin/api/content')
@admin_required
def content():
    return jsonify(properties=property_rows(True),reviews=reviews_for(all_reviews=True),settings=settings(),
        media=[dict(r) for r in db().execute('SELECT * FROM media ORDER BY created_at DESC')],
        activity=[dict(r) for r in db().execute('SELECT action,record_id,created_at FROM audit_log ORDER BY id DESC LIMIT 20')])

@app.post('/admin/api/properties')
@admin_required
def save_property():
    data=request.get_json(silent=True) or {};existing=None
    if data.get('id'):
        row=db().execute('SELECT * FROM properties WHERE id=?',(data['id'],)).fetchone()
        if not row: abort(404)
        existing=json.loads(row['data'])
        if data.get('version')!=row['version']: return jsonify(error='This property changed in another tab. Reload before editing.'),409
    p=validate_property(data,existing)
    try:
        if existing:
            cur=db().execute('UPDATE properties SET data=?,version=version+1,updated_at=? WHERE id=? AND version=?',(json.dumps(p,ensure_ascii=False),now(),p['id'],data['version']))
            if not cur.rowcount: db().rollback();return jsonify(error='A newer edit exists. Reload before editing.'),409
        else: db().execute('INSERT INTO properties(id,slug,data,updated_at) VALUES(?,?,?,?)',(p['id'],p['slug'],json.dumps(p,ensure_ascii=False),now()))
        record('property '+p['status'],p['id']);db().commit()
    except sqlite3.IntegrityError:
        db().rollback();return jsonify(error='That URL name is already used.'),409
    return jsonify(saved=True,id=p['id'])

@app.post('/admin/api/reviews')
@admin_required
def save_review():
    d=request.get_json(silent=True) or {}; identifier=d.get('id') or secrets.token_hex(12)
    if d.get('id') and not db().execute('SELECT 1 FROM reviews WHERE id=?',(identifier,)).fetchone(): abort(404)
    old=db().execute('SELECT data FROM reviews WHERE id=?',(identifier,)).fetchone()
    r=json.loads(old['data']) if old else {}
    r['rating']=rating_value(d.get('rating',r.get('rating')))
    r.update({k:text(d.get(k,''),limit) for k,limit in [('name',100),('quote',2000),('source',80),('source_url',500),('stay_month',7)]})
    if not r['name'] or not r['quote']: raise ValueError('Guest display name and review text are required.')
    if r['source_url'] and (urlparse(r['source_url']).scheme!='https' or not urlparse(r['source_url']).netloc): raise ValueError('Review source links must use https://.')
    if r['stay_month'] and not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',r['stay_month']): raise ValueError('Choose a valid stay month.')
    r['status']=d.get('status','draft');r['permission']=d.get('permission') is True
    if r['status'] not in ('draft','published','archived'): raise ValueError('Choose a valid publication status.')
    if r['status']=='published' and not r['permission']: raise ValueError('Confirm permission to publish before showing a guest review.')
    property_id=d.get('property_id') or None
    if property_id and not db().execute('SELECT 1 FROM properties WHERE id=?',(property_id,)).fetchone(): raise ValueError('Choose an existing property.')
    db().execute('INSERT INTO reviews(id,property_id,data,updated_at) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET property_id=excluded.property_id,data=excluded.data,updated_at=excluded.updated_at',(identifier,property_id,json.dumps(r,ensure_ascii=False),now()))
    record('review '+r['status'],identifier);db().commit();return jsonify(saved=True,id=identifier)

@app.post('/admin/api/settings')
@admin_required
def save_settings():
    d=request.get_json(silent=True) or {};s={k:text(d.get(k,str(v)),1800) for k,v in DEFAULT_SETTINGS.items()}
    if not re.fullmatch(r'\d{7,15}',s['whatsapp']): raise ValueError('WhatsApp must contain 7–15 digits including country code.')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',s['email']): raise ValueError('Enter a valid email.')
    if s['ga_measurement_id'] and not re.fullmatch(r'G-[A-Z0-9]{6,20}',s['ga_measurement_id']): raise ValueError('Enter a valid GA4 Measurement ID beginning G-, or leave it blank.')
    if not all(s[k] for k in ['hero_title','hero_emphasis','hero_intro','phone','site_name']): raise ValueError('Complete the required website fields.')
    if len(s['home_seo_title'])>70 or len(s['home_seo_description'])>180: raise ValueError('SEO title: up to 70 characters. Description: up to 180.')
    if s['site_url']:
        parsed=urlparse(s['site_url'])
        if parsed.scheme!='https' or not parsed.netloc or parsed.query or parsed.fragment or parsed.username or parsed.password or parsed.path not in ('','/'):
            raise ValueError('Enter the final HTTPS website origin, such as https://britsmaid.in, with no path or login details.')
        s['site_url']=s['site_url'].rstrip('/')
    s['hero_image']=media_url(s['hero_image'])
    for k,v in s.items(): db().execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,json.dumps(v,ensure_ascii=False)))
    record('website settings','site');db().commit();return jsonify(saved=True)

@app.post('/admin/api/password')
@admin_required
def password():
    d=request.get_json(silent=True) or {};p=d.get('password','')
    user=db().execute('SELECT * FROM admins WHERE id=?',(session['admin'],)).fetchone()
    if not check_password_hash(user['password'],d.get('current','')): raise ValueError('Current password is incorrect.')
    if not app.extensions['britsmaid_mfa']['accept_factor'](session['admin'],d.get('code','')): raise ValueError('Verification code not recognised.')
    if not isinstance(p,str) or not 12<=len(p)<=200: raise ValueError('Use a password of 12–200 characters.')
    db().execute('UPDATE admins SET password=? WHERE id=?',(generate_password_hash(p),session['admin']));record('password updated','admin');db().commit()
    session.clear();return jsonify(saved=True)

@app.post('/admin/api/media')
@admin_required
def upload():
    photo=request.files.get('photo');alt=text(request.form.get('alt',''),220)
    if not photo or not alt: raise ValueError('Select a photo and enter descriptive alt text.')
    photo.stream.seek(0,io.SEEK_END)
    if photo.stream.tell()>12*1024*1024:raise RequestEntityTooLarge()
    photo.stream.seek(0)
    try:
        with Image.open(photo.stream) as source:
            if source.format not in ('JPEG','PNG','WEBP'): raise ValueError('Upload a JPEG, PNG or WebP photo.')
            if source.width*source.height>10_000_000: raise ValueError('Choose a photograph under 10 megapixels.')
            if getattr(source,'is_animated',False): raise ValueError('Use a still property photograph.')
            image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((2000,1600))
            identifier=secrets.token_hex(16);target=DATA/'uploads'/f'{identifier}.webp'
            image.save(target,'WEBP',quality=84,method=5)
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning): raise ValueError('The photo could not be read. Choose a smaller valid image.')
    url=f'/media/{identifier}.webp'
    db().execute('INSERT INTO media VALUES(?,?,?,?)',(identifier,url,alt,now()));record('photo uploaded',identifier);db().commit()
    return jsonify(id=identifier,url=url,alt=alt)

@app.get('/admin/backup')
@admin_required
def backup():
    response=jsonify(properties=property_rows(True),reviews=reviews_for(all_reviews=True),settings=settings(),exported_at=now())
    response.headers['Content-Disposition']='attachment; filename=britsmaid-content-backup.json';return response

@app.get('/api/properties')
def public_properties():
    return jsonify(properties=property_rows())

@app.get('/media/<filename>')
def media(filename):
    if not re.fullmatch(r'[a-f0-9]{32}\.webp',filename): abort(404)
    return send_from_directory(DATA/'uploads',filename,mimetype='image/webp',max_age=31536000)

@app.get('/assets/<path:filename>')
def assets(filename):
    descriptive={'interior.jpg':'holiday-home-living-space.jpg','villa-exterior.jpg':'premium-villa-with-pool.jpg'}
    if filename in descriptive:return redirect('/assets/'+descriptive[filename],code=301)
    if filename.split('/')[0] in ('Aluva_Nest_Global_Villa','Kumbalangi_Villa'): abort(404)
    return send_from_directory(ROOT/'assets',filename)

@app.get('/property-photos/<slug>/<filename>')
def property_photo(slug,filename):
    p=next((p for p in property_rows() if p['slug']==slug),None)
    if not p:abort(404)
    match=re.fullmatch(r'[a-z0-9-]+-([a-f0-9]{16})\.webp',filename)
    if not match:abort(404)
    photo=next((x for x in p['photos'] if hashlib.sha256(x['url'].encode()).hexdigest()[:16]==match[1]),None)
    if not photo:abort(404)
    canonical=public_photo_url(p,photo)
    if canonical.rsplit('/',1)[-1]!=filename:return redirect(canonical,code=301)
    original=media_url(photo['url'])
    if original.startswith('/media/'):
        return send_from_directory(DATA/'uploads',original.rsplit('/',1)[-1],mimetype='image/webp',max_age=86400)
    return send_from_directory(ROOT/'assets',original.removeprefix('/assets/'),max_age=86400)

def description_blocks(value):
    blocks=[];paragraph=[]
    def flush():
        if paragraph: blocks.append({'kind':'p','text':' '.join(paragraph)});paragraph.clear()
    for line in value.splitlines():
        line=line.strip()
        line=re.sub(r'^-\s*—\s*(.+?)(\d+(?:\.\d+)?\s*km)$',r'- \1 — \2',line)
        if not line: flush()
        elif line.startswith('## '): flush();blocks.append({'kind':'h2','text':line[3:]})
        elif line.startswith('- '): flush();blocks.append({'kind':'li','text':line[2:]})
        else: paragraph.append(line)
    flush();return blocks

def property_blocks(p):
    blocks=description_blocks(p['description'])
    # Old starter descriptions repeated the summary and amenities twice.
    if len(blocks)>1 and blocks[0]['kind']=='h2' and blocks[1]=={'kind':'p','text':p['summary']}:
        blocks=blocks[2:]
    if blocks and blocks[0]=={'kind':'h2','text':'At a glance'}:
        end=next((i for i,b in enumerate(blocks[1:],1) if b['kind']=='h2'),len(blocks))
        if all(b['kind']=='li' and b['text'] in p['amenities'] for b in blocks[1:end]):blocks=blocks[end:]
    return blocks

def shell_parts():
    source=(ROOT/'pages'/'index.html').read_text(encoding='utf-8')
    return re.search(r'<header>.*?</header>',source,re.S).group(),re.search(r'<footer.*?</footer>',source,re.S).group()

def seo_document(source,title,description,canonical,image=None,schema=None):
    source=re.sub(r'<title>.*?</title>',lambda m:'<title>'+html.escape(title)+'</title>',source,count=1,flags=re.S)
    source=re.sub(r'<meta name="description"[^>]*>',lambda m:'<meta name="description" content="'+html.escape(description,quote=True)+'">',source,count=1)
    source=re.sub(r'<link rel="canonical"[^>]*>','',source)
    tags=''
    if canonical: tags+='<link rel="canonical" href="'+html.escape(canonical,quote=True)+'">'
    for key,value in [('og:title',title),('og:description',description),('og:type','website'),('og:locale','en_IN'),('og:site_name','Britsmaid'),('og:url',canonical),('og:image',image or '')]:
        if value: tags+='<meta property="'+key+'" content="'+html.escape(value,quote=True)+'">'
    for key,value in [('twitter:card','summary_large_image' if image else 'summary'),('twitter:title',title),('twitter:description',description),('twitter:image',image)]:
        if value:tags+='<meta name="'+key+'" content="'+html.escape(value,quote=True)+'">'
    tags+='<meta name="theme-color" content="#193c34">'
    if schema: tags+='<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False).replace('<','\\u003c')+'</script>'
    return source.replace('</head>',tags+'</head>')

def contacts(source,s):
    # Keep all public navigation consistent, including legacy and system pages.
    header,footer=shell_parts()
    source=re.sub(r'<header>.*?</header>',lambda m:header,source,count=1,flags=re.S)
    source=re.sub(r'<footer\b.*?</footer>',lambda m:footer,source,count=1,flags=re.S)
    source=source.replace('/assets/interior.jpg','/assets/holiday-home-living-space.jpg').replace('/assets/villa-exterior.jpg','/assets/premium-villa-with-pool.jpg')
    source=source.replace('src="/assets/britsmaid-mark.png"','src="/assets/britsmaid-mark.webp"').replace('/assets/premium-villa-with-pool.jpg','/assets/premium-villa-with-pool.webp')
    source=re.sub(r'(<body\b[^>]*>)',r'\1<a class="skip-link" href="#main-content">Skip to content</a>',source,count=1)
    if '<main' not in source:
        source=source.replace('</header>','</header><main id="main-content">',1).replace('<footer','</main><footer',1)
    elif 'id="main-content"' not in source:
        source=source.replace('<main>','<main id="main-content">',1)
    # Public fonts are self-hosted, so the UI doesn't depend on Google's font servers.
    source=re.sub(r'<link\b[^>]*href="https://fonts\.(?:googleapis|gstatic)\.com[^>]*>','',source)
    source=source.replace('</head>','<link rel="stylesheet" href="/assets/fonts/fonts.css"><link rel="stylesheet" href="/assets/professional.css"></head>')
    feedback_link='<a href="/feedback">Leave feedback</a>'
    source=source.replace('>Cookies</a>','>Cookies</a> &middot; '+feedback_link)
    ga_id=s.get('ga_measurement_id','')
    if not re.fullmatch(r'G-[A-Z0-9]{6,20}',ga_id):ga_id=''
    source=source.replace('</head>','<meta name="britsmaid-analytics-id" content="'+ga_id+'"></head>')
    source=source.replace('</body>','<script src="/assets/privacy.js"></script></body>')
    source=source.replace('</head>','<link rel="stylesheet" href="/assets/privacy.css"></head>')
    source=source.replace('<script src="/assets/guest.js">','<script src="/assets/guest-registration.js"></script><script src="/assets/guest.js">')
    source=source.replace('<script src="/assets/enquiries.js">','<script>window.BritsmaidConfig=Object.assign(window.BritsmaidConfig||{},{leadEndpoint:"/api/leads",appsScriptUrl:null});</script><script src="/assets/lead-client.js"></script><script src="/assets/enquiries.js">')
    source=source.replace('<span>BRITSMAID<small>','<span>'+html.escape(s['site_name'].upper())+'<small>')
    source=source.replace('https://wa.me/919747083777','https://wa.me/'+s['whatsapp']).replace('tel:+919747083777','tel:+'+s['whatsapp']).replace('+91 97470 83777',html.escape(s['phone'])).replace('contact@britsmaid.in',html.escape(s['email']))
    config=json.dumps({'whatsapp':s['whatsapp'],'email':s['email']}).replace('<','\\u003c')
    return source.replace('</head>',f'<script>window.BritsmaidContact={config};</script><script src="/assets/enquiry-messages.js"></script></head>')

def root_paths(source):
    # Root-relative links keep nested property URLs and media paths reliable.
    return re.sub(r'(href|src)="(?![a-z]+:|/|#)([^"?]+)([^\"]*)"',r'\1="/\2\3"',source)

def replace_collection(source, replacement):
    start=source.find('<div class="properties">')
    if start<0: return source
    depth=0
    for tag in re.finditer(r'</?div\b[^>]*>',source[start:]):
        depth+=-1 if tag.group().startswith('</') else 1
        if depth==0: return source[:start]+replacement+source[start+tag.end():]
    raise RuntimeError('The property collection markup is incomplete.')

def render_public(name):
    s=settings();props=property_rows()
    if name in SERVICE_PAGES:
        header,footer=shell_parts();page=SERVICE_PAGES[name];base=s['site_url'];canonical=base+'/'+name if base else ''
        source=render_template('service.html',page=page,services=SERVICE_PAGES,current_page=name,header=header,footer=footer)
        schema={'@context':'https://schema.org','@graph':[{'@type':'Service','name':page['service_name'],'description':page['description'],'areaServed':{'@type':'State','name':'Kerala'},'provider':{'@type':'Organization','name':s['site_name'],'telephone':s['phone'],'email':s['email']}}]}
        if canonical:
            schema['@graph'][0]['url']=canonical
            schema['@graph'].append(breadcrumbs(base,[('Home','/'),(page['service_name'],'/'+name)]))
        return contacts(root_paths(seo_document(source,page['title'],page['description'],canonical,base+page.get('hero_image','/assets/interior.jpg') if base else '',schema)),s)
    source=(ROOT/'pages'/name).read_text(encoding='utf-8')
    if name=='partner-with-us.html':
        source=source.replace('<section id="enquiry">',render_template('owner-platform.html')+'<section id="enquiry">',1)
    public_reviews=reviews_for()
    for p in props:p['review_summary']=rating_summary([r for r in public_reviews if r['property_id']==p['id']])
    cards=render_template('cards.html',properties=props)
    if name in ('index.html','stay.html'):
        source=replace_collection(source,cards)
        source=source.replace('Two villas under management today, with more onboarding soon.','Private homes. Personal attention. Find a stay that feels like yours.')
        if name=='stay.html':
            options=''.join('<option value="'+html.escape(p['location'],quote=True)+'">'+html.escape(p['location'])+'</option>' for p in {p['location']:p for p in props}.values())
            source=re.sub(r'(<select id="f-location">).*?</select>',lambda m:m[1]+'<option value="">All locations</option>'+options+'</select>',source,flags=re.S)
        if name=='index.html':
            source=source.replace('</head>','<link rel="preload" as="image" fetchpriority="high" href="'+html.escape(s['hero_image'],quote=True)+'"></head>',1)
            source=source.replace('<section id="stay">',render_template('owner-homecoming.html',detailed=False)+'<section id="stay">',1)
            source=source.replace('Exceptional homes.',html.escape(s['hero_title'])).replace('Expertly cared for.',html.escape(s['hero_emphasis'])).replace(DEFAULT_SETTINGS['hero_intro'],html.escape(s['hero_intro']))
            source=source.replace('<section class="hero home-hero no-border">','<section class="hero home-hero no-border" style="--hero-photo:url(\''+html.escape(s['hero_image'],quote=True)+'\')">')
            review_section=render_template('reviews.html',reviews=public_reviews[:6],properties=props)
            source=source.replace('<section id="management">',review_section+'<section id="management">')
            base=s['site_url'];schema={'@context':'https://schema.org','@type':'Organization','name':s['site_name'],'legalName':'Britsmaid Property Management Kerala Private Limited','email':s['email'],'telephone':s['phone'],'areaServed':{'@type':'State','name':'Kerala'}}
            schema.update(address={'@type':'PostalAddress','streetAddress':'60/44, 3rd Floor, JC Chambers V 852, Panampilly Nagar','addressLocality':'Ernakulam','postalCode':'682036','addressRegion':'Kerala','addressCountry':'IN'},sameAs=['https://www.facebook.com/profile.php?id=61592764865212','https://www.instagram.com/britsmaid_property/'],identifier={'@type':'PropertyValue','propertyID':'CIN','value':'U74200KL2026PTC103743'})
            if base: schema.update(url=base,logo=base+'/assets/britsmaid-mark.png')
            source=seo_document(source,s['home_seo_title'],s['home_seo_description'],base+'/' if base else '',base+s['hero_image'] if base else '',schema)
    if name!='index.html':
        title=re.search(r'<title>(.*?)</title>',source,re.S).group(1);desc=re.search(r'<meta name="description" content="(.*?)"',source)
        title,description=PAGE_META.get(name,(html.unescape(title),html.unescape(desc.group(1)) if desc else ''))
        base=s['site_url'];canonical=base+'/'+name if base else '';schema=None
        if name=='stay.html':
            items=[{'@type':'ListItem','position':i+1,'name':p['name'],**({'url':base+'/stays/'+p['slug']} if base else {})} for i,p in enumerate(props)]
            schema={'@context':'https://schema.org','@type':'ItemList','name':'Britsmaid private villas in Kerala','itemListElement':items}
        source=seo_document(source,title,description,canonical,base+s['hero_image'] if base else '',schema)
    return contacts(root_paths(source),s)

@app.get('/')
@app.get('/index.html')
def home(): return render_public('index.html')

@app.get('/stays/<slug>')
def villa(slug):
    p=next((x for x in property_rows() if x['slug']==slug),None)
    if not p: abort(404)
    s=settings();header,footer=shell_parts();base=s['site_url'];canonical=base+'/stays/'+slug if base else ''
    reviews=reviews_for(p['id']);p['review_summary']=rating_summary(reviews)
    from urllib.parse import urlencode
    quick_message='Hello Britsmaid, I would like to enquire about '+p['name']+' in '+p['location']+'. Please help me with availability and booking terms.'
    quick_whatsapp='https://wa.me/'+s['whatsapp']+'?'+urlencode({'text':quick_message})
    source=render_template('villa.html',p=p,header=header,footer=footer,blocks=property_blocks(p),reviews=reviews,quick_whatsapp=quick_whatsapp,property_url=canonical)
    schema={'@context':'https://schema.org','@type':'LodgingBusiness','name':p['name'],'description':p['summary'],'numberOfRooms':p['bedrooms'],'telephone':s['phone'],'address':{'@type':'PostalAddress','addressLocality':p['location'],'addressRegion':'Kerala','addressCountry':'IN'},'containsPlace':{'@type':'Accommodation','numberOfBedrooms':p['bedrooms'],'numberOfBathroomsTotal':p['bathrooms'],'occupancy':{'@type':'QuantitativeValue','value':p['guests']}}}
    if base: schema.update(url=canonical,image=[base+public_photo_url(p,x) for x in p['photos']])
    if canonical:schema={'@context':'https://schema.org','@graph':[schema,breadcrumbs(base,[('Home','/'),('Our homes','/stay.html'),(p['name'],'/stays/'+slug)])]}
    title=p.get('seo_title') or p['name']+' | '+str(p['bedrooms'])+' Bedroom Villa | Britsmaid'
    description=p.get('seo_description') or f"{p['bedrooms']}-bedroom private villa in {p['location']} for up to {p['guests']} guests. View real photos and amenities, then enquire on WhatsApp for your dates."
    starter=PROPERTY_META.get(slug,{})
    if title==starter.get('legacy_title'):title=starter['title']
    if description==starter.get('legacy_description'):description=starter['description']
    source=seo_document(source,title,description,canonical,base+public_photo_url(p,p['photos'][0]) if base and p['photos'] else '',schema)
    return contacts(root_paths(source),s)

@app.get('/<name>.html')
def pages(name):
    legacy={'aluva-villa':'aluva-villa','kumbalangi-villa':'kumbalangi-villa','property-detail':'aluva-villa'}
    if name in legacy: return redirect('/stays/'+legacy[name],code=301)
    if name not in PUBLIC_PAGES: abort(404)
    return render_public(name+'.html')

@app.get('/robots.txt')
def robots():
    base=settings()['site_url'];body='User-agent: *\nDisallow: /\n' if not base else 'User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\nDisallow: /feedback\nDisallow: /calendar/\nSitemap: '+base+'/sitemap.xml\n'
    return app.response_class(body,mimetype='text/plain')

@app.get('/sitemap.xml')
def sitemap():
    base=settings()['site_url'];props=property_rows()
    paths=['/','/stay.html',*('/'+p for p in SERVICE_PAGES),'/partner-with-us.html','/sell-your-property.html']
    items=''.join('<url><loc>'+html.escape(base+p)+'</loc></url>' for p in paths) if base else ''
    if base:
        for p in props:
            images=''.join('<image:image><image:loc>'+html.escape(base+public_photo_url(p,photo))+'</image:loc></image:image>' for photo in p['photos'])
            items+='<url><loc>'+html.escape(base+'/stays/'+p['slug'])+'</loc><lastmod>'+html.escape(p['updated_at'])+'</lastmod>'+images+'</url>'
    return app.response_class('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'+items+'</urlset>',mimetype='application/xml')

def breadcrumbs(base,items):
    return {'@type':'BreadcrumbList','itemListElement':[{'@type':'ListItem','position':i+1,'name':name,'item':base+path} for i,(name,path) in enumerate(items)]}

@app.get('/health')
def health():
    db().execute('SELECT 1');return jsonify(ok=True)

initialise()
from notifications import install as install_notifications, start_worker as start_notification_worker
install_notifications(app,db,admin_required,settings)
from maintenance import install as install_maintenance
install_maintenance(app,db,admin_required,DATA)
from admin_security import install as install_admin_security
install_admin_security(app,db,admin_required,csrf,record,authentication_tag)
from operations import install, start_calendar_worker
install(app, db, admin_required, settings, property_rows, text, now, record, csrf, shell_parts, contacts, root_paths)
from guest_ids import install as install_guest_ids
install_guest_ids(app,db,admin_required,text,now,record,DATA)

if __name__=='__main__':
    from waitress import serve
    print('Britsmaid production service starting.' if PRODUCTION else 'Britsmaid local preview: http://127.0.0.1:8000 | Admin: /admin',flush=True)
    if not PRODUCTION and (DATA/'local-login.txt').exists(): print('Local login details are in .data/local-login.txt (never publish this file).',flush=True)
    start_calendar_worker(app)
    start_notification_worker(app)
    proxy_options={}
    if os.environ.get('BRITSMAID_TRUST_PROXY')=='1':
        proxy_options=dict(trusted_proxy='*',trusted_proxy_count=1,trusted_proxy_headers={'x-forwarded-for','x-forwarded-proto'})
    serve(app,host=os.environ.get('HOST','127.0.0.1'),port=int(os.environ.get('PORT','8000')),
          max_request_body_size=24*1024*1024,max_request_header_size=16384,expose_tracebacks=False,**proxy_options)
