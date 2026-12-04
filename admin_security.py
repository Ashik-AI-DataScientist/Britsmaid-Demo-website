"""Opt-in authenticator MFA. Secrets encrypted; recovery codes stored as keyed hashes."""
import base64,hashlib,hmac,json,re,secrets,struct,time
from cryptography.fernet import Fernet
from flask import request,session,jsonify,render_template,abort
from werkzeug.security import check_password_hash

def totp(secret,counter):
    digest=hmac.new(base64.b32decode(secret),struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=digest[-1]&15
    return str((struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000).zfill(6)

def verify_totp(secret,code,last_counter=-1,stamp=None):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):return None
    counter=int((time.time() if stamp is None else stamp)//30)
    for candidate in range(max(0,counter-1),counter+2):
        if candidate>last_counter and hmac.compare_digest(totp(secret,candidate),code):return candidate
    return None

def install(app,db,admin_required,csrf,record,authentication_tag):
    with app.app_context():
        db().execute('CREATE TABLE IF NOT EXISTS admin_mfa(admin_id INTEGER PRIMARY KEY REFERENCES admins(id),secret BLOB,pending BLOB,pending_until REAL NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 0,last_counter INTEGER NOT NULL DEFAULT -1,recovery TEXT NOT NULL DEFAULT \'[]\',epoch INTEGER NOT NULL DEFAULT 0)');db().commit()
    def row(identifier):return db().execute('SELECT * FROM admin_mfa WHERE admin_id=?',(identifier,)).fetchone()
    def epoch(identifier):
        value=row(identifier);return value['epoch'] if value else 0
    def cipher(identifier):
        key=hmac.new(str(app.secret_key).encode(),('britsmaid-mfa:'+str(identifier)).encode(),hashlib.sha256).digest()
        return Fernet(base64.urlsafe_b64encode(key))
    def recovery_hash(code):return hmac.new(str(app.secret_key).encode(),('mfa-recovery:'+code).encode(),hashlib.sha256).hexdigest()
    def limited(identifier,failed=False,clear=False):
        key='mfa:'+str(identifier);stamp=time.time()
        value=db().execute('SELECT * FROM login_attempts WHERE address=?',(key,)).fetchone()
        if clear:db().execute('DELETE FROM login_attempts WHERE address=?',(key,));return False
        if value and value['attempts']>=8 and stamp-value['started']<900:return True
        if failed:
            count=value['attempts']+1 if value and stamp-value['started']<900 else 1
            db().execute('INSERT OR REPLACE INTO login_attempts VALUES(?,?,?)',(key,count,value['started'] if count>1 else stamp));db().commit()
        return False
    def accept_factor(identifier,code):
        value=row(identifier)
        if not value or not value['enabled']:return True
        if limited(identifier):return False
        code=code.strip() if isinstance(code,str) else ''
        counter=verify_totp(cipher(identifier).decrypt(value['secret']).decode(),code,value['last_counter'])
        if counter is not None:
            changed=db().execute('UPDATE admin_mfa SET last_counter=? WHERE admin_id=? AND last_counter<?',(counter,identifier,counter)).rowcount
            if changed:limited(identifier,clear=True);return True
        normal=re.sub(r'[\s-]','',code).upper();codes=json.loads(value['recovery'])
        if re.fullmatch(r'[A-F0-9]{32}',normal):
            digest=recovery_hash(normal)
            for index,stored in enumerate(codes):
                if hmac.compare_digest(stored,digest):
                    codes.pop(index)
                    changed=db().execute('UPDATE admin_mfa SET recovery=? WHERE admin_id=? AND recovery=?',(json.dumps(codes),identifier,value['recovery'])).rowcount
                    if changed:limited(identifier,clear=True);record('MFA recovery code used',str(identifier));return True
        limited(identifier,failed=True);return False
    def reauthenticate(factor=False):
        identifier=session['admin']
        if limited(identifier):abort(429,'Too many security attempts. Try again in 15 minutes.')
        data=request.get_json(silent=True) or {};password=data.get('password','')
        user=db().execute('SELECT * FROM admins WHERE id=?',(identifier,)).fetchone()
        if not isinstance(password,str) or len(password)>200 or not check_password_hash(user['password'],password):
            limited(identifier,failed=True);raise ValueError('Password or verification code not recognised.')
        if factor and not accept_factor(identifier,data.get('code','')):raise ValueError('Password or verification code not recognised.')
        return identifier,data,user
    def refresh_tag(user):session['auth_tag']=authentication_tag(user['password'],user['id'])
    def new_recovery():
        raw=[secrets.token_hex(16).upper() for _ in range(10)]
        display=['-'.join(code[i:i+8] for i in range(0,32,8)) for code in raw]
        return display,json.dumps([recovery_hash(code) for code in raw])

    @app.get('/admin/security')
    @admin_required
    def mfa_page():return render_template('security.html',csrf=csrf(),email=session['email'])

    @app.get('/admin/api/security')
    @admin_required
    def mfa_status():
        value=row(session['admin'])
        return jsonify(enabled=bool(value and value['enabled']),recovery_remaining=len(json.loads(value['recovery'])) if value else 0)

    @app.post('/admin/api/mfa/start')
    @admin_required
    def mfa_start():
        identifier,data,user=reauthenticate();value=row(identifier)
        if value and value['enabled']:raise ValueError('Two-factor sign-in is already enabled.')
        secret=base64.b32encode(secrets.token_bytes(20)).decode()
        db().execute('INSERT INTO admin_mfa(admin_id,pending,pending_until) VALUES(?,?,?) ON CONFLICT(admin_id) DO UPDATE SET pending=excluded.pending,pending_until=excluded.pending_until',(identifier,cipher(identifier).encrypt(secret.encode()),time.time()+600))
        record('MFA setup started',str(identifier));db().commit()
        return jsonify(secret=secret,issuer='Britsmaid Studio',account=user['email'],expires_in=600)

    @app.post('/admin/api/mfa/enable')
    @admin_required
    def mfa_enable():
        identifier=session['admin'];data=request.get_json(silent=True) or {}
        conn=db();conn.execute('BEGIN IMMEDIATE');value=row(identifier)
        if limited(identifier):conn.rollback();abort(429)
        if not value or value['enabled'] or not value['pending'] or value['pending_until']<time.time():
            conn.rollback();raise ValueError('Setup expired. Start again with your current password.')
        counter=verify_totp(cipher(identifier).decrypt(value['pending']).decode(),data.get('code',''))
        if counter is None:
            conn.rollback();limited(identifier,failed=True);raise ValueError('Enter a valid six-digit authenticator code.')
        codes,hashed=new_recovery()
        conn.execute('UPDATE admin_mfa SET secret=pending,pending=NULL,pending_until=0,enabled=1,last_counter=?,recovery=?,epoch=epoch+1 WHERE admin_id=?',(counter,hashed,identifier))
        limited(identifier,clear=True);record('MFA enabled',str(identifier));conn.commit()
        refresh_tag(conn.execute('SELECT * FROM admins WHERE id=?',(identifier,)).fetchone())
        return jsonify(enabled=True,recovery_codes=codes)

    @app.post('/admin/api/mfa/recovery')
    @admin_required
    def mfa_regenerate():
        db().execute('BEGIN IMMEDIATE');identifier,data,user=reauthenticate(True);value=row(identifier)
        if not value or not value['enabled']:db().rollback();raise ValueError('Enable two-factor sign-in first.')
        codes,hashed=new_recovery()
        db().execute('UPDATE admin_mfa SET recovery=?,epoch=epoch+1 WHERE admin_id=?',(hashed,identifier))
        record('MFA recovery codes replaced',str(identifier));db().commit();refresh_tag(user)
        return jsonify(recovery_codes=codes)

    @app.post('/admin/api/mfa/disable')
    @admin_required
    def mfa_disable():
        db().execute('BEGIN IMMEDIATE');identifier,data,user=reauthenticate(True)
        db().execute("UPDATE admin_mfa SET enabled=0,secret=NULL,pending=NULL,pending_until=0,recovery='[]',epoch=epoch+1 WHERE admin_id=?",(identifier,))
        record('MFA disabled',str(identifier));db().commit();refresh_tag(user);return jsonify(enabled=False)

    app.extensions['britsmaid_mfa']={'epoch':epoch,'accept_factor':accept_factor}
