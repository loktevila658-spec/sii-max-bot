import json,unittest,time,tempfile,sys,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from education import Education
BANK=Path(__file__).resolve().parents[1]/'question_bank.json'
class BankWorkflow(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Education(self.tmp.name+'/db');self.db.sync_bank(BANK)
  self.g=self.db.add_group('T','G');self.db.register(1,1,'');self.db.register(1,1,'Иван');self.db.register(1,1,'Иванов');self.db.register(1,1,self.db.groups('T')[0]['code'])
 def tearDown(self):self.tmp.cleanup()
 def test_publication_is_per_teacher_and_survives_sync(self):
  ids=[q['id'] for q in self.db.questions('T',1)['items']]
  self.db.publish('T',ids,True)
  self.assertEqual(self.db.bank_status('T')[0]['published'],20)
  self.assertEqual(self.db.bank_status('other')[0]['published'],0)
  self.assertFalse(self.db.sync_bank(BANK));self.assertEqual(self.db.bank_status('T')[0]['published'],20)
  with self.assertRaises(ValueError):self.db.publish('T',[ids[0],-99],False)
  self.assertEqual(self.db.bank_status('T')[0]['published'],20)
 def test_assignment_100_and_snapshot_retirement(self):
  ids=[q['id'] for q in json.loads(BANK.read_text())['questions'] if q['category_id']==1]
  with self.assertRaisesRegex(ValueError,'опубликовано 0'):self.db.assign('T',self.g,1,100,180,time.time()+3600,'T','ИИ')
  self.db.publish('T',ids,True);self.db.assign('T',self.g,1,100,180,time.time()+3600,'T','ИИ')
  with self.db.tx() as c:
   a=c.execute('SELECT * FROM edu_attempts').fetchone();snapshot=a['questions'];attempt=a['id'];self.assertEqual(len(set(q['id'] for q in json.loads(snapshot))),100)
  self.db.publish('T',ids,False)
  reduced=json.loads(BANK.read_text());reduced['questions']=reduced['questions'][1:];p=Path(self.tmp.name+'/new.json');p.write_text(json.dumps(reduced));self.db.sync_bank(p)
  self.assertEqual(self.db.student(1)['stage'],'done');self.assertEqual(len(self.db.groups('T')),1)
  with self.db.tx() as c:self.assertEqual(c.execute('SELECT questions FROM edu_attempts').fetchone()[0],snapshot)
  self.assertEqual(self.db.current(1,attempt,True)['total'],100)
 def test_diversity_before_variants(self):
  ids=[q['id'] for q in json.loads(BANK.read_text())['questions'] if q['category_id']==4];self.db.publish('T',ids,True)
  self.db.assign('T',self.g,4,40,180,time.time()+3600,'T','Поиск')
  with self.db.tx() as c:qs=json.loads(c.execute('SELECT questions FROM edu_attempts').fetchone()[0])
  self.assertEqual(len({q['family_id'] for q in qs}),40)
 def test_changed_question_withdraws_approval(self):
  q=self.db.questions('T',1)['items'][0];self.db.publish('T',[q['id']],True)
  b=json.loads(BANK.read_text());next(x for x in b['questions'] if x['id']==q['id'])['text']='Исправленный вопрос'
  p=Path(self.tmp.name+'/new.json');p.write_text(json.dumps(b));self.db.sync_bank(p)
  self.assertEqual(self.db.bank_status('T')[0]['published'],0)
if __name__=='__main__':unittest.main()
