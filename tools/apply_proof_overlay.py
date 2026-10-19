"""Apply the accepted <=5 proof overlay to exact catalogue diagrams."""
import argparse,json
from pathlib import Path

def apply(site):
 overlay=json.loads((site/'data/resolved-pairs.json').read_text())
 path=site/'data/planar-through-5.json';data=json.loads(path.read_text());records={r['id']:r for r in data['records']}
 for entry in overlay['entries']:
  r=records[entry['id']]
  if r['space']!=entry['space'] or r['gauss']!=entry['gauss']:raise ValueError('Proof overlay diagram mismatch: '+entry['id'])
  if r['status'] not in (entry['previousStatus'],entry['status']):raise ValueError('Unexpected status: '+entry['id'])
 for entry in overlay['entries']:
  r=records[entry['id']];r['status']=entry['status'];r['provenance']['catalogueStatus']=entry['previousStatus']
  r['provenance']['proofResolution']={'pair':entry['pair'],'result':entry['result'],'source':'data/resolved-pairs.json'}
  r['provenance']['notes']='Prime in the accepted complete planar catalogue through five crossings, with its formerly unresolved pair settled by the proof overlay. The historical source label was candidate_prime. Matching invariants alone do not establish equivalence.'
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
 print('Applied',len(overlay['entries']),'exact-diagram proof resolutions')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--site',type=Path,default=Path(__file__).resolve().parents[1]/'site');a=p.parse_args();apply(a.site)
