"""Authenticator enrolment, replay protection and session revocation with synthetic data."""
import test_cms as baseline
import re,time,unittest
from admin_security import totp,verify_totp
cms=baseline.cms
class SecurityTests(unittest.TestCase):
    def setUp(self):
        with cms.app.app_context():
            cms.db().execute('DELETE FROM admin_mfa');cms.db().execute('DELETE FROM login_attempts');cms.db().commit()
        self.client=cms.app.test_client();self.signin(self.client)
        with self.client.session_transaction() as s:self.headers={'X-CSRF-Token':s['csrf']}
    def tearDown(self):
        with cms.app.app_context():
            cms.db().execute('DELETE FROM admin_mfa');cms.db().execute('DELETE FROM login_attempts');cms.db().commit()
    def signin(self,client,code=''):
        page=client.get('/admin/login');token=re.search(r'name="csrf" value="([^"]+)"',page.text).group(1)
        return client.post('/admin/login',data={'csrf':token,'email':'test@example.invalid','password':'Local-test-password-42!','code':code})
    def post(self,path,data):return self.client.post('/admin/api/mfa/'+path,json=data,headers=self.headers)
    def enrol(self):
        response=self.post('start',{'password':'Local-test-password-42!'});self.assertEqual(response.status_code,200,response.text)
        secret=response.json['secret'];code=totp(secret,int(time.time()//30))
        result=self.post('enable',{'code':code});self.assertEqual(result.status_code,200,result.text)
        return secret,code,result.json['recovery_codes']
    def test_totp_vectors_and_clock_window(self):
        secret='GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'
        self.assertEqual(totp(secret,1),'287082')
        self.assertEqual(verify_totp(secret,'287082',stamp=59),1)
        self.assertIsNone(verify_totp(secret,'287082',last_counter=1,stamp=59))
        self.assertIsNone(verify_totp(secret,'287082',stamp=150))
        self.assertIsNone(verify_totp(secret,'２８７０８２',stamp=59))
    def test_enrolment_requires_password_csrf_and_fresh_code(self):
        self.assertEqual(self.client.post('/admin/api/mfa/start',json={'password':'x'}).status_code,403)
        self.assertEqual(self.post('start',{'password':'wrong'}).status_code,400)
        self.assertEqual(self.post('enable',{'code':'123456'}).status_code,400)
        secret,code,codes=self.enrol()
        with cms.app.app_context():
            row=cms.db().execute('SELECT * FROM admin_mfa').fetchone()
            self.assertNotIn(secret.encode(),row['secret']);self.assertIsNone(row['pending']);self.assertNotIn(codes[0].replace('-',''),row['recovery'])
        self.assertEqual(self.client.get('/admin/security').status_code,200)
        self.assertEqual(self.client.get('/admin/api/security').json,{'enabled':True,'recovery_remaining':10})
        self.assertEqual(self.signin(cms.app.test_client()).status_code,401)
        self.assertEqual(self.signin(cms.app.test_client(),code).status_code,401)
        self.assertEqual(self.signin(cms.app.test_client(),codes[0]).status_code,302)
        self.assertEqual(self.signin(cms.app.test_client(),codes[0]).status_code,401)
        fresh=totp(secret,int(time.time()//30)+1)
        self.assertEqual(self.signin(cms.app.test_client(),fresh).status_code,302)
    def test_security_changes_revoke_other_sessions_and_require_factor(self):
        other=cms.app.test_client();self.assertEqual(self.signin(other).status_code,302)
        secret,code,codes=self.enrol();self.assertEqual(other.get('/admin/api/content').status_code,401)
        self.assertEqual(self.post('disable',{'password':'Local-test-password-42!'}).status_code,400)
        result=self.post('recovery',{'password':'Local-test-password-42!','code':codes[0]})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(self.signin(cms.app.test_client(),codes[1]).status_code,401)
        self.assertEqual(self.post('disable',{'password':'Local-test-password-42!','code':result.json['recovery_codes'][0]}).status_code,200)
        self.assertEqual(self.signin(cms.app.test_client()).status_code,302)
    def test_failed_factor_attempts_are_limited_per_account(self):
        secret,code,codes=self.enrol()
        for i in range(8):self.assertEqual(self.post('disable',{'password':'Local-test-password-42!','code':'invalid'}).status_code,400)
        self.assertEqual(self.post('disable',{'password':'Local-test-password-42!','code':codes[0]}).status_code,429)
    def test_expired_setup_and_anonymous_access(self):
        self.post('start',{'password':'Local-test-password-42!'})
        with cms.app.app_context():cms.db().execute('UPDATE admin_mfa SET pending_until=0');cms.db().commit()
        self.assertEqual(self.post('enable',{'code':'000000'}).status_code,400)
        self.assertEqual(cms.app.test_client().get('/admin/api/security').status_code,401)

