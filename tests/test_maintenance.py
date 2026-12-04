import test_cms as baseline
import sqlite3,unittest
from maintenance import initialise,run_backup_check
from notifications import initialise as notification_schema
class MaintenanceTests(unittest.TestCase):
    def test_failure_is_private_deduplicated_and_success_recovers(self):
        conn=sqlite3.connect(':memory:');conn.row_factory=sqlite3.Row
        notification_schema(conn);initialise(conn)
        def fail(*args):raise RuntimeError('PRIVATE-KEY-MUST-NOT-LEAK')
        self.assertTrue(run_backup_check(conn,'.','test-key',backup=lambda *a:None,upload=lambda *a:0,clock=lambda:100))
        for stamp in (200,300):self.assertFalse(run_backup_check(conn,'.','test-key',backup=fail,clock=lambda:stamp))
        row=conn.execute('SELECT * FROM maintenance_status').fetchone()
        self.assertEqual(row['last_success'],100);self.assertNotIn('PRIVATE',row['error'])
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],1)
        self.assertFalse(run_backup_check(conn,'.','',clock=lambda:90000))
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],2)
        self.assertTrue(run_backup_check(conn,'.','test-key',backup=lambda *a:None,upload=lambda *a:1,clock=lambda:90100))
        self.assertEqual(conn.execute('SELECT error FROM maintenance_status').fetchone()[0],'')
        conn.close()
    def test_maintenance_is_authenticated(self):
        self.assertEqual(baseline.cms.app.test_client().get('/admin/api/maintenance').status_code,401)
