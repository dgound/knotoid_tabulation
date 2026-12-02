#!/usr/bin/env python3
"""Exact closed signed Gauss-code checks for selected classical mirror cases.

Read-only inputs: historical named knot-type tables. A crossing-free closing
arc is allowed because the audited tail/head region is common. We compare
oriented cyclic codes up to basepoint change and first-appearance relabeling.
"""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path

HERE=Path(__file__).resolve().parent
FIG=Path('/Users/dimos/Documents/GitHub/knotoid_classification_code/output/manuscript_integration_20261002/figures')
OUT=HERE/'closed_gauss_mirror_checks.json'
CASES=[('plane','4_1','primes_5_crossings_plane.txt'),('sphere','4_1','primes_6_crossings_sphere_with_external_region.txt'),('sphere','6_3','primes_6_crossings_sphere_with_external_region.txt')]
def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def normalize(word:list[int], old_signs:list[str]):
    old_to_new={}; norm=[]
    for visit in word:
        old=abs(visit)
        if old not in old_to_new: old_to_new[old]=len(old_to_new)+1
        norm.append(old_to_new[old] if visit>0 else -old_to_new[old])
    if set(old_to_new)!=set(range(1,len(old_to_new)+1)) or len(old_signs)!=len(old_to_new):
        raise ValueError('malformed signed Gauss code')
    new_signs=['']*len(old_to_new)
    for old,new in old_to_new.items(): new_signs[new-1]=old_signs[old-1]
    return tuple(norm),''.join(new_signs)
def match_orbit(word:list[int],signs:list[str],target):
    matches=[]; n=len(word)
    for shift in range(n):
        cyclic=word[shift:]+word[:shift]
        if normalize(cyclic,signs)==target: matches.append(shift)
    return matches
def record(space,name,filename):
    path=FIG/space/filename
    with path.open(newline='') as f: row=next(r for r in csv.DictReader(f,delimiter='\t') if r['name']==name)
    if row['is.knottype']!='TRUE': raise ValueError(f'{name} is not marked knot-type')
    word=list(map(int,row['gc1'].split())); signs=list(row['gc2']); ext=list(map(int,row['gc3'].split()))
    n=len(signs)
    if len(word)!=2*n or set(map(abs,word))!=set(range(1,n+1)): raise ValueError('bad Gauss word')
    original=normalize(word,signs)
    mirrored_signs=['+' if x=='-' else '-' for x in signs]
    # In the manuscript's involution convention, mir switches both over/under
    # visits and crossing signs. sym switches crossing signs alone.
    mirror_word=[-x for x in word]
    mirror_matches=match_orbit(mirror_word,mirrored_signs,original)
    sym_matches=match_orbit(word,mirrored_signs,original)
    mirror_witness=None
    if mirror_matches:
        shift=mirror_matches[0]; cyclic=mirror_word[shift:]+mirror_word[:shift]
        mword,msigns=normalize(cyclic,mirrored_signs)
        mirror_witness={'zero_based_cyclic_shift':shift,'normalized_word':list(mword),'normalized_signs':msigns}
    reversed_matches=match_orbit(list(reversed(word)),signs,original)
    return {'space':space,'name':name,'source_file':str(path),'source_sha256':sha(path),'source_gauss_word':word,'source_signs':''.join(signs),'source_exterior_arcs':ext,'knot_type_flag':row['is.knottype'],'canonical_oriented_cyclic_code':{'word':list(original[0]),'signs':original[1]},'mirror_comparison':{'operation':'mir','transformation':'negate every visit (swap over/under) and negate every crossing sign; allow all cyclic basepoint shifts and first-appearance crossing relabeling','matching_cyclic_shifts_zero_based':mirror_matches,'exact_code_match':bool(mirror_matches),'witness':mirror_witness},'symmetry_comparison':{'operation':'sym','transformation':'retain visits and negate crossing signs; allow all cyclic basepoint shifts and first-appearance crossing relabeling','matching_cyclic_shifts_zero_based':sym_matches,'exact_code_match':bool(sym_matches)},'reversal_comparison':{'transformation':'reverse cyclic traversal; retain old-label crossing signs; allow all cyclic shifts and first-appearance relabeling','matching_cyclic_shifts_zero_based':reversed_matches,'exact_code_match':bool(reversed_matches)}}
rows=[record(*c) for c in CASES]
result={'schema':'closed-signed-gauss-mirror-checks-v2','method':'The tail and head lie in a common region, so close by an arc in that face with no added crossings. Equality of normalized oriented cyclic signed Gauss codes is sufficient for oriented diagram equivalence; failure to match is inconclusive because knot isotopy can require Reidemeister moves. Sphere comparisons use no designated exterior.','normalization':'Cyclic shift along the oriented closed curve; relabel crossings by first occurrence, with crossing sign transported from the old label. Under this repository convention mir negates each visit (swapping over/under) and each crossing sign; sym negates crossing signs and retains visits. Reversal reverses cyclic traversal and retains crossing signs on old labels.','cases':rows,'summary':{'mirror_exact_matches':[f"{r['space']}:{r['name']}" for r in rows if r['mirror_comparison']['exact_code_match']],'mirror_inconclusive':[f"{r['space']}:{r['name']}" for r in rows if not r['mirror_comparison']['exact_code_match']],'sym_exact_matches':[f"{r['space']}:{r['name']}" for r in rows if r['symmetry_comparison']['exact_code_match']],'sym_inconclusive':[f"{r['space']}:{r['name']}" for r in rows if not r['symmetry_comparison']['exact_code_match']],'reversal_exact_matches':[f"{r['space']}:{r['name']}" for r in rows if r['reversal_comparison']['exact_code_match']]}}
OUT.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'output':str(OUT),'summary':result['summary'],'script_sha256':sha(Path(__file__))},indent=2))
