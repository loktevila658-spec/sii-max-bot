import json,random,hashlib,pathlib,re,collections
ROOT=pathlib.Path(__file__).parent
rows=[]
def add(cat,question,answer,wrong1,wrong2,explanation,source,locator,kind='concept',verified=None):
 assert len({str(answer),str(wrong1),str(wrong2)})==3,(question,answer,wrong1,wrong2)
 i=10000+len(rows)+1;opts=[{'text':str(answer),'is_correct':True},{'text':str(wrong1),'is_correct':False},{'text':str(wrong2),'is_correct':False}];random.Random(i).shuffle(opts)
 for j,o in enumerate(opts):o.update(id=i*10+j,position=j+1)
 rows.append(dict(id=i,category_id=cat,family_id='v2-'+str(i),text=question,options=opts,explanation=explanation,source_ids=[source],source_locator=locator,source_scope='Авторское задание по указанному разделу; не экзаменационный вопрос вуза',difficulty='basic' if kind=='concept' else 'intermediate',question_type=kind,review_status='draft',validation_status='answer_checked',verification=verified or 'Предметная проверка ключа и альтернатив при подготовке',version=2))
def concepts(cat,text,source,locator):
 for line in text.strip().splitlines():
  parts=line.split('|');assert len(parts)==5,line
  add(cat,*parts,source,locator)
