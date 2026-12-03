"""Synthetic queue and TLS tests; no real SMTP connections or business data."""
import test_cms as baseline
import sqlite3
import unittest
from unittest.mock import patch
from notifications import initialise,enqueue,deliver_one,smtp_config,send_message

class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;initialise(self.db)
        self.env={'BRITSMAID_SMTP_HOST':'smtp.zoho.in','BRITSMAID_SMTP_USER':'sender@example.invalid','BRITSMAID_SMTP_PASSWORD':'test-only','BRITSMAID_NOTIFY_TO':'team@example.invalid'}
    def tearDown(self):self.db.close()
    def test_queue_is_transactional_and_unique(self):
        enqueue(self.db,'lead','test','ENQ-TEST');self.db.rollback()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],0)
        enqueue(self.db,'lead','test','ENQ-TEST');enqueue(self.db,'lead','test','ENQ-TEST');self.db.commit()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM notification_outbox').fetchone()[0],1)
    def test_failed_delivery_retries_without_duplicate_success(self):
        enqueue(self.db,'booking','test','BM-TEST');self.db.commit();calls=[]
        def fail(*args):raise RuntimeError('Secret provider response must never be retained')
        self.assertFalse(deliver_one(self.db,{},'https://example.invalid',send=fail,clock=lambda:100))
        row=self.db.execute('SELECT * FROM notification_outbox').fetchone()
        self.assertEqual(row['retry_at'],130);self.assertEqual(row['error'],'RuntimeError');self.assertIsNone(row['sent_at'])
        self.assertFalse(deliver_one(self.db,{},'https://example.invalid',send=lambda *args:calls.append(1),clock=lambda:129))
        self.assertTrue(deliver_one(self.db,{},'https://example.invalid',send=lambda *args:calls.append(1),clock=lambda:130))
        self.assertFalse(deliver_one(self.db,{},'https://example.invalid',send=lambda *args:calls.append(1),clock=lambda:500))
        self.assertEqual(calls,[1])
    def test_active_lease_prevents_parallel_send(self):
        enqueue(self.db,'feedback','test','FB-TEST');self.db.execute('UPDATE notification_outbox SET lease_until=200');self.db.commit()
        self.assertFalse(deliver_one(self.db,{},'https://example.invalid',send=lambda *args:self.fail('leased message sent'),clock=lambda:100))
    def test_configuration_rejects_plaintext_and_header_injection(self):
        self.assertIsNone(smtp_config({}));self.assertIsNone(smtp_config({'BRITSMAID_SMTP_HOST':'smtp.zoho.in'}))
        self.assertEqual(smtp_config(self.env)['port'],465)
        for extra in ({'BRITSMAID_SMTP_PORT':'25'},{'BRITSMAID_NOTIFY_TO':'a@example.invalid\r\nBcc:evil@example.invalid'}):
            with self.assertRaises(ValueError):smtp_config({**self.env,**extra})
    def test_message_uses_tls_and_keeps_private_details_in_admin(self):
        events=[]
        class Server:
            def __init__(self,*args,**kwargs):events.append(('connect',kwargs))
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def ehlo(self):events.append(('ehlo',))
            def starttls(self,**kwargs):events.append(('tls',kwargs))
            def login(self,*args):events.append(('login',))
            def send_message(self,message):events.append(('message',message));return {}
        config=smtp_config({**self.env,'BRITSMAID_SMTP_PORT':'587'})
        with patch('notifications.smtplib.SMTP',Server):send_message(config,{'kind':'lead','record_id':'test','reference':'ENQ-TEST'},'https://britsmaid.in')
        self.assertLess(next(i for i,e in enumerate(events) if e[0]=='tls'),next(i for i,e in enumerate(events) if e[0]=='login'))
        message=next(e[1] for e in events if e[0]=='message')
        self.assertIn('https://britsmaid.in/admin#crm',message.get_content());self.assertIn('ENQ-TEST',message['Subject'])
        self.assertNotIn('test-only',message.as_string());self.assertNotIn('sender@example.invalid',message.get_content())

if __name__=='__main__':unittest.main()
