"""Durable enquiry alerts. SMTP failures never roll back a saved enquiry."""
import hashlib
import logging
import os
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from flask import jsonify

LABELS={'lead':'Property enquiry','booking':'Booking enquiry','feedback':'Guest feedback','system':'Website operational alert'}
_started=False

def initialise(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS notification_outbox(
        id INTEGER PRIMARY KEY,kind TEXT NOT NULL,record_id TEXT NOT NULL,reference TEXT NOT NULL,
        created_at REAL NOT NULL,sent_at REAL,attempts INTEGER NOT NULL DEFAULT 0,
        retry_at REAL NOT NULL DEFAULT 0,lease_until REAL NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT '',
        UNIQUE(kind,record_id))''');conn.commit()

def enqueue(conn,kind,record_id,reference):
    if kind not in LABELS:raise ValueError('Unknown notification type.')
    conn.execute('INSERT OR IGNORE INTO notification_outbox(kind,record_id,reference,created_at) VALUES(?,?,?,?)',
                 (kind,record_id,reference,time.time()))

def smtp_config(env=None):
    env=os.environ if env is None else env
    host=env.get('BRITSMAID_SMTP_HOST','').strip();user=env.get('BRITSMAID_SMTP_USER','').strip()
    password=env.get('BRITSMAID_SMTP_PASSWORD','')
    if not (host and user and password):return None
    port=int(env.get('BRITSMAID_SMTP_PORT','465'))
    sender=env.get('BRITSMAID_SMTP_FROM',user).strip()
    recipient=env.get('BRITSMAID_NOTIFY_TO','contact@britsmaid.in').strip()
    if port not in (465,587) or not re.fullmatch(r'[A-Za-z0-9.-]+',host):raise ValueError('Use a valid TLS SMTP host and port 465 or 587.')
    if any(not re.fullmatch(r'[^\s@,<>]+@[^\s@,<>]+\.[^\s@,<>]+',x) for x in (user,sender,recipient)):
        raise ValueError('Use valid SMTP account, sender and notification email addresses.')
    return dict(host=host,port=port,user=user,password=password,sender=sender,recipient=recipient)

def send_message(config,row,origin):
    message=EmailMessage();message['From']=config['sender'];message['To']=config['recipient']
    message['Subject']='Britsmaid: '+LABELS[row['kind']]+' — '+row['reference']
    digest=hashlib.sha256((row['kind']+':'+row['record_id']).encode()).hexdigest()[:32]
    message['Message-ID']='<'+digest+'@britsmaid.in>'
    section={'lead':'crm','booking':'bookings','feedback':'reviews','system':'settings'}[row['kind']]
    if row['kind']=='system':
        message.set_content('The website backup check needs attention.\n\nReference: '+row['reference']+'\n\nReview Website & SEO > Backup health in the admin studio:\n'+origin.rstrip('/')+'/admin#settings\n\nExisting website data has not been deleted. Backup uploads retry automatically. This alert contains no private records or credentials.\n')
    else:
        message.set_content(LABELS[row['kind']]+' received.\n\nReference: '+row['reference']+
            '\n\nReview the saved details securely in your admin studio:\n'+origin.rstrip('/')+'/admin#'+section+
            '\n\nGuest IDs, private documents and form answers are not included in this notification.\n')
    context=ssl.create_default_context()
    factory=smtplib.SMTP_SSL if config['port']==465 else smtplib.SMTP
    kwargs={'timeout':15}
    if config['port']==465:kwargs['context']=context
    with factory(config['host'],config['port'],**kwargs) as server:
        if config['port']==587:server.ehlo();server.starttls(context=context);server.ehlo()
        server.login(config['user'],config['password'])
        if server.send_message(message):raise RuntimeError('SMTP recipient refused.')

def deliver_one(conn,config,origin,send=send_message,clock=time.time):
    stamp=clock();conn.execute('BEGIN IMMEDIATE')
    row=conn.execute('SELECT * FROM notification_outbox WHERE sent_at IS NULL AND retry_at<=? AND lease_until<=? ORDER BY id LIMIT 1',(stamp,stamp)).fetchone()
    if row is None:conn.rollback();return False
    row=dict(row)
    conn.execute('UPDATE notification_outbox SET lease_until=? WHERE id=?',(stamp+120,row['id']));conn.commit()
    try:send(config,row,origin)
    except Exception as error:
        logging.getLogger(__name__).warning('Enquiry email delivery failed (%s); queued for retry.',type(error).__name__)
        delay=min(3600,30*2**min(row['attempts'],7))
        conn.execute('UPDATE notification_outbox SET attempts=attempts+1,retry_at=?,lease_until=0,error=? WHERE id=?',
                     (stamp+delay,type(error).__name__,row['id']));conn.commit();return False
    conn.execute('UPDATE notification_outbox SET sent_at=?,attempts=attempts+1,lease_until=0,error=? WHERE id=?',(stamp,'',row['id']));conn.commit();return True

def install(app,db,admin_required,settings):
    with app.app_context():initialise(db())
    @app.get('/admin/api/notifications')
    @admin_required
    def status():
        try:configured=smtp_config() is not None
        except (ValueError,TypeError):configured=False
        counts=db().execute("SELECT SUM(sent_at IS NULL) pending,SUM(sent_at IS NOT NULL) sent,SUM(error<>'') failed FROM notification_outbox").fetchone()
        return jsonify(configured=configured,pending=counts['pending'] or 0,sent=counts['sent'] or 0,failed=counts['failed'] or 0)
    app.extensions['britsmaid_notifications']={'db':db,'settings':settings}

def start_worker(app):
    global _started
    if _started:return
    try:config=smtp_config()
    except (ValueError,TypeError):app.logger.error('Enquiry email configuration is invalid.');return
    if config is None:return
    _started=True
    def run():
        while True:
            try:
                with app.app_context():
                    ext=app.extensions['britsmaid_notifications']
                    origin=ext['settings']().get('site_url') or 'https://britsmaid.in'
                    for _ in range(10):
                        if not deliver_one(ext['db'](),config,origin):break
            except Exception:app.logger.error('Enquiry email worker needs attention; saved enquiries remain in CRM.')
            time.sleep(15)
    threading.Thread(target=run,name='britsmaid-enquiry-alerts',daemon=True).start()
