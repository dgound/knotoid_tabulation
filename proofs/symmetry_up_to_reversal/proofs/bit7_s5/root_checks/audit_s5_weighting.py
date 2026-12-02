#!/usr/bin/env python3
"""Check exact conjugacy-class weighting identities and profile sums for S5 runs."""
import json,itertools,hashlib
from collections import Counter
from pathlib import Path
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694');U=W/'symmetry_recomputation_20261201/up_to_reversal';OUT=U/'planar_exterior_s5_20261201/root_checks';S5=OUT.parent/'s5'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ctype(p):
 seen=set();lens=[]
 for i in range(5):
  if i not in seen:
   j=i;l=0
   while j not in seen:seen.add(j);l+=1;j=p[j]
   lens.append(l)
 return tuple(sorted(lens,reverse=True))
def parse(path):
 h={};profile={}
 for line in Path(path).read_text().splitlines():
  f=line.split('\t')
  if f[0]=='P':profile[tuple(f[1:8])]=int(f[8])
  elif len(f)>1:h[f[0]]=f[1]
 return h,profile

def main():
 classes=Counter(ctype(p) for p in itertools.permutations(range(5)))
 assert len(classes)==7 and sum(classes.values())==120
 class_sizes=sorted(classes.values()); assert class_sizes==[1,10,15,20,20,24,30]
 pre=json.load(open(S5/'preflight.json')); prim=json.load(open(S5/'batch_summary.json'))
 targets=json.load(open(OUT/'target_run_manifest.json')); alt=json.load(open(OUT/'target_alt_tietze_manifest.json'))
 alt_by={r['id']:r for r in alt['records']};target_by={r['id']:r for r in targets['cases']}
 checks=[]
 for c in [r for r in pre['records'] if not r.get('positive_control')]:
  ident=c['id'];src=S5/'results'/f'{ident}_S5.tsv';tinfo=target_by[ident]
  if ident in alt_by: tgt=Path(alt_by[ident]['profile_path'])
  else:tgt=Path(tinfo['target_profile_path'])
  sh,sp=parse(src);th,tp=parse(tgt)
  nfree=int(sh['free_generators']);raw=120**nfree;norm=7*(120**(nfree-1));weighted=sum(sp.values())
  pred={(k[0],k[4],k[3],k[2],k[1],k[6],k[5]):v for k,v in sp.items()};diffs=[k for k in set(pred)|set(tp) if pred.get(k,0)!=tp.get(k,0)]
  native_mis=int(sh['revrot_profile_mismatched_keys']); calc_mis=sum(sp[k]!=sp.get((k[0],k[4],k[3],k[2],k[1],k[6],k[5]),0) for k in sp)
  row={'id':ident,'source_status':sh.get('status'),'target_status':th.get('status'),'free_generators':nfree,'raw_assignment_count_formula':raw,'raw_assignment_count_header':int(sh['raw_assignments']),'normalized_assignment_count_formula':norm,'normalized_assignment_count_header':int(sh['normalized_assignments']),'enumerated_normalized_assignments':int(sh['assignments_examined']),'source_profile_sum':weighted,'source_weighted_homomorphism_header':int(sh['weighted_homomorphism_count']),'profile_sum_equals_weighted_total':weighted==int(sh['weighted_homomorphism_count']),'accepted_reduced_assignments':int(sh['accepted_reduced_assignments_unweighted']),'reconstructed_original_relator_checks':int(sh['original_relators_reconstructed_and_verified']),'all_accepted_checks_reconstructed_original_relators':sh['accepted_reduced_assignments_unweighted']==sh['original_relators_reconstructed_and_verified'],'computed_source_T_mismatch_keys':calc_mis,'native_source_T_mismatch_keys':native_mis,'native_mismatch_count_agrees':calc_mis==native_mis,'target_vs_T_source_mismatch_keys':len(diffs),'target_exactly_T_source_profile':not diffs,'source_weighted_total_equals_target':int(sh['weighted_homomorphism_count'])==int(th['weighted_homomorphism_count']),'source_result_sha256':sha(src),'target_result_sha256':sha(tgt)}
  checks.append(row)
 bad=[r for r in checks if r['source_status']!='complete' or r['target_status']!='complete' or r['raw_assignment_count_formula']!=r['raw_assignment_count_header'] or r['normalized_assignment_count_formula']!=r['normalized_assignment_count_header'] or r['normalized_assignment_count_header']!=r['enumerated_normalized_assignments'] or not r['profile_sum_equals_weighted_total'] or not r['all_accepted_checks_reconstructed_original_relators'] or not r['native_mismatch_count_agrees'] or r['target_vs_T_source_mismatch_keys'] or not r['source_weighted_total_equals_target']]
 report={'schema':'s5-conjugacy-weighting-count-audit-v1','scope':'All 36 complete source and bit7 target S5 profiles; class-size weighting, assignment totals, accepted original-relator reconstruction totals, profile totals, T permutation comparison','s5_conjugacy_classes':len(classes),'s5_class_sizes_by_cycle_type':{','.join(map(str,k)):v for k,v in sorted(classes.items())},'class_size_sum':sum(classes.values()),'normalized_slice_count_factor':len(classes),'normalized_assignment_formula':'sum_C |G|^(r-1)=7*120^(r-1)','raw_assignment_formula':'120^r','weighting_identity':'sum_C |C|*120^(r-1)=120^r; simultaneous conjugation preserves relators and every cycle-type/subgroup-order profile key','records':checks,'case_count':len(checks),'failed_cases':[r['id'] for r in bad],'error_count':len(bad)}
 p=OUT/'s5_weighting_count_audit.json';p.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'cases':len(checks),'errors':len(bad),'sha256':sha(p)},indent=2))
if __name__=='__main__':main()
