#!/usr/bin/env python3
"""Direct all-eight native arrow-polynomial necessary-invariant screen.

No symmetry transformation law for the polynomial is assumed: each transformed
Gauss code is submitted to the pinned Knoto-ID executable independently.
"""
import argparse, collections, hashlib, importlib.util, json, re, subprocess, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
PARSER_PATH=HERE/'pinned_solver'/'arrow_polynomial.py'
spec=importlib.util.spec_from_file_location('arrow_polynomial',PARSER_PATH)
arrow=importlib.util.module_from_spec(spec);spec.loader.exec_module(arrow)
SYMMETRY_SCRIPT=HERE/'recompute_symmetry_screen.py'
spec2=importlib.util.spec_from_file_location('symmetry_screen',SYMMETRY_SCRIPT)
sym=importlib.util.module_from_spec(spec2);spec2.loader.exec_module(sym)
ENGINE=Path('/Users/dimos/Documents/GitHub/Knoto-ID/build-speed/src/polynomial_invariant')
DEFAULT_PLANAR=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
DEFAULT_SPHERE=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json')


def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def gauss_line(rec,bit):
 g=rec['gauss']; w,s,e=sym.transform(g['visits'],g['signs'],g['exterior'],int(rec['crossings']),bit)
 return ' '.join(map(str,w))+' '+s+(' '+' '.join(map(str,e)) if e else '')

def invoke_chunk(name,bit,records,spherical,outdir):
 io=outdir/'engine_io';io.mkdir(exist_ok=True)
 inp=io/f'{name}_bit{bit}.gauss'; log=io/f'{name}_bit{bit}.log'
 inp.write_text('\n'.join(gauss_line(r,bit) for r in records)+'\n')
 cmd=[str(ENGINE),'--input-format=gauss','--closure-method=open','--arrow-polynomial',
      '--nb-moves-III=0','--nb-unsuccessfull-moves-III=0','--seed=1']
 if not spherical:cmd.append('--planar')
 cmd.append(str(inp))
 t=time.monotonic();p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 log.write_text(p.stdout)
 if p.returncode:raise RuntimeError(f'{name} bit {bit}: engine exit {p.returncode}; see {log}')
 raw=re.findall(r'^Polynomial:\s*(.*?)\s*$',p.stdout,re.M)
 if len(raw)!=len(records):raise RuntimeError(f'{name} bit {bit}: got {len(raw)} polynomial rows, expected {len(records)}; see {log}')
 if any(x=='TIMEOUT' for x in raw):raise RuntimeError(f'{name} bit {bit}: timeout output; see {log}')
 parsed=[arrow.parse_polynomial(x) for x in raw]
 return raw,parsed,{'bit':bit,'command':cmd,'input_path':str(inp),'input_sha256':sha(inp),
  'log_path':str(log),'log_sha256':sha(log),'record_count':len(records),'wall_seconds':round(time.monotonic()-t,3)}

def first_mismatch(vector,shift):
 for g in range(8):
  h=g^shift
  if vector[g]!=vector[h]:
   return {'g':g,'g_xor_shift':h,'polynomial_g':arrow.polynomial_key_text(vector[g]),
      'polynomial_g_xor_shift':arrow.polynomial_key_text(vector[h])}
 return None

