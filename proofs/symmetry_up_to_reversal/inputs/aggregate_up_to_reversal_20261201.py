#!/usr/bin/env python3
"""Aggregate exact/obstructed/unknown symmetry status modulo orientation reversal.

Consumes the existing catalogue, oriented final columns, and validated invariant
screens. It performs no equivalence search or solver run.
"""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path

W = Path(__file__).resolve().parents[2]
A = W / 'symmetry_recomputation_20261201'
OUT = Path(__file__).resolve().parent
CATALOGUES = {
    'planar': Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json'),
    'spherical': Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json'),
}
ORIENTED = A / 'remaining_analysis/columns/oriented_symmetry_columns.json'
SCREEN_FILES = {
    'planar_validated': A / 'invariants/results/planar_validated_per_diagram.jsonl',
    'spherical_validated': A / 'invariants/results/spherical_validated_per_diagram.jsonl',
    'planar_affine': A / 'invariants/results/planar_per_diagram.jsonl',
    'spherical_affine': A / 'invariants/results/spherical_per_diagram.jsonl',
    'planar_arrow': A / 'invariants/results/planar_arrow_per_diagram.jsonl',
    'spherical_arrow': A / 'invariants/results/spherical_arrow_per_diagram.jsonl',
}
SEARCH_POSITIVES = Path(__file__).resolve().parent / 'search/verified_search_positive_evidence.jsonl'
REVIEWED_CLOSURE_NEGATIVES = Path(__file__).resolve().parent / 'closure_checks/reviewed_negatives.jsonl'
REVIEWED_LINEAR_NEGATIVES = Path(__file__).resolve().parent / 'linear_screen/reviewed_negatives.jsonl'
BITS = {'mirror': 1, 'rotation': 3, 'reversal_mirror': 5, 'reversal_rotation': 7}

def sha(p: Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def read_jsonl(p):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]

def transform(word, signs, exterior, bit):
    w=list(word); e=list(exterior); s=signs; n=len(s)
    if bit & 4:
        w.reverse(); e=[2*n-x for x in e]
    if bit & 1: w=[-x for x in w]
    if bool(bit & 1) ^ bool(bit & 2): s=''.join('+' if c=='-' else '-' for c in s)
    labels={}; remapped=[]; new_signs=['']*n
    for x in w:
        old=abs(x)
        if old not in labels:
            labels[old]=len(labels)+1
            new_signs[labels[old]-1]=s[old-1]
        remapped.append((1 if x>0 else -1)*labels[old])
    if len(labels)!=n: raise ValueError('crossing/sign count mismatch')
    return {'visits':remapped,'signs':''.join(new_signs),'exterior':sorted(e)}

def codes_equal(rec, bit, spherical):
    gauss=rec['gauss']
    original={'visits':list(map(int,gauss['visits'])),'signs':gauss['signs'],'exterior':sorted(map(int,gauss['exterior']))}
    canonical=transform(original['visits'],original['signs'],original['exterior'],0)
    if canonical!=original:
        raise ValueError(f"catalogue code is not first-appearance canonical: {rec['id']}")
    transformed=transform(original['visits'],original['signs'],original['exterior'],bit)
    # Spherical catalogue classifies the code modulo choice of exterior face.
    if spherical:
        return transformed['visits']==original['visits'] and transformed['signs']==original['signs']
    return transformed==original

def format_catalogue_code(rec):
    g=rec['gauss']
    return f"{' '.join(map(str,map(int,g['visits'])))}|{g['signs']}|{' '.join(map(str,sorted(map(int,g['exterior']))))}"

def catalogue_code_object(rec):
    g=rec['gauss']
    return {'visits':list(map(int,g['visits'])),'signs':g['signs'],'exterior':sorted(map(int,g['exterior']))}

def canonical_object_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def parse_search_code(value):
    if isinstance(value,dict):
        return {'visits':list(map(int,value['visits'])),'signs':value['signs'],'exterior':sorted(map(int,value['exterior']))}
    visits,signs,exterior=value.split('|')
    return {'visits':[int(x) for x in visits.split()],'signs':signs,'exterior':sorted(int(x) for x in exterior.split())}

def status_for_pair(a,b):
    if 'yes' in (a,b): return 'yes'
    if a=='no' and b=='no': return 'no'
    return 'unknown'

