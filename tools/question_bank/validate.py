import json,re,math,collections
from fractions import Fraction
from pathlib import Path
b=json.loads((Path(__file__).resolve().parents[2]/'question_bank.json').read_text());checked=0
for q in b['questions']:
 t=q['text'];a=next(o['text'] for o in q['options'] if o['is_correct'])
 expected=None
 if t.startswith('Матрица: TP='):
  tp,fp,fn,tn=map(int,re.findall(r'(?:TP|FP|FN|TN)=(\d+)',t));expected=Fraction(tp+tn,tp+fp+fn+tn)
 elif t.startswith('При TP='):
  vals=dict((k,int(v)) for k,v in re.findall(r'(TP|FP|FN)=(\d+)',t));tp=vals['TP']
  if 'F1' in t:
   precision=Fraction(tp,tp+vals['FP']);recall=Fraction(tp,tp+vals['FN']);expected=2/(1/precision+1/recall)
  elif 'precision' in t:expected=Fraction(tp,tp+vals['FP'])
  else:expected=Fraction(tp,tp+vals['FN'])
 elif t.startswith('P(H)='):
  p=Fraction(re.search(r'P\(H\)=([\d.]+)',t)[1]);population=10000
  hits=population*p*Fraction(4,5);false=population*(1-p)*Fraction(1,5);expected=hits/(hits+false)
 elif t.startswith('Полносвязный слой:'):
  n,m=map(int,re.findall(r'\d+',t)[:2]);edges=[(i,j) for i in range(n) for j in range(m)];expected=len(edges)+len(range(m))
 elif t.startswith('В causal attention'):
  l=int(re.search(r'длины (\d+)',t)[1]);expected=sum(j<=i for i in range(l) for j in range(l))
 elif t.startswith('На четырёхсвязной'):
  x,y=map(int,re.search(r'цель \((\d+),(\d+)\)',t).groups());expected=sum([abs(x-1),abs(y-2)])
 if expected is not None:
  assert math.isclose(float(a.replace(',','.')),float(expected),abs_tol=.00000051),(q['id'],a,expected);checked+=1
print('Independent checks:',checked,'(metrics, Bayes, layer connections, causal mask, paths)')
print('Types:',dict(collections.Counter(q['question_type'] for q in b['questions'])))
print('Correct option positions:',dict(collections.Counter(next(i+1 for i,o in enumerate(q['options']) if o['is_correct']) for q in b['questions'])))
