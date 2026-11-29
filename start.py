"""BotHost entry point: one container, two monitored processes, one durable DB."""
import os,sys,signal,subprocess,time
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ.setdefault('EDUCATION_DB','/app/data/education.sqlite3')
os.environ.setdefault('USERS_FILE','/app/data/users.json')
os.environ.setdefault('FEEDBACK_FILE','/app/data/feedback.json')

def run():
 from education import Education
 db=Education()
 with db.tx() as c:empty=c.execute('SELECT COUNT(*) FROM edu_questions').fetchone()[0]==0
 if empty:db.import_bank(str(ROOT/'question_bank.json'))
 port=int(os.getenv('PORT','8000'))
 children=[]
 def stop(*args):
  for p in children:
   if p.poll() is None:p.terminate()
 signal.signal(signal.SIGTERM,lambda *args:(_ for _ in ()).throw(KeyboardInterrupt()))
 signal.signal(signal.SIGINT,lambda *args:(_ for _ in ()).throw(KeyboardInterrupt()))
 try:
  children.append(subprocess.Popen([sys.executable,'-m','gunicorn','--bind',f'0.0.0.0:{port}','--workers','1','--access-logfile','-','admin_web:app']))
  children.append(subprocess.Popen([sys.executable,'bot.py']))
  while all(p.poll() is None for p in children):time.sleep(.5)
  return 1
 except KeyboardInterrupt:return 0
 finally:
  stop()
  for p in children:
   try:p.wait(timeout=12)
   except subprocess.TimeoutExpired:p.kill();p.wait()
if __name__=='__main__':sys.exit(run())
