"""Encrypted full backups: consistent SQLite snapshot and uploaded property photos.

Keys are environment-only and deliberately excluded from backup archives.
"""
from pathlib import Path
import base64
import hashlib
import json
import os
from contextlib import closing
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC=b'BRITSMAID-BACKUP-1\n'

def key_bytes(value):
    try:
        raw=base64.urlsafe_b64decode(value)
        if len(raw)!=32: raise ValueError()
        return raw
    except Exception: raise ValueError('Use a separate URL-safe base64 32-byte backup key.')

def create_backup(data, output, key):
    data,output=Path(data).resolve(),Path(output).resolve()
    raw_key=key_bytes(key);output.mkdir(parents=True,exist_ok=True)
    target=output/('britsmaid-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.bmb')
    partial=target.with_suffix('.partial')
    try:
        with tempfile.TemporaryDirectory(prefix='.backup-',dir=output) as scratch:
            snapshot=Path(scratch)/'britsmaid.sqlite3'
            with closing(sqlite3.connect(data/'britsmaid.sqlite3')) as source, closing(sqlite3.connect(snapshot)) as dest:
                source.backup(dest)
                if dest.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Database integrity check failed.')
            archive=Path(scratch)/'content.zip'
            with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
                z.write(snapshot,'britsmaid.sqlite3')
                for photo in (data/'uploads').glob('*.webp'):
                    if not photo.is_symlink():z.write(photo,'uploads/'+photo.name)
            iv=os.urandom(12);encryptor=Cipher(algorithms.AES(raw_key),modes.GCM(iv)).encryptor()
            encryptor.authenticate_additional_data(MAGIC)
            with archive.open('rb') as source, partial.open('xb') as dest:
                os.chmod(partial,0o600);dest.write(MAGIC+iv)
                while chunk:=source.read(1024*1024):dest.write(encryptor.update(chunk))
                dest.write(encryptor.finalize());dest.write(encryptor.tag)
            partial.replace(target)
        return target
    finally:
        partial.unlink(missing_ok=True)

def decrypt_backup(source, target, key):
    """Authenticate before exposing the restored ZIP. Never extracts archive paths."""
    source,target=Path(source),Path(target)
    if target.exists():raise ValueError('Choose a new destination; existing files are never overwritten.')
    partial=target.with_suffix(target.suffix+'.partial')
    try:
        with source.open('rb') as src:
            if src.read(len(MAGIC))!=MAGIC:raise ValueError('Not a Britsmaid encrypted backup.')
            iv=src.read(12);src.seek(-16,2);tag=src.read(16)
            remaining=src.tell()-len(MAGIC)-12-16;src.seek(len(MAGIC)+12)
            decryptor=Cipher(algorithms.AES(key_bytes(key)),modes.GCM(iv,tag)).decryptor()
            decryptor.authenticate_additional_data(MAGIC)
            with partial.open('xb') as dest:
                os.chmod(partial,0o600)
                while remaining:
                    chunk=src.read(min(1024*1024,remaining))
                    if not chunk:raise ValueError('Truncated backup.')
                    remaining-=len(chunk);dest.write(decryptor.update(chunk))
                dest.write(decryptor.finalize())
        with zipfile.ZipFile(partial) as z:
            if z.testzip() is not None:raise ValueError('Backup archive integrity failed.')
        partial.replace(target)
    finally:partial.unlink(missing_ok=True)

def daily_backup(data, key, keep=7):
    if not key:return None
    output=Path(data)/'backups';output.mkdir(exist_ok=True)
    backups=sorted(output.glob('britsmaid-*.bmb'),key=lambda p:p.stat().st_mtime)
    if backups and time.time()-backups[-1].stat().st_mtime<86400:return None
    result=create_backup(data,output,key)
    # Automatic retention only touches this application's dated backup files.
    for old in sorted(output.glob('britsmaid-*.bmb'),key=lambda p:p.stat().st_mtime)[:-keep]:old.unlink()
    return result

def upload_pending_backups(data, environ=None, client=None):
    """Copy encrypted files only; retry unacknowledged uploads on every worker tick.

    Credentials are environment-only. A receipt is written only after R2 confirms
    the object's size and SHA-256 metadata. Remote deletion is a bucket policy.
    """
    env=os.environ if environ is None else environ
    names=('BRITSMAID_R2_ENDPOINT','BRITSMAID_R2_BUCKET','BRITSMAID_R2_ACCESS_KEY_ID','BRITSMAID_R2_SECRET_ACCESS_KEY')
    values=[env.get(name,'').strip() for name in names]
    if not any(values):return 0
    if not all(values):raise ValueError('Complete all four website R2 backup settings.')
    endpoint,bucket,access,secret=values
    from urllib.parse import urlparse
    parsed=urlparse(endpoint)
    if (parsed.scheme!='https' or not parsed.hostname or
        not parsed.hostname.endswith('.r2.cloudflarestorage.com') or
        parsed.username or parsed.password or parsed.port or parsed.path not in ('','/') or parsed.query or parsed.fragment):
        raise ValueError('Use the HTTPS Cloudflare R2 S3 account endpoint.')
    if client is None:
        import boto3
        from botocore.config import Config
        client=boto3.client('s3',endpoint_url=endpoint,region_name='auto',
            aws_access_key_id=access,aws_secret_access_key=secret,
            config=Config(connect_timeout=10,read_timeout=60,retries={'max_attempts':3,'mode':'standard'}))
    uploaded=0
    for source in sorted((Path(data)/'backups').glob('britsmaid-*.bmb')):
        if source.is_symlink() or not source.is_file():continue
        with source.open('rb') as stream:
            if stream.read(len(MAGIC))!=MAGIC:raise ValueError('Refusing to upload an unrecognised backup.')
            stream.seek(0);digest=hashlib.file_digest(stream,'sha256').hexdigest()
        size=source.stat().st_size;key='website/'+source.name
        receipt=source.with_suffix('.r2.json')
        expected={'bucket':bucket,'endpoint':endpoint,'key':key,'sha256':digest,'size':size}
        try:
            if json.loads(receipt.read_text())==expected:continue
        except (OSError,ValueError):pass
        client.upload_file(str(source),bucket,key,ExtraArgs={'ContentType':'application/octet-stream','Metadata':{'sha256':digest}})
        remote=client.head_object(Bucket=bucket,Key=key)
        if remote.get('ContentLength')!=size or remote.get('Metadata',{}).get('sha256')!=digest:
            raise RuntimeError('Remote backup confirmation failed; it will be retried.')
        partial=receipt.with_suffix('.partial')
        with partial.open('w',encoding='utf-8') as stream:
            os.chmod(partial,0o600);json.dump(expected,stream)
        partial.replace(receipt);uploaded+=1
    # Remove only receipts whose locally retained encrypted backup has expired.
    for receipt in (Path(data)/'backups').glob('britsmaid-*.r2.json'):
        if not receipt.with_suffix('').with_suffix('.bmb').exists():receipt.unlink()
    return uploaded

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--decrypt');parser.add_argument('--output');args=parser.parse_args()
    secret=os.environ.get('BRITSMAID_BACKUP_KEY','')
    if args.decrypt:
        if not args.output:parser.error('--output is required when decrypting')
        decrypt_backup(args.decrypt,args.output,secret);print('Backup authenticated and decrypted; keep the ZIP private.')
    else:
        data=Path(os.environ.get('BRITSMAID_DATA_DIR','.data'));print(create_backup(data,Path(args.output) if args.output else data/'backups',secret))
