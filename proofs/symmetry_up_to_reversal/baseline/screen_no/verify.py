#!/usr/bin/env python3
"""Replay saved decisive witnesses for all baseline invariant-screen NO claims."""
from __future__ import annotations
import collections, hashlib, importlib.util, json, os, re, subprocess, tempfile, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
SNAP=BASE/'inputs'/'source_snapshot'
INV=SNAP/'invariants'
RESULT=INV/'results'
PIN=INV/'pinned_solver'
sys.path[:0]=[str(PIN),str(INV)]
import affine_orbit_audit as affine
import arrow_polynomial as arrow
import recompute_symmetry_screen as sym
import recompute_alexander_family as alex
import recompute_w1_family as w1
import recompute_alexander_two_parameter as two
import screen_constant_biquandles as cb

PLAN=BASE/'inputs'/'planar-through-5.json'
SPHERE=BASE/'inputs'/'spherical-through-6.json'
BITS=(1,3,5,7)

def rows(path): return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
def byid(path): return {r['id']:r for r in rows(path)}
def catalog(path): return {r['id']:r for r in json.loads(path.read_text())['records']}
def mismatch(a,b):
    freeze=lambda x: tuple(freeze(y) for y in x) if isinstance(x,(list,tuple)) else x
    if freeze(a) != freeze(b): raise AssertionError(f"saved witness mismatch: {a!r} != {b!r}")
def witness_payload(w):return {k:v for k,v in w.items() if k not in ('g','g_xor_shift')}
def code_from(rec,bit):
    g=rec['gauss'];return sym.transform(g['visits'],g['signs'],g['exterior'],int(rec['crossings']),int(bit))
def check_profile_pair(witness,transform,profile):
    g=int(witness['g']); h=int(witness['g_xor_shift'])
    assert h == (g ^ int(transform)), (witness,g,transform)
    return g,h

def q3_q5_checks(dataset, is_sphere, cat):
    out=collections.Counter(); checked=set()
    for r in rows(RESULT/f'{dataset}_per_diagram.jsonl'):
        rec=cat[r['id']]
        assert int(r['crossings'])==int(rec['crossings'])
        for bit in BITS:
            op=r['operations'].get(str(bit))
            if not op or op['status']!='obstructed': continue
            q=next((q for q in ('3','5') if op['per_q'][q]['status']=='obstructed'),None)
            assert q is not None, (dataset,r['id'],bit,'obstructed without q witness')
            wit=op['per_q'][q]['witness']; g,h=check_profile_pair(wit,bit,None)
            a=code_from(rec,g);b=code_from(rec,h)
            got_a=sym.profile(*a,int(q),is_sphere);got_b=sym.profile(*b,int(q),is_sphere)
            mismatch(got_a,wit['profile_g']);mismatch(got_b,wit['profile_g_xor_shift'])
            if got_a==got_b: raise AssertionError(f'affine obstruction vanished: {r["id"]} bit {bit} q{q}')
            out[(dataset,str(bit))]+=1;checked.add((r['id'],str(bit)))
    return out,checked

def parse_saved_poly_key(text):
    return arrow.polynomial_key_text(arrow.parse_polynomial(text))
def arrow_fallback_cases(dataset,is_sphere,cat,affmap):
    selected=[]
    for r in rows(RESULT/f'{dataset}_arrow_per_diagram.jsonl'):
        rec=cat[r['id']]
        for bit in BITS:
            op=r['operations'].get(str(bit))
            if not op or op['status']!='obstructed':continue
            ao=affmap[r['id']]['operations'][str(bit)]
            if ao['status']=='obstructed':continue
            w=op['witness'];g=int(w['g']);h=int(w['g_xor_shift']);assert h==(g^bit)
            for b,which in ((g,'polynomial_g'),(h,'polynomial_g_xor_shift')):
                code=code_from(rec,b)
                key=(dataset,tuple(code[0]),code[1],tuple(code[2]),which)
                selected.append((key,r['id'],str(bit),w[which]))
    return selected

