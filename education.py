"""Persistent teaching workflow. SQLite must reside on a shared local durable disk."""
import sqlite3,json,time,secrets,random,os,hashlib
from contextlib import contextmanager
class Education:
 def __init__(self,path=None):
  self.path=path or os.getenv('EDUCATION_DB','data/education.sqlite3')
  os.makedirs(os.path.dirname(self.path) or '.',exist_ok=True)
  with self.tx() as c:c.executescript('''
CREATE TABLE IF NOT EXISTS edu_groups(id INTEGER PRIMARY KEY,teacher TEXT NOT NULL,name TEXT NOT NULL,code TEXT NOT NULL UNIQUE,UNIQUE(teacher,name));
CREATE TABLE IF NOT EXISTS edu_students(user_id TEXT PRIMARY KEY,chat_id INTEGER NOT NULL,first_name TEXT,last_name TEXT,group_id INTEGER REFERENCES edu_groups(id),stage TEXT NOT NULL DEFAULT 'first');
CREATE TABLE IF NOT EXISTS edu_questions(id INTEGER PRIMARY KEY,category INTEGER NOT NULL,family TEXT NOT NULL,payload TEXT NOT NULL,approved INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS edu_assignments(id INTEGER PRIMARY KEY,teacher TEXT NOT NULL,group_id INTEGER NOT NULL REFERENCES edu_groups(id),topic TEXT NOT NULL,count INTEGER NOT NULL,minutes INTEGER NOT NULL,deadline REAL NOT NULL,created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS edu_attempts(id INTEGER PRIMARY KEY,assignment_id INTEGER NOT NULL REFERENCES edu_assignments(id),user_id TEXT NOT NULL REFERENCES edu_students(user_id),status TEXT NOT NULL DEFAULT 'pending',started REAL,finished REAL,questions TEXT NOT NULL,answers TEXT NOT NULL DEFAULT '{}',UNIQUE(assignment_id,user_id));
CREATE TABLE IF NOT EXISTS edu_outbox(id INTEGER PRIMARY KEY,attempt_id INTEGER NOT NULL UNIQUE REFERENCES edu_attempts(id),chat_id INTEGER NOT NULL,teacher_name TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',tries INTEGER NOT NULL DEFAULT 0,next_try REAL NOT NULL DEFAULT 0,lease REAL);
CREATE TABLE IF NOT EXISTS edu_bank_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edu_publications(question_id INTEGER NOT NULL REFERENCES edu_questions(id),teacher TEXT NOT NULL,approved INTEGER NOT NULL,updated REAL NOT NULL,PRIMARY KEY(question_id,teacher));
CREATE TABLE IF NOT EXISTS edu_sessions(token TEXT PRIMARY KEY,teacher TEXT NOT NULL,expires REAL NOT NULL,credential TEXT NOT NULL);
''')
 @contextmanager
 def tx(self):
  c=sqlite3.connect(self.path,timeout=20);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA journal_mode=WAL');c.execute('BEGIN IMMEDIATE')
  try:yield c;c.commit()
  except: c.rollback();raise
  finally:c.close()
 def student(self,uid):
  with self.tx() as c:
   r=c.execute('SELECT * FROM edu_students WHERE user_id=?',(str(uid),)).fetchone();return dict(r) if r else None
 def register(self,uid,chat,text):
  uid=str(uid)
  with self.tx() as c:
   s=c.execute('SELECT * FROM edu_students WHERE user_id=?',(uid,)).fetchone()
   if not s:c.execute('INSERT INTO edu_students(user_id,chat_id) VALUES(?,?)',(uid,chat));return 'Введите ваше имя:'
   c.execute('UPDATE edu_students SET chat_id=? WHERE user_id=?',(chat,uid))
   if s['stage']=='done':return None
   if s['stage'] in ('first','last'):
    value=text.strip()
    if not 1<len(value)<=60 or any(not (x.isalpha() or x in " -’'") for x in value):return 'Введите имя или фамилию буквами (от 2 до 60 символов).'
    field='first_name' if s['stage']=='first' else 'last_name';stage='last' if field=='first_name' else 'group'
    c.execute(f'UPDATE edu_students SET {field}=?,stage=? WHERE user_id=?',(value,stage,uid))
    return 'Введите вашу фамилию:' if stage=='last' else 'Введите код группы, полученный у преподавателя:'
   group=c.execute('SELECT id FROM edu_groups WHERE code=?',(text.strip().upper(),)).fetchone()
   if not group:return 'Группа не найдена. Проверьте код у преподавателя.'
   c.execute("UPDATE edu_students SET group_id=?,stage='done' WHERE user_id=?",(group['id'],uid));return 'Регистрация завершена. Когда преподаватель назначит тест, здесь придёт уведомление. Словарь доступен через /start.'
 def groups(self,teacher):
  with self.tx() as c:
   result=[]
   for g in c.execute('SELECT * FROM edu_groups WHERE teacher=? ORDER BY name',(str(teacher),)).fetchall():
    r=dict(g);r['students']=[dict(s) for s in c.execute("SELECT user_id,first_name,last_name FROM edu_students WHERE group_id=? AND stage='done' ORDER BY last_name,first_name",(g['id'],))];result.append(r)
   return result
 def add_group(self,teacher,name):
  name=name.strip()
  if not 1<=len(name)<=40:raise ValueError('Название группы: от 1 до 40 символов')
  with self.tx() as c:
   try:r=c.execute('INSERT INTO edu_groups(teacher,name,code) VALUES(?,?,?)',(str(teacher),name,secrets.token_hex(5).upper()))
   except sqlite3.IntegrityError:raise ValueError('Группа с таким названием уже существует')
   return r.lastrowid
 def import_bank(self,path,approve=False):
  with open(path,encoding='utf8') as f:bank=json.load(f)
  with self.tx() as c:
   for q in bank['questions']:
    if len(q['options'])!=3 or sum(bool(o['is_correct']) for o in q['options'])!=1:raise ValueError('Некорректный банк')
    c.execute('INSERT INTO edu_questions VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET category=excluded.category,family=excluded.family,payload=excluded.payload,approved=excluded.approved',(q['id'],q['category_id'],q['family_id'],json.dumps(q,ensure_ascii=False),int(approve or q.get('review_status')=='approved')))
 def sync_bank(self,path):
  """Install content revision once; preserve rosters, snapshots and unchanged reviews."""
  with open(path,encoding='utf8') as f:bank=json.load(f)
  digest=hashlib.sha256(json.dumps(bank,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
  with self.tx() as c:
   prior=c.execute("SELECT value FROM edu_bank_meta WHERE key='digest'").fetchone()
   if prior and prior['value']==digest:return False
   ids=[q['id'] for q in bank['questions']]
   if len(ids)!=len(set(ids)):raise ValueError('Повторяющиеся ID вопросов')
   for q in bank['questions']:
    if len(q['options'])!=3 or sum(bool(o['is_correct']) for o in q['options'])!=1:raise ValueError('Некорректный банк')
    payload=json.dumps(q,ensure_ascii=False)
    old=c.execute('SELECT payload FROM edu_questions WHERE id=?',(q['id'],)).fetchone()
    if old and old['payload']!=payload:c.execute('DELETE FROM edu_publications WHERE question_id=?',(q['id'],))
    c.execute('INSERT INTO edu_questions VALUES(?,?,?,?,0) ON CONFLICT(id) DO UPDATE SET category=excluded.category,family=excluded.family,payload=excluded.payload,approved=0',(q['id'],q['category_id'],q['family_id'],payload))
   # Existing attempts contain complete question snapshots; retiring a bank cannot alter them.
   c.execute('CREATE TEMP TABLE current_bank(id INTEGER PRIMARY KEY)')
   c.executemany('INSERT INTO current_bank VALUES(?)',[(i,) for i in ids])
   c.execute('DELETE FROM edu_publications WHERE question_id NOT IN (SELECT id FROM current_bank)')
   c.execute('DELETE FROM edu_questions WHERE id NOT IN (SELECT id FROM current_bank)')
   c.execute("INSERT OR REPLACE INTO edu_bank_meta VALUES('digest',?)",(digest,))
   return True
 def bank_status(self,teacher):
  with self.tx() as c:
   return [dict(r) for r in c.execute('SELECT q.category,COUNT(*) total,SUM(COALESCE(p.approved,q.approved)) published,COUNT(DISTINCT q.family) families FROM edu_questions q LEFT JOIN edu_publications p ON p.question_id=q.id AND p.teacher=? GROUP BY q.category ORDER BY q.category',(str(teacher),))]
 def questions(self,teacher,category=0,status='all',query='',offset=0):
  if status not in ('all','draft','published'):raise ValueError('Неизвестный статус')
  with self.tx() as c:
   found=[]
   for r in c.execute('SELECT q.*,COALESCE(p.approved,q.approved) publication FROM edu_questions q LEFT JOIN edu_publications p ON p.question_id=q.id AND p.teacher=? ORDER BY q.category,q.id',(str(teacher),)):
    if category and r['category']!=category:continue
    if status!='all' and bool(r['publication'])!=(status=='published'):continue
    q=json.loads(r['payload'])
    if query and query.casefold() not in (q['text']+' '+q['explanation']).casefold():continue
    q['published']=bool(r['publication']);found.append(q)
   return {'total':len(found),'items':found[offset:offset+20],'offset':offset,'limit':20}
 def publish(self,teacher,ids,approved):
  if type(approved) is not bool or not isinstance(ids,list) or not 1<=len(ids)<=1000 or any(type(i) is not int for i in ids):raise ValueError('Выберите от 1 до 1000 вопросов')
  ids=list(set(ids))
  with self.tx() as c:
   for i in ids:
    if not c.execute('SELECT 1 FROM edu_questions WHERE id=?',(i,)).fetchone():raise ValueError('Вопрос не найден; обновите страницу')
   c.executemany('INSERT INTO edu_publications VALUES(?,?,?,?) ON CONFLICT(question_id,teacher) DO UPDATE SET approved=excluded.approved,updated=excluded.updated',[(i,str(teacher),int(approved),time.time()) for i in ids])
  return len(ids)
 def assign(self,teacher,group,category,count,minutes,deadline,teacher_name,topic):
  if not 1<=count<=100 or not 1<=minutes<=180 or deadline<=time.time():raise ValueError('Проверьте число вопросов, время и срок')
  with self.tx() as c:
   if not c.execute('SELECT 1 FROM edu_groups WHERE id=? AND teacher=?',(group,str(teacher))).fetchone():raise PermissionError('Нет доступа к группе')
   students=c.execute("SELECT * FROM edu_students WHERE group_id=? AND stage='done'",(group,)).fetchall()
   if not students:raise ValueError('В группе пока нет студентов')
   pool={}
   for row in c.execute('SELECT q.* FROM edu_questions q LEFT JOIN edu_publications p ON p.question_id=q.id AND p.teacher=? WHERE category=? AND COALESCE(p.approved,q.approved)=1',(str(teacher),category)):pool.setdefault(row['family'],[]).append(json.loads(row['payload']))
   available=sum(map(len,pool.values()))
   if available<count:raise ValueError(f'В теме опубликовано {available} вопросов, запрошено {count}. Откройте вкладку «Вопросы» и опубликуйте нужные задания.')
   aid=c.execute('INSERT INTO edu_assignments(teacher,group_id,topic,count,minutes,deadline,created) VALUES(?,?,?,?,?,?,?)',(str(teacher),group,topic,count,minutes,deadline,time.time())).lastrowid
   for s in students:
    # Round-robin across shuffled families maximises diversity before taking variants.
    buckets=[random.sample(v,len(v)) for v in pool.values()];random.shuffle(buckets);qs=[]
    while len(qs)<count:
     for bucket in buckets:
      if bucket and len(qs)<count:qs.append(bucket.pop())
    random.shuffle(qs)
    for q in qs:random.shuffle(q['options'])
    at=c.execute('INSERT INTO edu_attempts(assignment_id,user_id,questions) VALUES(?,?,?)',(aid,s['user_id'],json.dumps(qs,ensure_ascii=False))).lastrowid
    c.execute('INSERT INTO edu_outbox(attempt_id,chat_id,teacher_name) VALUES(?,?,?)',(at,s['chat_id'],teacher_name))
   return aid
 def current(self,uid,attempt,start=False):
  with self.tx() as c:return self._current(c,str(uid),attempt,start)
 def _current(self,c,uid,attempt,start=False):
  r=c.execute('SELECT t.*,a.deadline,a.minutes FROM edu_attempts t JOIN edu_assignments a ON a.id=t.assignment_id WHERE t.id=? AND t.user_id=?',(attempt,uid)).fetchone()
  if not r:raise PermissionError('Тест вам не назначен')
  if r['status'] in ('completed','expired'):return {'status':r['status']}
  now=time.time()
  if now>=r['deadline'] or (r['started'] is not None and now>=r['started']+r['minutes']*60):
   c.execute("UPDATE edu_attempts SET status='expired',finished=? WHERE id=?",(now,attempt));return {'status':'expired'}
  if start and r['started'] is None:c.execute("UPDATE edu_attempts SET status='active',started=? WHERE id=?",(now,attempt))
  if r['started'] is None and not start:return {'status':'pending'}
  qs=json.loads(r['questions']);answers=json.loads(r['answers']);q=next((q for q in qs if str(q['id']) not in answers),None)
  if not q:c.execute("UPDATE edu_attempts SET status='completed',finished=? WHERE id=?",(now,attempt));return {'status':'completed'}
  return {'status':'active','id':q['id'],'text':q['text'],'position':len(answers)+1,'total':len(qs),'options':[{'id':o['id'],'text':o['text']} for o in q['options']]}
 def answer(self,uid,attempt,qid,oid):
  with self.tx() as c:
   state=self._current(c,str(uid),attempt)
   if state['status']!='active':return state
   if state['id']!=qid:return state
   if oid not in [o['id'] for o in state['options']]:raise ValueError('Неизвестный вариант')
   r=c.execute('SELECT answers FROM edu_attempts WHERE id=?',(attempt,)).fetchone();a=json.loads(r['answers']);a[str(qid)]=oid
   c.execute('UPDATE edu_attempts SET answers=? WHERE id=?',(json.dumps(a),attempt));return self._current(c,str(uid),attempt)
 def report(self,teacher):
  with self.tx() as c:
   rows=c.execute('SELECT t.*,s.first_name,s.last_name,a.topic,a.group_id,a.count,a.deadline,a.minutes FROM edu_attempts t JOIN edu_assignments a ON a.id=t.assignment_id JOIN edu_students s ON s.user_id=t.user_id WHERE a.teacher=? ORDER BY a.id DESC,s.last_name',(str(teacher),)).fetchall();out=[]
   for row in rows:
    r=dict(row);qs=json.loads(r.pop('questions'));answers=json.loads(r.pop('answers'));r['score']=sum(any(o['id']==answers.get(str(q['id'])) and o['is_correct'] for o in q['options']) for q in qs)
    if r['status'] not in ('completed','expired') and (time.time()>=r['deadline'] or (r['started'] is not None and time.time()>=r['started']+r['minutes']*60)):r['status']='expired'
    r['details']=[{'text':q['text'],'options':q['options'],'selected':answers.get(str(q['id'])),'explanation':q['explanation']} for q in qs];out.append(r)
   return out
 def claim_notice(self):
  with self.tx() as c:
   now=time.time();r=c.execute("SELECT o.*,a.topic,a.deadline FROM edu_outbox o JOIN edu_attempts t ON t.id=o.attempt_id JOIN edu_assignments a ON a.id=t.assignment_id WHERE (o.status='pending' OR (o.status='sending' AND o.lease<?)) AND o.next_try<=? AND a.deadline>? ORDER BY o.id LIMIT 1",(now,now,now)).fetchone()
   if not r:return None
   c.execute("UPDATE edu_outbox SET status='sending',lease=?,tries=tries+1 WHERE id=?",(now+60,r['id']));return dict(r)
 def finish_notice(self,nid,ok):
  with self.tx() as c:c.execute("UPDATE edu_outbox SET status=?,next_try=?,lease=NULL WHERE id=?",('sent' if ok else 'pending',time.time()+60,nid))