def process_dataset(name,path,spherical,outdir):
 records=json.loads(path.read_text())['records']
 if spherical:records=[r for r in records if r.get('status')=='prime']
 all_raw=[None]*len(records); all_keys=[None]*len(records); runs=[]; start=time.monotonic()
 for bit in range(8):
  raws,keys,meta=invoke_chunk(name,bit,records,spherical,outdir)
  runs.append(meta)
  for i,(raw,key) in enumerate(zip(raws,keys)):
   if all_raw[i] is None:all_raw[i]=[None]*8;all_keys[i]=[None]*8
   all_raw[i][bit]=raw;all_keys[i][bit]=key
  print(f'{name}: direct arrow bit {bit} complete ({len(records)} diagrams; {meta["wall_seconds"]:.2f}s)',flush=True)
 results=[]; base_crosscheck=[]
 for i,r in enumerate(records):
  inv=r['invariants']['arrow' if spherical else 'loop_arrow']
  expected=arrow.parse_polynomial(inv['value'])
  direct=all_keys[i][0]
  base_crosscheck.append({'id':r['id'],'match':direct==expected,
    'catalogue_key':arrow.polynomial_key_text(expected),'direct_key':arrow.polynomial_key_text(direct)})
  ops={}
  for shift,opname in sym.BITS.items():
   witness=first_mismatch(all_keys[i],shift)
   ops[str(shift)]={'name':opname,'status':'obstructed' if witness else 'unknown','witness':witness}
  results.append({'id':r['id'],'crossings':int(r['crossings']),'published_status':r.get('status'),
    'screen_status':'necessary_invariant_obstruction_or_unknown','operations':ops})
 target=outdir/f'{name}_arrow_per_diagram.jsonl'
 with target.open('w') as f:
  for r in results:f.write(json.dumps(r,separators=(',',':'))+'\n')
 summary={}
 for row in results:
  n=str(row['crossings']); summary.setdefault(n,{})
  for b,op in row['operations'].items():
   x=summary[n].setdefault(b,{'name':op['name'],'obstructed':0,'unknown':0})
   x[op['status']]+=1
 return {'dataset':name,'source_path':str(path),'source_sha256':sha(path),'record_count':len(records),
   'polynomial_source':'native Knoto-ID direct CLI output for each transformed signed extended Gauss code; exact parsed Laurent polynomial key comparison.',
   'all_base_values_match_catalogue':all(x['match'] for x in base_crosscheck),
   'base_catalogue_mismatches':[x for x in base_crosscheck if not x['match']],
   'engine_runs':runs,'engine_runtime_seconds':round(time.monotonic()-start,3),
   'crossing_operation_summary':{n:{b:byop[b] for b in sorted(byop,key=int)} for n,byop in sorted(summary.items(),key=lambda x:int(x[0]))},
   'per_diagram_path':str(target),'per_diagram_sha256':sha(target)}

def main():
 global ENGINE
 ap=argparse.ArgumentParser();ap.add_argument('--planar',type=Path,default=DEFAULT_PLANAR);ap.add_argument('--spherical',type=Path,default=DEFAULT_SPHERE);ap.add_argument('--out',type=Path,default=HERE/'results');ap.add_argument('--engine',type=Path,default=ENGINE);args=ap.parse_args()
 ENGINE=args.engine
 args.out.mkdir(parents=True,exist_ok=True)
 manifest={'schema':'direct-native-arrow-symmetry-screen-v1','interpretation':'Necessary-invariant screen only; an exact polynomial mismatch obstructs the operation if the polynomial is invariant for the stated category. Equal polynomial vectors are UNKNOWN, never positive evidence.',
  'comparison':'For operation shift s, compare all eight directly computed exact parsed polynomials P(bit=g) and P(bit=g XOR s), for every g=0..7.',
  'engine':{'path':str(ENGINE),'sha256':sha(ENGINE),'version_output':subprocess.run([str(ENGINE),'--version'],capture_output=True,text=True).stdout.strip(),
   'cli_flags':['--input-format=gauss','--closure-method=open','--arrow-polynomial','--nb-moves-III=0','--nb-unsuccessfull-moves-III=0','--seed=1','--planar for plane only'],
   'formula_transform_implementation':str(SYMMETRY_SCRIPT),'direct_per_transform':True},
  'polynomial_parser':{'path':str(PARSER_PATH),'sha256':sha(PARSER_PATH),'format':'exact sorted Laurent monomial/numerator/denominator tuples; L-variable names preserved.'},
  'datasets':[]}
 for name,path,sph in [('planar',args.planar,False),('spherical',args.spherical,True)]:
  manifest['datasets'].append(process_dataset(name,path,sph,args.out))
 p=args.out/'arrow_summary.json';p.write_text(json.dumps(manifest,indent=2)+'\n')
 print(json.dumps({'summary':str(p),'sha256':sha(p),'base_matches':[(d['dataset'],d['all_base_values_match_catalogue']) for d in manifest['datasets']]},indent=2))
if __name__=='__main__':main()