def fresh_arrow(selected,binary):
    if not selected:return collections.Counter(),set()
    ver=subprocess.run([binary,'--version'],text=True,capture_output=True,check=True,timeout=30)
    version_text=ver.stdout+ver.stderr
    if 'Knoto-ID version: 1.4.0' not in version_text:
        raise RuntimeError('KNOTOID_POLYNOMIAL_INVARIANT must be Knoto-ID 1.4.0')
    engine_meta={'executable':'polynomial_invariant','version':'1.4.0','sha256':hashlib.sha256(Path(binary).read_bytes()).hexdigest()}
    unique={x[0][:4] for x in selected}
    # The engine accepts a batch of extended Gauss rows; pin deterministic flags and use no type recognition.
    polys={}; run_counts=collections.Counter()
    for is_sphere in (False,True):
        codes=sorted((k for k in unique if ((k[0]=='spherical')==is_sphere)),key=repr)
        for start in range(0,len(codes),250):
            chunk=codes[start:start+250]
            lines=[' '.join(map(str,w))+' '+s+(' '+' '.join(map(str,e)) if e else '') for _ds,w,s,e in chunk]
            with tempfile.NamedTemporaryFile('w',encoding='utf-8',suffix='.gauss',delete=False) as tf:
                tf.write('\n'.join(lines)+'\n');name=tf.name
            cmd=[binary,'--input-format=gauss','--closure-method=open','--arrow-polynomial',
                 '--nb-moves-III=0','--nb-unsuccessfull-moves-III=0','--seed=1']
            if not is_sphere:cmd.append('--planar')
            cmd.append(name)
            try:p=subprocess.run(cmd,text=True,capture_output=True,check=True,timeout=900)
            finally:Path(name).unlink(missing_ok=True)
            vals=re.findall(r'^Polynomial:\s*(.*?)\s*$',p.stdout,re.M)
            if len(vals)!=len(chunk) or any(x=='TIMEOUT' for x in vals):
                raise RuntimeError(f'Arrow engine returned {len(vals)} rows for {len(chunk)} codes')
            for k,v in zip(chunk,vals):polys[k]=parse_saved_poly_key(v)
            run_counts['spherical' if is_sphere else 'planar']+=len(chunk)
    counts=collections.Counter();checked=set()
    pairs=collections.defaultdict(dict)
    for key,ident,bit,expected in selected:
        pkey=key[:4];pairs[(key[0],ident,bit)][key[4]]= (polys[pkey],expected)
    for (space,ident,bit),two_values in pairs.items():
        for got,expected in two_values.values(): mismatch(got,expected)
        if two_values['polynomial_g'][0] == two_values['polynomial_g_xor_shift'][0]: raise AssertionError(f'Arrow obstruction vanished: {ident} bit {bit}')
        counts[(space,bit)]+=1;checked.add((space,ident,bit))
    return counts,checked,run_counts,engine_meta

def affine_family_checks(path,cat,is_sphere,method):
    out=collections.Counter();checked=set()
    for r in rows(path):
        rec=cat[r['id']]
        for bit in ('1','3'):
            chosen=None
            for param,ops in sorted(r.get('parameters',{}).items()):
                v=ops.get(bit)
                if v and v['status']=='obstructed': chosen=(param,v);break
            if not chosen:continue
            param,v=chosen;wit=v['witness'];g=int(wit['g']);h=int(wit['g_xor_shift']);assert h==(g^int(bit))
            a=code_from(rec,g);b=code_from(rec,h)
            if method=='alexander':
                m=re.fullmatch(r'F(\d+)_s(\d+)',param);assert m,param
                p,s=map(int,m.groups());pa=alex.canonical_profile(*a,p,s,is_sphere);pb=alex.canonical_profile(*b,p,s,is_sphere)
                got=alex.mismatch_witness(pa,pb,p)
            elif method=='w1':
                p=int(re.fullmatch(r'F(\d+)_W1',param).group(1))
                pa=w1.profile(*a,p,is_sphere);pb=w1.profile(*b,p,is_sphere)
                got=alex.mismatch_witness(pa,pb,p)
            elif method=='two_parameter':
                m=re.fullmatch(r'F(\d+)_s(\d+)_t(\d+)',param);assert m,param
                p,s,t=map(int,m.groups());pa=two.profile(*a,p,s,t,is_sphere);pb=two.profile(*b,p,s,t,is_sphere)
                got=alex.mismatch_witness(pa,pb,p)
            else:raise AssertionError(method)
            if got is None: raise AssertionError(f'{method} witness vanished: {r["id"]} bit {bit}')
            mismatch({'g':g,'g_xor_shift':h,**got},wit);out[(('spherical' if is_sphere else 'planar'),bit)]+=1;checked.add((r['id'],bit))
    return out,checked

