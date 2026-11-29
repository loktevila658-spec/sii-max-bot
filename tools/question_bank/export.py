from tasks import *
import sqlite3,html,sys
REPO=ROOT.parents[1]
OUT=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else REPO/"bank_export"
OUT.mkdir(parents=True,exist_ok=True)
sources=[
(1,'ИТМО: Системы искусственного интеллекта, 2024','https://books.ifmo.ru/file/pdf/3308.pdf','Учебно-методическое пособие'),
(2,'ИТМО: Викиконспекты, алгоритм A*','https://neerc.ifmo.ru/wiki/index.php?title=Алгоритм_A*','Конспект'),
(3,'МГУ: Доленко, нечёткая логика, 2023','https://teach-in.ru/lecture/2023-04-21-Dolenko','Видеолекция; 17:17, 32:04, 52:57'),
(4,'ВШЭ: курс машинного обучения, Е. Соколов','https://github.com/esokolov/ml-course-hse','Лекции и семинары'),
(5,'МФТИ: Deep Learning School, часть 1','https://dls.samcs.ru/part1','Программа и ссылки на учебные материалы'),
(6,'ИТМО: Введение в модели трансформеров, 2026','https://books.ifmo.ru/file/pdf/3549.pdf','Учебно-методическое пособие'),
(7,'ВШЭ: Введение в MLOps, 2025/2026','https://www.hse.ru/edu/courses/1048978208','Программа дисциплины, тематический ориентир'),
(8,'Lewis et al.: Retrieval-Augmented Generation','https://arxiv.org/abs/2005.11401','Оригинальная исследовательская статья'),
(9,'scikit-learn: Common pitfalls','https://scikit-learn.org/stable/common_pitfalls.html','Официальная документация: preprocessing и data leakage')]
sources=[dict(id=i,title=t,url=u,kind=k,accessed='2026-11-29') for i,t,u,k in sources]
# Тематические источники не выдаются за дословное происхождение авторских вопросов.
for i,q in enumerate(rows):
 cat=q['category_id']
 if i>=300:
  # Реальное семейство вычислительного приёма: 7 вариантов, а не 7 новых понятий.
  q['family_id']=f'v2-task-{cat}-{(i-300)%10+1}'
  q['variant_index']=(i-300)//100+1
 if cat==1:q['source_locator']='Логический и основанный на данных подходы, с. 6; авторские задачи об агентах'
 if cat==5:q['source_locator']='17:17, 32:04, 52:57; вероятностные задачи — авторское дополнение'
 if cat in (6,7):q['source_ids'].append(9)
 if cat==9:q['source_ids'].append(8)
 # Все ключи подготовлены, публикация является отдельным решением преподавателя.
 q['validation_status']='structural_and_calculation_checks' if q['question_type']=='calculation' else 'author_reviewed_not_external_expert'
 q['review_status']='draft'
counts=collections.Counter(q['category_id'] for q in rows)
assert counts=={i:100 for i in range(1,11)},counts
assert len({q['text'] for q in rows})==1000
assert len({q['id'] for q in rows})==1000
assert len({o['id'] for q in rows for o in q['options']})==3000
for q in rows:
 assert len(q['options'])==3 and sum(o['is_correct'] for o in q['options'])==1
 assert q['explanation'] and q['source_ids']
 if q['question_type']=='calculation':
  v=float(next(o['text'] for o in q['options'] if o['is_correct']).replace(',','.'))
  assert abs(v-q['verification']['expected'])<1e-6
categories=[{'id':int(k),'name':v} for k,v in json.loads((REPO/'topics.json').read_text()).items()]
bank={'version':2,'generated_at':'2026-11-29','categories':categories,'sources':sources,'questions':rows,'editorial_note':'Авторский учебный банк: 300 теоретических вопросов и 700 расчётных/ситуационных вариантов по 100 схемам. 400 семейств всего. Это не 1000 разных учебных целей. Ключи проверены автором, численные значения и структура дополнительно проверены автоматически. Независимая экспертиза преподавателем не проводилась; публикация через кабинет.'}
for p in [REPO/'question_bank.json',OUT/'sii_questions_v2.json']:
 pathlib.Path(p).write_text(json.dumps(bank,ensure_ascii=False,indent=2))
p=(OUT/'sii_questions_v2.sqlite3');p.unlink(missing_ok=True)
c=sqlite3.connect(p);c.executescript('CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT); CREATE TABLE sources(id INTEGER PRIMARY KEY,title TEXT,url TEXT,kind TEXT,accessed TEXT); CREATE TABLE questions(id INTEGER PRIMARY KEY,category_id INTEGER REFERENCES categories(id),family_id TEXT,text TEXT,explanation TEXT,review_status TEXT,payload TEXT); CREATE TABLE options(id INTEGER PRIMARY KEY,question_id INTEGER REFERENCES questions(id),text TEXT,is_correct INTEGER,position INTEGER);')
c.executescript('PRAGMA foreign_keys=ON; CREATE TABLE question_sources(question_id INTEGER REFERENCES questions(id),source_id INTEGER REFERENCES sources(id),PRIMARY KEY(question_id,source_id)); CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);')
c.execute('INSERT INTO metadata VALUES(?,?)',('editorial_note',bank['editorial_note']))
c.executemany('INSERT INTO categories VALUES(:id,:name)',categories)
c.executemany('INSERT INTO sources VALUES(:id,:title,:url,:kind,:accessed)',sources)
for q in rows:
 c.execute('INSERT INTO questions VALUES(?,?,?,?,?,?,?)',(q['id'],q['category_id'],q['family_id'],q['text'],q['explanation'],'draft',json.dumps(q,ensure_ascii=False)))
 for sid in q['source_ids']:c.execute('INSERT INTO question_sources VALUES(?,?)',(q['id'],sid))
 for o in q['options']:c.execute('INSERT INTO options VALUES(?,?,?,?,?)',(o['id'],q['id'],o['text'],o['is_correct'],o['position']))
assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
assert not c.execute('PRAGMA foreign_key_check').fetchall()
c.commit();c.close()
print('Validated:',dict(counts),'options:',3000,'correct:',1000,'families:',len(set(q['family_id'] for q in rows)))
