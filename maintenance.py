"""Persistent website maintenance status and bounded failure notifications."""
import json
import os
import time
from datetime import datetime,timezone
from pathlib import Path
from flask import jsonify
from notifications import enqueue

def initialise(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS maintenance_status(name TEXT PRIMARY KEY,last_attempt REAL NOT NULL,last_success REAL,error TEXT NOT NULL DEFAULT \'\')');conn.commit()

def run_backup_check(conn,data,key,backup=None,upload=None,clock=time.time):
    from backup import daily_backup,upload_pending_backups
    backup=backup or daily_backup;upload=upload or upload_pending_backups;stamp=clock()
    try:
        if not key:raise RuntimeError('Backup key not configured')
        if os.environ.get('BRITSMAID_ENV')=='production' and not os.environ.get('BRITSMAID_R2_BUCKET'):
            raise RuntimeError('Off-site backup not configured')
        backup(data,key);upload(data)
    except Exception:
        # No raw provider responses or private object names in status or email.
        conn.execute('INSERT INTO maintenance_status(name,last_attempt,error) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET last_attempt=excluded.last_attempt,error=excluded.error',('backup',stamp,'Backup check failed. Review storage capacity and off-site backup configuration.'))
        day=datetime.fromtimestamp(stamp,timezone.utc).strftime('%Y%m%d')
        enqueue(conn,'system','backup-failure-'+day,'BACKUP-'+day);conn.commit()
        return False
    conn.execute('INSERT INTO maintenance_status VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET last_attempt=excluded.last_attempt,last_success=excluded.last_success,error=excluded.error',('backup',stamp,stamp,''));conn.commit()
    return True

def install(app,db,admin_required,data):
    with app.app_context():initialise(db())
    @app.get('/admin/api/maintenance')
    @admin_required
    def maintenance_status():
        row=db().execute("SELECT * FROM maintenance_status WHERE name='backup'").fetchone()
        backups=sorted((Path(data)/'backups').glob('britsmaid-*.bmb'),key=lambda p:p.stat().st_mtime)
        confirmed=[]
        for backup in backups:
            try:
                receipt=json.loads(backup.with_suffix('.r2.json').read_text())
                if receipt.get('size')==backup.stat().st_size:confirmed.append(backup.stat().st_mtime)
            except (OSError,ValueError):pass
        return jsonify(backup=dict(row) if row else None,local_copies=len(backups),last_local=backups[-1].stat().st_mtime if backups else None,last_offsite=max(confirmed) if confirmed else None)
