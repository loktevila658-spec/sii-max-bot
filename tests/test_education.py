import unittest,tempfile,time,json,os,sys
from pathlib import Path
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
from education import Education
class Workflow(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Education(self.tmp.name+'/test.db');self.g=self.db.add_group('teacher','ИС-101');self.code=self.db.groups('teacher')[0]['code']
  self.db.register(10,100,'');self.db.register(10,100,'Иван');self.db.register(10,100,'Иванов');self.db.register(10,100,self.code)
  q={'id':1,'category_id':1,'family_id':'one','text':'Вопрос','explanation':'Объяснение','options':[{'id':1,'text':'A','is_correct':True},{'id':2,'text':'B','is_correct':False},{'id':3,'text':'C','is_correct':False}]}
  self.bank=self.tmp.name+'/bank.json';Path(self.bank).write_text(json.dumps({'questions':[q]}));self.db.import_bank(self.bank,True)
 def tearDown(self):self.tmp.cleanup()
 def assign(self):
  self.db.assign('teacher',self.g,1,1,20,time.time()+3600,'Преподаватель','Основы')
  with self.db.tx() as c:return c.execute('SELECT id FROM edu_attempts ORDER BY id DESC').fetchone()[0]
 def test_persistent_registration(self):self.assertEqual(Education(self.db.path).student(10)['stage'],'done')
 def test_foreign_teacher_cannot_assign_or_read(self):
  with self.assertRaises(PermissionError):self.db.assign('other',self.g,1,1,20,time.time()+100,'X','Основы')
  self.assign();self.assertEqual(self.db.report('other'),[]);self.assertEqual(self.db.groups('other'),[])
 def test_answer_owner_and_idempotency(self):
  a=self.assign()
  with self.assertRaises(PermissionError):self.db.current(11,a,True)
  s=self.db.current(10,a,True);self.assertNotIn('is_correct',s['options'][0]);self.assertEqual(self.db.answer(10,a,1,1)['status'],'completed')
  self.db.answer(10,a,1,2);self.assertEqual(self.db.report('teacher')[0]['score'],1)
 def test_cannot_answer_before_start(self):
  a=self.assign();self.assertEqual(self.db.answer(10,a,1,1)['status'],'pending')
 def test_expired_attempt(self):
  a=self.assign();self.db.current(10,a,True)
  with self.db.tx() as c:c.execute('UPDATE edu_attempts SET started=? WHERE id=?',(time.time()-1300,a))
  self.assertEqual(self.db.answer(10,a,1,1)['status'],'expired');self.assertEqual(self.db.report('teacher')[0]['score'],0)
 def test_question_snapshot_survives_import(self):
  a=self.assign();q=json.loads(Path(self.bank).read_text());q['questions'][0]['text']='Новая версия';Path(self.bank).write_text(json.dumps(q));self.db.import_bank(self.bank,True)
  self.assertEqual(self.db.current(10,a,True)['text'],'Вопрос')
 def test_drafts_cannot_be_assigned(self):
  self.db.import_bank(self.bank)
  with self.assertRaises(ValueError):self.assign()
 def test_notice_claim_and_retry(self):
  self.assign();n=self.db.claim_notice();self.assertIsNotNone(n);self.assertIsNone(self.db.claim_notice());self.db.finish_notice(n['id'],True);self.assertIsNone(self.db.claim_notice())
 def test_duplicate_group(self):
  with self.assertRaises(ValueError):self.db.add_group('teacher','ИС-101')
if __name__=='__main__':unittest.main()
