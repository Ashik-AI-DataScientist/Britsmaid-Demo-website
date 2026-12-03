"""Use fake storage and synthetic data; never contacts R2 or reads business data."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_cms as baseline  # Isolated fixture loads the audited dependency path.
import tempfile
import unittest
from backup import MAGIC, upload_pending_backups

class FakeStorage:
    def __init__(self):self.uploads=[];self.fail=False
    def upload_file(self,path,bucket,key,ExtraArgs):
        self.uploads.append((bucket,key));self.size=Path(path).stat().st_size;self.meta=ExtraArgs['Metadata']
    def head_object(self,**kwargs):
        return {'ContentLength':0 if self.fail else self.size,'Metadata':self.meta}

class OffsiteBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.data=Path(self.temp.name)
        (self.data/'backups').mkdir();self.file=self.data/'backups'/'britsmaid-20261203.bmb'
        self.file.write_bytes(MAGIC+b'synthetic-encrypted-payload')
        self.env={'BRITSMAID_R2_ENDPOINT':'https://test.r2.cloudflarestorage.com','BRITSMAID_R2_BUCKET':'website-backups',
                  'BRITSMAID_R2_ACCESS_KEY_ID':'test','BRITSMAID_R2_SECRET_ACCESS_KEY':'test'}
        self.client=FakeStorage()
    def tearDown(self):self.temp.cleanup()
    def test_disabled_and_incomplete_configuration(self):
        self.assertEqual(upload_pending_backups(self.data,{},self.client),0)
        with self.assertRaises(ValueError):upload_pending_backups(self.data,{'BRITSMAID_R2_BUCKET':'x'},self.client)
    def test_verified_upload_receipt_and_retry(self):
        self.client.fail=True
        with self.assertRaises(RuntimeError):upload_pending_backups(self.data,self.env,self.client)
        self.assertFalse(self.file.with_suffix('.r2.json').exists())
        self.client.fail=False
        self.assertEqual(upload_pending_backups(self.data,self.env,self.client),1)
        self.assertEqual(upload_pending_backups(self.data,self.env,self.client),0)
        self.assertEqual(self.client.uploads[-1],('website-backups','website/'+self.file.name))
        self.file.write_bytes(MAGIC+b'changed')
        self.assertEqual(upload_pending_backups(self.data,self.env,self.client),1)
        self.file.unlink();upload_pending_backups(self.data,self.env,self.client)
        self.assertFalse(self.file.with_suffix('.r2.json').exists())
    def test_reject_plaintext_and_untrusted_endpoint(self):
        self.file.write_bytes(b'plain ZIP')
        with self.assertRaises(ValueError):upload_pending_backups(self.data,self.env,self.client)
        self.env['BRITSMAID_R2_ENDPOINT']='https://example.com'
        with self.assertRaises(ValueError):upload_pending_backups(self.data,self.env,self.client)
        self.assertEqual(self.client.uploads,[])

if __name__=='__main__':unittest.main()
