from audit_new_pairs import pmul,pinv,powp,pc,ctype,code,subgroup
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent
out=[]
for row in json.loads((ROOT/'audit_new_pairs.json').read_text()):
 if row['label']!=19:continue
 for t in row['table']:
  if not t['success']:continue
  b=tuple(map(int,t['images']['8']));h=tuple(map(int,t['h']))
  assert ctype(h)==[1,4]
  choices=[('hb^{-1}',pmul(h,pinv(b))),('h^2b',pmul(h,h,b)),('hb',pmul(h,b)),('h^{-1}b',pmul(pinv(h),b))]
  for word,p in choices:
   if ctype(p)!=[5]:continue
   k=next((k for k in [2,3] if pc(h,p)==powp(p,k)),None)
   forms=[(r,s) for r in range(5) for s in range(4) if pmul(powp(p,r),powp(h,s))==b]
   if k is not None and forms:break
  else:raise ValueError(t)
  assert len({pmul(powp(p,r),powp(h,s)) for r in range(5) for s in range(4)})==20
  assert subgroup([b,h])==subgroup([p,h])
  out.append({'reverse':row['reverse'],'ij':t['ij'],'u':t['u'],'h':code(h),'p':code(p),'p_word':word,'k':k,'b_powers':forms[0]})
print(json.dumps(out,indent=2));(ROOT/'head_certificates.json').write_text(json.dumps(out,indent=2)+'\n')
