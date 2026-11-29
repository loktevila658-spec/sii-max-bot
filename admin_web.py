"""Teacher API and Mini App. No public student/result endpoints."""
import os,json,time,secrets,hashlib
from werkzeug.security import check_password_hash,generate_password_hash

from functools import wraps
from pathlib import Path
from flask import Flask,request,jsonify,send_from_directory
from dotenv import load_dotenv
from education import Education
load_dotenv()
app=Flask(__name__,static_folder='miniapp');app.config['MAX_CONTENT_LENGTH']=32768
db=Education()
def teachers():
 accounts=json.loads(os.getenv('TEACHERS_JSON','{}'))
 login=os.getenv('TEACHER_LOGIN');password_hash=os.getenv('TEACHER_PASSWORD_HASH')
 if login and password_hash:accounts[login]={'name':os.getenv('TEACHER_NAME','Преподаватель'),'password_hash':password_hash}
 return accounts
DUMMY_HASH=generate_password_hash(secrets.token_urlsafe(32))
with db.tx() as c:c.execute('CREATE TABLE IF NOT EXISTS edu_login_limits(key TEXT PRIMARY KEY,count INTEGER NOT NULL,expires REAL NOT NULL)')
def auth(fn):
 @wraps(fn)
 def wrapped(*a,**kw):
  token=request.headers.get('Authorization','').removeprefix('Bearer ')
  with db.tx() as c:r=c.execute('SELECT teacher,credential FROM edu_sessions WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
  if not r or r['teacher'] not in teachers() or r['credential'] != teachers()[r['teacher']].get('password_hash'):return jsonify(error='Требуется вход'),401
  request.teacher=r['teacher'];return fn(*a,**kw)
 return wrapped
@app.errorhandler(ValueError)
def invalid(e):return jsonify(error=str(e)),400
@app.errorhandler(PermissionError)
def denied(e):return jsonify(error=str(e)),403
@app.after_request
def secure(response):
 response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer';response.headers['Cache-Control']='no-store'
 return response
@app.get('/health')
def health():return jsonify(status='ok')
@app.post('/api/auth/login')
def login():
 body=request.get_json(silent=True) or {};username=str(body.get('login','')).strip();password=str(body.get('password',''))
 if not username or len(username)>100 or not password or len(password)>256:return jsonify(error='Неверный логин или пароль'),401
 now=time.time();keys=[hashlib.sha256(('login:'+username).encode()).hexdigest(),hashlib.sha256(('ip:'+str(request.remote_addr)).encode()).hexdigest()]
 with db.tx() as c:
  for key,limit in zip(keys,[5,30]):
   row=c.execute('SELECT count FROM edu_login_limits WHERE key=? AND expires>?',(key,now)).fetchone()
   if row and row['count']>=limit:return jsonify(error='Слишком много попыток. Повторите через 15 минут.'),429
 teacher=teachers().get(username);valid=check_password_hash(teacher.get('password_hash',DUMMY_HASH) if teacher else DUMMY_HASH,password)
 if not teacher or not valid:
  with db.tx() as c:
   for key in keys:c.execute('INSERT INTO edu_login_limits VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=CASE WHEN expires<? THEN 1 ELSE count+1 END,expires=CASE WHEN expires<? THEN excluded.expires ELSE expires END',(key,now+900,now,now))
  return jsonify(error='Неверный логин или пароль'),401
 with db.tx() as c:
  c.execute('DELETE FROM edu_login_limits WHERE key=?',(keys[0],));token=secrets.token_urlsafe(32);c.execute('INSERT INTO edu_sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),username,now+3600,teacher['password_hash']))
 return jsonify(token=token,name=teacher['name'])
@app.post('/api/auth/logout')
@auth
def logout():
 token=request.headers.get('Authorization','').removeprefix('Bearer ')
 with db.tx() as c:c.execute('DELETE FROM edu_sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),))
 return jsonify(ok=True)
@app.route('/api/groups',methods=['GET','POST'])
@auth
def groups():
 if request.method=='POST':return jsonify(id=db.add_group(request.teacher,request.json.get('name',''))),201
 return jsonify(db.groups(request.teacher))
@app.route('/api/tests',methods=['GET','POST'])
@auth
def tests():
 if request.method=='POST':
  b=request.json;category=int(b['category']);topics=json.loads((Path(__file__).parent/'topics.json').read_text())
  if str(category) not in topics:raise ValueError('Неизвестная тема')
  aid=db.assign(request.teacher,int(b['group']),category,int(b['count']),int(b['minutes']),float(b['deadline']),teachers()[request.teacher]['name'],topics[str(category)])
  return jsonify(id=aid),201
 with db.tx() as c:
  rows=[dict(r) for r in c.execute('SELECT * FROM edu_assignments WHERE teacher=? ORDER BY id DESC',(request.teacher,))]
  for row in rows:row['notifications']=[dict(r) for r in c.execute('SELECT o.status,COUNT(*) count FROM edu_outbox o JOIN edu_attempts t ON t.id=o.attempt_id WHERE t.assignment_id=? GROUP BY o.status',(row['id'],))]
 return jsonify(rows)
@app.get('/api/questions')
@auth
def question_list():
 category=int(request.args.get('category',0));offset=int(request.args.get('offset',0))
 if category not in range(11) or offset<0:raise ValueError('Неверный фильтр')
 return jsonify(db.questions(request.teacher,category,request.args.get('status','all'),request.args.get('q','')[:200],offset))
@app.get('/api/questions/status')
@auth
def question_status():return jsonify(db.bank_status(request.teacher))
@app.get('/api/questions/sources')
@auth
def question_sources():
 bank=json.loads((Path(__file__).parent/'question_bank.json').read_text())
 return jsonify(sources=bank.get('sources',[]),note=bank.get('editorial_note',''))
@app.post('/api/questions/publication')
@auth
def question_publication():
 body=request.get_json(silent=True) or {}
 return jsonify(updated=db.publish(request.teacher,body.get('ids'),body.get('published')))
@app.get('/api/results')
@auth
def results():return jsonify(db.report(request.teacher))
@app.get('/')
def index():return send_from_directory(app.static_folder,'index.html')
@app.get('/<path:path>')
def assets(path):return send_from_directory(app.static_folder,path)
