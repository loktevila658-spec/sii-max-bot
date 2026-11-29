import asyncio,logging,os,json
from maxapi.types import CallbackButton,ButtonsPayload,Attachment
from education import Education
log=logging.getLogger(__name__)
def keyboard(items):
 return Attachment(type='inline_keyboard',payload=ButtonsPayload(buttons=[[CallbackButton(text=text,payload=payload)] for text,payload in items]))
class EducationBot:
 def __init__(self,bot):self.bot=bot;self.db=Education()
 async def show(self,uid,chat,attempt,state):
  if state['status']=='completed':await self.bot.send_message(chat_id=chat,text='Тестирование завершено. Ответы переданы преподавателю.');return
  if state['status']=='expired':await self.bot.send_message(chat_id=chat,text='Время прохождения тестирования истекло. Сохранённые ответы переданы преподавателю.');return
  if state['status']=='pending':return
  # MAX buttons stay short; full choices are in the message.
  choices='\n\n'.join(f'{i}. {o["text"]}' for i,o in enumerate(state['options'],1))
  await self.bot.send_message(chat_id=chat,text=f'Вопрос {state["position"]} из {state["total"]}\n\n{state["text"]}\n\n{choices}',attachments=[keyboard([(str(i),f'edu:answer:{attempt}:{state["id"]}:{o["id"]}') for i,o in enumerate(state['options'],1)])])
 async def message(self,uid,chat,text):
  # Registration is separate from dictionary state; /dictionary always escapes it.
  if str(uid) in os.getenv('TEACHER_MAX_IDS','').split(',') and text=='/start':return False
  s=self.db.student(uid)
  if text=='/dictionary':return False
  if text=='/start' and (not s or s['stage']!='done'):
   if not s:reply=self.db.register(uid,chat,'')
   else:reply={'first':'Введите ваше имя:','last':'Введите вашу фамилию:','group':'Введите код группы:'}[s['stage']]
   policy=os.getenv('REGISTRATION_NOTICE','Регистрация для учебных тестов: имя, фамилия, группа и ответы будут доступны преподавателю. Для использования только словаря отправьте /dictionary.')
   await self.bot.send_message(chat_id=chat,text=policy+'\n\n'+reply);return True
  if s and s['stage']!='done' and not text.startswith('/'):
   await self.bot.send_message(chat_id=chat,text=self.db.register(uid,chat,text));return True
  if text in ('/start','/continue') and s and s['stage']=='done':
   with self.db.tx() as c:r=c.execute("SELECT t.id,a.topic FROM edu_attempts t JOIN edu_assignments a ON a.id=t.assignment_id WHERE t.user_id=? AND t.status IN ('pending','active') AND a.deadline>strftime('%s','now') ORDER BY a.deadline LIMIT 1",(str(uid),)).fetchone()
   if r:await self.bot.send_message(chat_id=chat,text='Вам назначено тестирование: '+r['topic'],attachments=[keyboard([('Пройти тест',f'edu:start:{r["id"]}')])])
   return text=='/continue'
  return False
 async def callback(self,uid,chat,payload):
  if not payload or not payload.startswith('edu:'):return False
  try:
   parts=payload.split(':');attempt=int(parts[2])
   if parts[1]=='start' and len(parts)==3:state=self.db.current(uid,attempt,start=True)
   elif parts[1]=='answer' and len(parts)==5:state=self.db.answer(uid,attempt,int(parts[3]),int(parts[4]))
   else:raise ValueError('Неизвестная кнопка')
   await self.show(uid,chat,attempt,state)
  except (ValueError,PermissionError) as e:await self.bot.send_message(chat_id=chat,text=str(e))
  return True
 async def notifications(self):
  while True:
   try:
    n=self.db.claim_notice()
    if n:
     try:
      await self.bot.send_message(chat_id=n['chat_id'],text=f'{n["teacher_name"]} назначил(а) вам тестирование.\nТема: {n["topic"]}',attachments=[keyboard([('Пройти тест',f'edu:start:{n["attempt_id"]}')])]);self.db.finish_notice(n['id'],True)
     except Exception:log.warning('Test notification failed id=%s',n['id']);self.db.finish_notice(n['id'],False)
     await asyncio.sleep(.3)
    else:await asyncio.sleep(2)
   except asyncio.CancelledError:raise
   except Exception:log.exception('Notification worker failed');await asyncio.sleep(5)
