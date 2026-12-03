"""Isolated security and backup recovery checks; never reads real business data."""
import base64
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing
import test_cms as baseline
from backup import create_backup, decrypt_backup
from cryptography.exceptions import InvalidTag

ROOT=Path(__file__).resolve().parents[1]

class ReleaseSecurityTests(unittest.TestCase):
    def test_admin_analytics_validation_and_malformed_json(self):
        client=baseline.cms.app.test_client()
        page=client.get('/admin/login');csrf=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
        client.post('/admin/login',data={'csrf':csrf,'email':'test@example.invalid','password':'Local-test-password-42!'})
        with client.session_transaction() as session:csrf=session['csrf']
        headers={'X-CSRF-Token':csrf}
        original=client.get('/admin/api/content').json['settings'];settings=dict(original)
        try:
            settings['ga_measurement_id']='G-X\"><script>alert(1)</script>'
            self.assertEqual(client.post('/admin/api/settings',json=settings,headers=headers).status_code,400)
            self.assertEqual(client.post('/admin/api/settings',json=['wrong-shape'],headers=headers).status_code,400)
            settings['ga_measurement_id']='G-TEST123456'
            self.assertEqual(client.post('/admin/api/settings',json=settings,headers=headers).status_code,200)
            self.assertIn('name="britsmaid-analytics-id" content="G-TEST123456"',client.get('/').text)
            self.assertNotIn('britsmaid-analytics-id',client.get('/admin').text)
        finally:client.post('/admin/api/settings',json=original,headers=headers)

    def test_public_csp_uses_unpredictable_nonces_and_blocks_frames(self):
        client=baseline.cms.app.test_client()
        first,second=client.get('/'),client.get('/')
        csp=first.headers['Content-Security-Policy']
        self.assertNotIn("script-src 'self' 'unsafe-inline'",csp)
        self.assertIn("frame-ancestors 'none'",csp)
        nonce=re.search(r"'nonce-([^']+)'",csp).group(1)
        self.assertIn('nonce="'+nonce+'"',first.text)
        self.assertNotEqual(first.headers['Content-Security-Policy'],second.headers['Content-Security-Policy'])
        for path in ['/admin/login','/api/public-session']:
            response=client.get(path)
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertNotIn('googletagmanager',response.headers['Content-Security-Policy'])

    def test_production_boot_security_configuration(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'test-results') as scratch:
            env={**os.environ,'BRITSMAID_ENV':'production','BRITSMAID_DATA_DIR':scratch,
                 'SECRET_KEY':'S'*64,'BRITSMAID_ID_ENCRYPTION_KEY':base64.urlsafe_b64encode(os.urandom(32)).decode(),
                 'BRITSMAID_BACKUP_KEY':base64.urlsafe_b64encode(os.urandom(32)).decode(),
                 'ADMIN_EMAIL':'owner@example.invalid','ADMIN_PASSWORD':'Isolated-production-check-42!',
                 'BRITSMAID_CALENDAR_WORKER':'0','BRITSMAID_TRUST_PROXY':'1',
                 'BRITSMAID_ALLOWED_HOSTS':'britsmaid.in,www.britsmaid.in'}
            script="""import app
c=app.app.test_client()
r=c.get('/admin/login',base_url='https://britsmaid.in')
assert r.status_code==200
assert 'Secure;' in r.headers['Set-Cookie'] and 'HttpOnly;' in r.headers['Set-Cookie'] and 'SameSite=Lax' in r.headers['Set-Cookie']
assert r.headers['Strict-Transport-Security']=='max-age=31536000'
assert c.get('/health',base_url='https://attacker.invalid').status_code==400
assert c.get('/health',base_url='https://britsmaid.in').status_code==200
assert c.post('/admin/login',base_url='https://britsmaid.in',data={'password':'x'*5000}).status_code==413
assert c.get('/.data/britsmaid.sqlite3',base_url='https://britsmaid.in').status_code==404
print('production checks passed')"""
            result=subprocess.run([sys.executable,'-c',script],cwd=ROOT,env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            env.pop('SECRET_KEY')
            result=subprocess.run([sys.executable,'-c','import app'],cwd=ROOT,env=env,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('Production requires a separate SECRET_KEY',result.stderr)

    def test_encrypted_backup_recovers_data_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'test-results') as scratch:
            data=Path(scratch)/'data';data.mkdir();(data/'uploads').mkdir()
            with closing(sqlite3.connect(data/'britsmaid.sqlite3')) as conn, conn:
                conn.execute('CREATE TABLE check_restore (value TEXT)');conn.execute("INSERT INTO check_restore VALUES ('private-test-record')")
            (data/'uploads/photo.webp').write_bytes(b'photo-test')
            (data/'private-id-key').write_text('must-not-be-in-backup')
            key=base64.urlsafe_b64encode(os.urandom(32)).decode()
            encrypted=create_backup(data,Path(scratch)/'backups',key)
            self.assertNotIn(b'private-test-record',encrypted.read_bytes())
            restored=Path(scratch)/'restore.zip';decrypt_backup(encrypted,restored,key)
            with zipfile.ZipFile(restored) as z:
                self.assertEqual(set(z.namelist()),{'britsmaid.sqlite3','uploads/photo.webp'})
                restored_db=Path(scratch)/'restored.sqlite3';restored_db.write_bytes(z.read('britsmaid.sqlite3'))
            with closing(sqlite3.connect(restored_db)) as conn:self.assertEqual(conn.execute('SELECT value FROM check_restore').fetchone()[0],'private-test-record')
            tampered=bytearray(encrypted.read_bytes());tampered[-20]^=1;encrypted.write_bytes(tampered)
            failed=Path(scratch)/'rejected.zip'
            with self.assertRaises(InvalidTag):decrypt_backup(encrypted,failed,key)
            self.assertFalse(failed.exists());self.assertFalse(failed.with_suffix('.zip.partial').exists())

if __name__=='__main__':unittest.main()