def extended_prime_checks(path,cat_by_space):
    out=collections.Counter();checked=set()
    for r in rows(path):
        space=r['space'];is_sphere=space=='spherical';rec=cat_by_space[space][r['id']]
        assert r['source_code']==code_text(rec['gauss'])
        for bit in ('1','3'):
            chosen=None
            for param,ops in sorted(r['parameters'].items()):
                v=ops.get(bit)
                if v and v['status']=='obstructed':chosen=(param,v);break
            if not chosen:continue
            param,v=chosen;wit=v['witness'];g=int(wit['g']);h=int(wit['g_xor_shift']);assert h==(g^int(bit))
            m=re.fullmatch(r'F(\d+)_s(\d+)_t(\d+)',param);p,s,t=map(int,m.groups())
            a=code_from(rec,g);b=code_from(rec,h)
            got=alex.mismatch_witness(two.profile(*a,p,s,t,is_sphere),two.profile(*b,p,s,t,is_sphere),p)
            if got is None: raise AssertionError(f'extended-prime witness vanished: {r["id"]} bit {bit}')
            mismatch({'g':g,'g_xor_shift':h,**got},wit);out[(space,bit)]+=1;checked.add((space,r['id'],bit))
    return out,checked

def constant_checks(path,cat_by_space):
    out=collections.Counter();checked=set()
    system_map={(q['name']+':'+label):(q,f) for q,label,f in cb.systems()}
    for r in rows(path):
        space='spherical' if path.name.startswith('spherical') else 'planar';is_sphere=space=='spherical';rec=cat_by_space[space][r['id']]
        for bit,systems in r['operations'].items():
            if int(bit) not in BITS:continue
            chosen=next(((name,v) for name,v in sorted(systems.items()) if v['status']=='obstructed'),None)
            if not chosen:continue
            name,v=chosen;wit=v['witness'];g=int(wit['g']);h=int(wit['g_xor_shift']);assert h==(g^int(bit))
            q,f=system_map[name]
            ka=code_from(rec,g);kb=code_from(rec,h)
            ca=[1 if c=='+' else -1 for c in ka[1]];cbsg=[1 if c=='+' else -1 for c in kb[1]]
            va,_=cb.invariant(ka[0],ca,ka[2],q,f,is_sphere);vb,_=cb.invariant(kb[0],cbsg,kb[2],q,f,is_sphere)
            key=tuple(wit['color_tuple']);mismatch(va.get(key,0),wit['count_g']);mismatch(vb.get(key,0),wit['count_g_xor_shift'])
            if va.get(key,0)==vb.get(key,0): raise AssertionError(f'constant-biquandle obstruction vanished: {r["id"]} bit {bit}')
            out[(space,str(bit))]+=1;checked.add((r['id'],str(bit)))
    return out,checked

def code_text(gc):return ' '.join(map(str,gc['visits']))+'|'+str(gc['signs'])+'|'+' '.join(map(str,gc.get('exterior',())))