def main():
    oriented=json.loads(ORIENTED.read_text())['rows']
    oriented_by={(r['space'],r['id']):r for r in oriented}
    screen={}
    source_files=[ORIENTED,*SCREEN_FILES.values(),*CATALOGUES.values()]
    for label,p in SCREEN_FILES.items():
        for r in read_jsonl(p): screen[(label.split('_')[0],r['id'],label.split('_')[1])]=r
    positive_evidence=read_jsonl(SEARCH_POSITIVES) if SEARCH_POSITIVES.exists() else []
    positive_by_key={(r['space'],r['id'],int(r['bit'])):r for r in positive_evidence}
    closure_evidence=read_jsonl(REVIEWED_CLOSURE_NEGATIVES) if REVIEWED_CLOSURE_NEGATIVES.exists() else []
    closure_by_key={(r['space'],r['id'],int(r['bit'])):r for r in closure_evidence}
    linear_evidence=read_jsonl(REVIEWED_LINEAR_NEGATIVES) if REVIEWED_LINEAR_NEGATIVES.exists() else []
    linear_by_key={(r['space'],r['id'],int(r['bit'])):r for r in linear_evidence}
    rows=[]
    for space,path in CATALOGUES.items():
        catalogue=json.loads(path.read_text())['records']
        if space=='spherical': catalogue=[r for r in catalogue if r.get('status')=='prime']
        for rec in catalogue:
            key=(space,rec['id'])
            base=oriented_by.get(key)
            if base is None: raise ValueError(f'missing oriented row: {key}')
            pair_status={}; evidence={}; exact={}
            for prop,bits in [('mirror_up_to_reversal',(1,5)),('rotation_up_to_reversal',(3,7))]:
                entries=[]
                for bit in bits:
                    label='mirror' if bit in (1,5) else 'rotation'
                    if bit in (1,3):
                        st=base[label]
                        ev=base[f'{label}_evidence']
                    else:
                        ev=[]; st='unknown'
                        for source_name in (f'{space}_affine',f'{space}_arrow'):
                            sr=screen[(space,rec['id'],source_name.split('_')[1])]
                            op=sr.get('operations',{}).get(str(bit),{})
                            if op.get('status')=='obstructed':
                                st='no'
                                ev.append({'source':source_name,'status':'obstructed','witness':op.get('witness'),'component_checks':op.get('component_checks')})
                        if codes_equal(rec,bit,space=='spherical'):
                            if st=='no':
                                raise ValueError(f'conflicting exact positive and obstruction: {space} {rec["id"]} bit {bit}')
                            st='yes'; ev=[{'source':'exact_transformed_catalogue_code','result':'equal_after_first_appearance_relabeling'}]
                        search=positive_by_key.get((space,rec['id'],bit))
                        if search:
                            if search['status']!='yes' or search['operation']!=prop:
                                raise ValueError(f'invalid search positive binding: {space} {rec["id"]} bit {bit}')
                            if search['source_code']!=format_catalogue_code(rec):
                                raise ValueError(f'search source code mismatch: {space} {rec["id"]} bit {bit}')
                            if parse_search_code(search['target_code'])!=transform(list(map(int,rec['gauss']['visits'])),rec['gauss']['signs'],list(map(int,rec['gauss']['exterior'])),bit):
                                raise ValueError(f'search target code mismatch: {space} {rec["id"]} bit {bit}')
                            if st=='no':
                                raise ValueError(f'conflicting search positive and obstruction: {space} {rec["id"]} bit {bit}')
                            st='yes'; ev.append({'source':'verified_oriented_identity_search','evidence':search['evidence']})
                        closure=closure_by_key.get((space,rec['id'],bit))
                        if closure:
                            if closure['status']!='obstructed' or closure['operation']!=prop:
                                raise ValueError(f'invalid closure negative binding: {space} {rec["id"]} bit {bit}')
                            if closure['source_code']!=catalogue_code_object(rec):
                                raise ValueError(f'closure source code mismatch: {space} {rec["id"]} bit {bit}')
                            if closure.get('source_code_sha256')!=canonical_object_sha(closure['source_code']):
                                raise ValueError(f'closure source code hash mismatch: {space} {rec["id"]} bit {bit}')
                            if closure['evidence'].get('source_catalogue',{}).get('sha256')!=sha(path):
                                raise ValueError(f'closure catalogue pin mismatch: {space} {rec["id"]} bit {bit}')
                            if closure.get('evidence_sha256')!=canonical_object_sha(closure['evidence']):
                                raise ValueError(f'closure evidence hash mismatch: {space} {rec["id"]} bit {bit}')
                            if closure['evidence'].get('proof_note',{}).get('sha256'):
                                proof_path=REVIEWED_CLOSURE_NEGATIVES.parent/closure['evidence']['proof_note']['path']
                                if sha(proof_path)!=closure['evidence']['proof_note']['sha256']:
                                    raise ValueError(f'closure proof note hash mismatch: {space} {rec["id"]}')
                            if not closure['evidence'].get('independent_recomputation',{}).get('helper_A_exponent_inversion_matches_native_for_both_closures'):
                                raise ValueError(f'closure normalization audit missing: {space} {rec["id"]}')
                            expected=transform(list(map(int,rec['gauss']['visits'])),rec['gauss']['signs'],list(map(int,rec['gauss']['exterior'])),bit)
                            if parse_search_code(closure['target_code'])!=expected:
                                raise ValueError(f'closure target code mismatch: {space} {rec["id"]} bit {bit}')
                            if st=='yes':
                                raise ValueError(f'conflicting closure negative and positive: {space} {rec["id"]} bit {bit}')
                            st='no'; ev.append({'source':'reviewed_closure_obstruction','evidence':closure['evidence']})
                        linear=linear_by_key.get((space,rec['id'],bit))
                        if linear:
                            if linear['status']!='obstructed' or linear['operation']!=prop:
                                raise ValueError(f'invalid linear-screen negative binding: {space} {rec["id"]} bit {bit}')
                            if linear['source_code']!=format_catalogue_code(rec) or linear.get('source_code_sha256')!=hashlib.sha256(linear['source_code'].encode()).hexdigest():
                                raise ValueError(f'linear-screen source code binding/hash mismatch: {space} {rec["id"]} bit {bit}')
                            expected=transform(list(map(int,rec['gauss']['visits'])),rec['gauss']['signs'],list(map(int,rec['gauss']['exterior'])),bit)
                            if parse_search_code(linear['target_code'])!=expected:
                                raise ValueError(f'linear-screen target code mismatch: {space} {rec["id"]} bit {bit}')
                            if linear.get('evidence_sha256')!=canonical_object_sha(linear['evidence']):
                                raise ValueError(f'linear-screen evidence hash mismatch: {space} {rec["id"]} bit {bit}')
                            review=linear['evidence'].get('independent_review',{})
                            if review.get('approval')!='approved for import' or sha(Path(review['check_path']))!=review['check_sha256']:
                                raise ValueError(f'linear-screen independent review pin failed: {space} {rec["id"]}')
                            source_pins=linear['evidence'].get('sources',{})
                            for source_key,source_path in source_pins.items():
                                if not source_key.endswith('_path'): continue
                                hash_key=source_key[:-5]+'_sha256'
                                if hash_key not in source_pins or sha(Path(source_path))!=source_pins[hash_key]:
                                    raise ValueError(f'linear-screen source hash mismatch: {space} {rec["id"]} bit {bit}')
                            if st=='yes':
                                raise ValueError(f'conflicting linear-screen negative and positive: {space} {rec["id"]} bit {bit}')
                            st='no'; ev.append({'source':'reviewed_full_boundary_Alexander_shadow_obstruction','evidence':linear['evidence']})
                    gauss=rec['gauss']
                    original={'visits':list(map(int,gauss['visits'])),'signs':gauss['signs'],'exterior':sorted(map(int,gauss['exterior']))}
                    target=transform(original['visits'],original['signs'],original['exterior'],bit)
                    entries.append({'bit':bit,'status':st,'evidence':ev,'target_code':target})
                    exact[str(bit)]=codes_equal(rec,bit,space=='spherical')
                # Normalize oriented result vocabulary: oriented columns use no/yes/unknown.
                pair_status[prop]=status_for_pair(entries[0]['status'],entries[1]['status'])
                evidence[prop]=entries
            rows.append({'space':space,'id':rec['id'],'crossings':int(rec['crossings']),
                         'mirror_up_to_reversal':pair_status['mirror_up_to_reversal'],
                         'rotation_up_to_reversal':pair_status['rotation_up_to_reversal'],
                         'operations':evidence,'literal_code_equal_by_bit':exact})
    rows.sort(key=lambda r:(r['space'],r['crossings'],int(r['id'].split('_')[-1])))
    summary={}; unresolved=[]
    for space in ('planar','spherical'):
        for n in sorted({r['crossings'] for r in rows if r['space']==space}):
            group=[r for r in rows if r['space']==space and r['crossings']==n]
            statuses={k:{s:sum(r[k]==s for r in group) for s in ('yes','no','unknown')} for k in ('mirror_up_to_reversal','rotation_up_to_reversal')}
            both={
              'yes':sum(r['mirror_up_to_reversal']=='yes' and r['rotation_up_to_reversal']=='yes' for r in group),
              'no':sum('no' in (r['mirror_up_to_reversal'],r['rotation_up_to_reversal']) for r in group),
              'unknown':sum('no' not in (r['mirror_up_to_reversal'],r['rotation_up_to_reversal']) and 'unknown' in (r['mirror_up_to_reversal'],r['rotation_up_to_reversal']) for r in group)}
            pair_grid={f'mirror_{m}_rotation_{r}':sum(x['mirror_up_to_reversal']==m and x['rotation_up_to_reversal']==r for x in group) for m in ('yes','no','unknown') for r in ('yes','no','unknown')}
            exclusive={
              'mirror_yes_rotation_no':sum(r['mirror_up_to_reversal']=='yes' and r['rotation_up_to_reversal']=='no' for r in group),
              'rotation_yes_mirror_no':sum(r['rotation_up_to_reversal']=='yes' and r['mirror_up_to_reversal']=='no' for r in group),
              'both_yes':both['yes'], 'at_least_one_no':both['no'],
              'neither_no_but_unknown':both['unknown'],
              'mirror_yes_rotation_unknown':sum(r['mirror_up_to_reversal']=='yes' and r['rotation_up_to_reversal']=='unknown' for r in group),
              'rotation_yes_mirror_unknown':sum(r['rotation_up_to_reversal']=='yes' and r['mirror_up_to_reversal']=='unknown' for r in group),
              'both_unknown':both['unknown']}
            summary[f'{space}_{n}']={'record_count':len(group),'statuses':statuses,'both_property_status_counts':both,'pair_grid':pair_grid,'exclusive_and_mixed_counts':exclusive}
            for r in group:
                if 'unknown' in (r['mirror_up_to_reversal'],r['rotation_up_to_reversal']):
                    pending={prop:[{'bit':x['bit'],'status':x['status'],'target_code':x['target_code']} for x in r['operations'][prop] if x['status']=='unknown'] for prop in ('mirror_up_to_reversal','rotation_up_to_reversal') if r[prop]=='unknown'}
                    unresolved.append({'space':space,'id':r['id'],'crossings':n,'unresolved_operations':pending,'catalogue_id':r['id']})
    for optional in (SEARCH_POSITIVES,REVIEWED_CLOSURE_NEGATIVES,REVIEWED_LINEAR_NEGATIVES):
        if optional.exists(): source_files.append(optional)
    input_hashes={str(p):sha(p) for p in source_files}
    manifest={'schema':'up-to-reversal-symmetry-aggregation-v1','interpretation':{'yes':'either member of the reversal pair is positively established (or exact transformed signed Gauss code equality proves the catalogue representative equal)','no':'both members are separately obstructed','unknown':'neither positive nor both negatives are established; unknown is not treated as no'},'combination_rules':{'rotation':'bit 3 YES or bit 7 YES => YES; bit 3 NO and bit 7 NO => NO; otherwise UNKNOWN','mirror':'bit 1 YES or bit 5 YES => YES; bit 1 NO and bit 5 NO => NO; otherwise UNKNOWN'},'inputs':input_hashes,'implementation_sha256':sha(Path(__file__).resolve()),'record_count':len(rows),'summary_by_space_crossings':summary,'unresolved_count':len(unresolved),'outputs':{'per_diagram_jsonl':'up_to_reversal_per_diagram.jsonl','unresolved_jobs_jsonl':'unresolved_jobs.jsonl','summary_csv':'up_to_reversal_counts.csv'}}
    (OUT/'up_to_reversal_per_diagram.jsonl').write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
    (OUT/'unresolved_jobs.jsonl').write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in unresolved))
    (OUT/'summary.json').write_text(json.dumps(manifest,indent=2)+'\n')
    with (OUT/'up_to_reversal_counts.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['space_crossings','count','mirror_yes','mirror_no','mirror_unknown','rotation_yes','rotation_no','rotation_unknown','both_yes','both_property_no','both_property_unknown','mirror_yes_rotation_no','rotation_yes_mirror_no','mirror_yes_rotation_unknown','rotation_yes_mirror_unknown'])
        for key,s in summary.items():
            st=s['statuses']; ex=s['exclusive_and_mixed_counts']; both=s['both_property_status_counts']
            w.writerow([key,s['record_count'],st['mirror_up_to_reversal']['yes'],st['mirror_up_to_reversal']['no'],st['mirror_up_to_reversal']['unknown'],st['rotation_up_to_reversal']['yes'],st['rotation_up_to_reversal']['no'],st['rotation_up_to_reversal']['unknown'],both['yes'],both['no'],both['unknown'],ex['mirror_yes_rotation_no'],ex['rotation_yes_mirror_no'],ex['mirror_yes_rotation_unknown'],ex['rotation_yes_mirror_unknown']])
    manifest['output_hashes']={name:sha(OUT/name) for name in ('up_to_reversal_per_diagram.jsonl','unresolved_jobs.jsonl','up_to_reversal_counts.csv')}
    (OUT/'summary.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'output':str(OUT),'records':len(rows),'unresolved':len(unresolved),'counts':summary},indent=2))
if __name__=='__main__': main()
