import unittest,tempfile,os,json,sys
from werkzeug.security import generate_password_hash
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
class TeacherAPI(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();os.environ['EDUCATION_DB']=cls.tmp.name+'/api.db';os.environ['TEACHERS_JSON']=json.dumps({'teacher':{'name':'Преподаватель','password_hash':generate_password_hash('test-long-password')}})
  import admin_web
  cls.module=admin_web;cls.client=admin_web.app.test_client()
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def login(self):return self.client.post('/api/auth/login',json={'login':'teacher','password':'test-long-password'})
 def test_api_requires_login(self):
  for path in ['/api/groups','/api/tests','/api/results','/api/questions','/api/questions/status','/api/questions/sources']:self.assertEqual(self.client.get(path).status_code,401)
 def test_login_group_logout(self):
  response=self.login();self.assertEqual(response.status_code,200);token=response.json['token'];headers={'Authorization':'Bearer '+token}
  self.assertEqual(self.client.post('/api/groups',json={'name':'ИС-202'},headers=headers).status_code,201)
  self.assertEqual(self.client.get('/api/groups',headers=headers).json[0]['students'],[])
  self.assertEqual(self.client.post('/api/auth/logout',headers=headers).status_code,200)
  self.assertEqual(self.client.get('/api/groups',headers=headers).status_code,401)
 def test_wrong_password_never_creates_session(self):
  r=self.client.post('/api/auth/login',json={'login':'teacher','password':'wrong'});self.assertEqual(r.status_code,401);self.assertNotIn('token',r.json)
 def test_rate_limit(self):
  for _ in range(5):self.client.post('/api/auth/login',json={'login':'unknown','password':'wrong'})
  self.assertEqual(self.client.post('/api/auth/login',json={'login':'unknown','password':'wrong'}).status_code,429)
 def test_password_change_revokes_session(self):
  token=self.login().json['token'];original=os.environ['TEACHERS_JSON'];d=json.loads(original);d['teacher']['password_hash']=generate_password_hash('other-long-password');os.environ['TEACHERS_JSON']=json.dumps(d)
  try:self.assertEqual(self.client.get('/api/groups',headers={'Authorization':'Bearer '+token}).status_code,401)
  finally:os.environ['TEACHERS_JSON']=original

 def test_question_publication_and_filter(self):
  from pathlib import Path
  self.module.db.sync_bank(Path(__file__).resolve().parents[1]/'question_bank.json')
  token=self.login().json['token'];h={'Authorization':'Bearer '+token}
  r=self.client.get('/api/questions?category=1&status=draft',headers=h)
  self.assertEqual(r.status_code,200);self.assertEqual(r.json['total'],100);self.assertEqual(len(r.json['items']),20)
  i=r.json['items'][0]['id']
  self.assertEqual(self.client.post('/api/questions/publication',json={'ids':[i],'published':True},headers=h).status_code,200)
  self.assertEqual(self.client.get('/api/questions?category=1&status=published',headers=h).json['total'],1)
  self.assertEqual(self.client.post('/api/questions/publication',json={'ids':[i],'published':'yes'},headers=h).status_code,400)
  self.assertEqual(self.client.post('/api/questions/publication',json={'ids':[i],'published':False},headers=h).status_code,200)