def source_pins():
    manifest_path=SNAP/'SHA256SUMS.json'
    manifest=json.loads(manifest_path.read_text())
    pinned={x['path']:x['sha256'] for x in manifest['entries']}
    needed=[
      'invariants/recompute_symmetry_screen.py','invariants/recompute_arrow_screen.py',
      'invariants/recompute_alexander_family.py','invariants/recompute_w1_family.py',
      'invariants/recompute_alexander_two_parameter.py','invariants/screen_constant_biquandles.py',
      'invariants/pinned_solver/affine_orbit_audit.py','invariants/pinned_solver/conversion_audit.py',
      'invariants/pinned_solver/arrow_polynomial.py',
      'invariants/results/planar_per_diagram.jsonl','invariants/results/spherical_per_diagram.jsonl',
      'invariants/results/planar_arrow_per_diagram.jsonl','invariants/results/spherical_arrow_per_diagram.jsonl',
      'invariants/results/planar_validated_per_diagram.jsonl','invariants/results/spherical_validated_per_diagram.jsonl',
      'invariants/results/alexander_family/planar_per_diagram.jsonl','invariants/results/alexander_family/spherical_per_diagram.jsonl',
      'invariants/results/w1_family/planar_per_diagram.jsonl','invariants/results/w1_family/spherical_per_diagram.jsonl',
      'invariants/results/alexander_two_parameter/planar_per_diagram.jsonl','invariants/results/alexander_two_parameter/spherical_per_diagram.jsonl',
      'invariants/results/constant_biquandles/planar_per_diagram.jsonl','invariants/results/constant_biquandles/spherical_per_diagram.jsonl',
      'theory/alexander_extended_primes/recompute_extended_prime_screen.py',
      'theory/alexander_extended_primes/results/per_property.jsonl']
    sources={}
    for rel in needed:
        path=SNAP/rel
        if rel not in pinned or not path.is_file(): raise AssertionError(f'source snapshot manifest missing {rel}')
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        if actual!=pinned[rel]: raise AssertionError(f'source snapshot hash mismatch: {rel}')
        sources[rel]=actual
    external={
      'package/inputs/planar-through-5.json':PLAN,
      'package/inputs/spherical-through-6.json':SPHERE,
      'package/inputs/up_to_reversal_per_diagram.jsonl':BASE.parent/'inputs'/'up_to_reversal_per_diagram.jsonl',
      'package/baseline/screen_no/verify.py':Path(__file__),
    }
    for name,path in external.items(): sources[name]=hashlib.sha256(path.read_bytes()).hexdigest()
    return {'source_snapshot_manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),'sha256':sources}

def fmt_counts(c):
    d=collections.defaultdict(dict)
    for (space,bit),n in sorted(c.items()):d[space][bit]=n
    # Data names are in record families and use exact operation-mask keys.
    return {s:dict(sorted(v.items(),key=lambda x:int(x[0]))) for s,v in sorted(d.items())}

def main():
    binary=os.environ.get('KNOTOID_POLYNOMIAL_INVARIANT')
    if not binary:raise SystemExit('set KNOTOID_POLYNOMIAL_INVARIANT to the Knoto-ID 1.4.0 polynomial_invariant executable')
    plan=sym.json.loads(PLAN.read_text())['records'];sph=sym.json.loads(SPHERE.read_text())['records']
    cat={'planar':{r['id']:r for r in plan},'spherical':{r['id']:r for r in sph}}
    fam=collections.defaultdict(collections.Counter); verified=collections.defaultdict(set)
    for dataset,iscat in (('planar',False),('spherical',True)):
        counts,ids=q3_q5_checks(dataset,iscat,cat[dataset]);fam['affine_q3_q5'].update(counts);verified['affine'].update((dataset,*x) for x in ids)
    # Only freshly replay Arrow witnesses where affine q=3 and q=5 supplied no witness for that same operation.
    arrow_selected=[]
    for dataset,iscat in (('planar',False),('spherical',True)):
        aa=byid(RESULT/f'{dataset}_per_diagram.jsonl')
        selected=arrow_fallback_cases(dataset,iscat,cat[dataset],aa);arrow_selected.extend(selected)
    ac,arrow_ids,engine_counts,engine_meta=fresh_arrow(arrow_selected,binary);fam['arrow_fallback'].update(ac)
    for ds,ident,bit in arrow_ids:verified['arrow'].add((ds,ident,bit))
    for ds,iscat in (('planar',False),('spherical',True)):
        for key,method in [('alexander_affine','alexander'),('w1','w1'),('two_parameter','two_parameter')]:
            family_dir={'alexander':'alexander_family','w1':'w1_family','two_parameter':'alexander_two_parameter'}[method]
            path=RESULT/family_dir/('planar_per_diagram.jsonl' if ds=='planar' else 'spherical_per_diagram.jsonl')
            if path.exists():
                c,ids=affine_family_checks(path,cat[ds],iscat,method);fam[key].update(c)
                verified[key].update((ds,*x) for x in ids)
    extpath=SNAP/'theory'/'alexander_extended_primes'/'results'/'per_property.jsonl'
    ec,eids=extended_prime_checks(extpath,cat);fam['extended_prime'].update(ec)
    verified['extended_prime'].update(eids)
    for ds in ('planar','spherical'):
        p=RESULT/'constant_biquandles'/f'{ds}_per_diagram.jsonl'
        if p.exists():
            c,ids=constant_checks(p,cat);fam['constant_biquandle'].update(c)
            verified['constant_biquandle'].update((ds,*x) for x in ids)
    # Reconcile fresh witnesses against the final pre-overlay primitive NO ledger.
    aggregate=BASE.parent/'inputs'/'up_to_reversal_per_diagram.jsonl'
    vtables={ds:byid(RESULT/f'{ds}_validated_per_diagram.jsonl') for ds in ('planar','spherical')}
    final_rows=rows(aggregate);expected={};extra_or_special=[]
    for rec in final_rows:
        ds=rec['space'];ident=rec['id']
        for group,ops in rec['operations'].items():
            for op in ops:
                if op['status']!='no':continue
                bit=str(op['bit']); key=(ds,ident,bit)
                evidence=op['evidence']
                srcs=[x if isinstance(x,str) else str(x.get('source','')) for x in evidence]
                if any(x.startswith('extra-negative:') for x in srcs):
                    extra_or_special.append((key,'extra-negative'));continue
                if any(x.startswith('reviewed_closure_obstruction') or x.startswith('reviewed_full_boundary_Alexander_shadow_obstruction') for x in srcs):
                    extra_or_special.append((key,'special-no'));continue
                if bit=='3' and any(x.startswith('invariant:invariants/results/constant_biquandles/') for x in srcs):
                    method='constant_biquandle' if (ds,ident,bit) in verified['constant_biquandle'] else None
                elif bit in ('1','3') and any(x.startswith('invariant:') for x in srcs):
                    comps=vtables[ds][ident]['operations'][bit]['component_checks']
                    candidates=[('affine','affine_q3_q5'),('arrow','arrow_fallback'),('w1','w1'),('two_parameter','two_parameter')]
                    compname={'affine':'affine','arrow':'direct_arrow','w1':'W1','two_parameter':'two_parameter'}
                    method=next((famname for famname,alias in candidates
                                 if comps.get(compname[famname])=='obstructed' and
                                 ((ds,ident,bit) in verified.get(famname,set()))),None)
                    if method in ('affine','arrow'):
                        method={'affine':'affine_q3_q5','arrow':'arrow_fallback'}[method]
                elif bit=='1' and any(x.startswith('extended-prime:') for x in srcs):
                    method='extended_prime' if (ds,ident,bit) in verified['extended_prime'] else None
                elif bit in ('5','7'):
                    method=next((m for m in ('affine_q3_q5','arrow_fallback') if (ds,ident,bit) in verified.get('affine' if m=='affine_q3_q5' else 'arrow',set())),None)
                else:
                    method=None
                if method is None:
                    raise AssertionError(f'no fresh decisive screen witness for final baseline NO {key}; sources={srcs}')
                expected[key]={'space':ds,'id':ident,'bit':int(bit),'status':'no','method':method}
    if len(final_rows)!=1293 or len(expected)!=4811:
        raise AssertionError(f'expected 1,293 baseline rows and 4,811 screen NO bindings; got {len(final_rows)} and {len(expected)}')
    if len(extra_or_special)!=64: raise AssertionError(f'expected 60 extra + 4 special excluded NOs, got {len(extra_or_special)}')
    bindings=[expected[k] for k in sorted(expected)]
    by_method_operation=collections.Counter((x['method'],x['bit']) for x in bindings)
    report={"status":"verified","rows":len(bindings),"bindings":bindings,
            "method_operation_counts":{f'{method}:bit{bit}':n for (method,bit),n in sorted(by_method_operation.items())},
            "screen_families":{k:fmt_counts(v) for k,v in sorted(fam.items())},
            "arrow_engine_inputs":dict(engine_counts),"arrow_engine":engine_meta,"source_pins":source_pins(),
            "excluded_from_screen_binding":{"extra_rotation_no":sum(t=='extra-negative' for _,t in extra_or_special),
                                            "special_no":sum(t=='special-no' for _,t in extra_or_special)},
            "baseline_rows":len(final_rows)}
    out=HERE/'verification.json';out.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps(report,sort_keys=True))

if __name__=='__main__':main()
