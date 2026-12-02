#!/usr/bin/env python3
"""Independently replay the 56 saved up-to-reversal positive move certificates."""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
PACKAGE=HERE.parent
MANIFEST=HERE/'certificates/search_positive_evidence.jsonl'
TRACE=HERE/'certificates/search_traces.jsonl'
VENDOR=PACKAGE/'proofs/5_99/localvendor'
os.environ['PYTHONPATH']=str(VENDOR)+os.pathsep+os.environ.get('PYTHONPATH','')
sys.path.insert(0,str(VENDOR))
from tools.gauss_rules.verify import verify_trace, VerificationError, _all_reductions
from tools.knotoid_plot.model import Diagram

def parse_code(text):
    w,s,e=text.split('|')
    def ints(x): return [int(i) for i in re.findall(r'-?\d+',x)]
    return [ints(w),[1 if c=='+' else -1 for c in s],ints(e)]

def code_text(state):
    w,s,e=state
    return f"{' '.join(map(str,w))}|{''.join('+' if x==1 else '-' for x in s)}|{' '.join(map(str,e))}"

def transform(code,bit):
    w,s,e=code; w=list(w); s=list(s); e=list(e); n=len(s)
    if bit&4: w.reverse(); e=[2*n-x for x in e]
    if bit&1: w=[-x for x in w]
    if bool(bit&1)^bool(bit&2): s=[-x for x in s]
    labels={}; nw=[]; ns=[0]*n
    for x in w:
        old=abs(x)
        if old not in labels: labels[old]=len(labels)+1; ns[labels[old]-1]=s[old-1]
        nw.append((1 if x>0 else -1)*labels[old])
    return [nw,ns,sorted(e)]

def parse_move(token):
    bits=token.split(':'); op=bits[0]
    names={'r1+':'add_r1','r1-':'remove_r1','r2+':'add_r2','r2-':'remove_r2','r3':'r3'}
    if op not in names: raise ValueError(f'unknown move token {token}')
    args={}
    if op=='r1-' and len(bits)>1:
        m=re.fullmatch(r'-?\d+',bits[1])
        if m: args['label']=abs(int(bits[1]))
    return names[op],args

def compare_gc(a,b):
    # Port of the independent verifier's recorded lower-reference order.
    for left,right in zip((a[0],a[1],a[2]),(b[0],b[1],b[2])):
        if len(left)!=len(right): return 1 if len(left)<len(right) else -1
        for x,y in zip(left,right):
            if abs(x)!=abs(y): return 1 if abs(x)<abs(y) else -1
            if x!=y: return 1 if x<y else -1
    return 0

def same_sphere(a,b): return a[0]==b[0] and a[1]==b[1]

def sphere_model(code,ext):
    d=Diagram(tuple(code[0]),tuple(code[1]),tuple(ext)); d.check_planar()
    if len(d.faces)!=len(code[1])+1: raise ValueError('sphere Euler/face count mismatch')
    _=d.exterior_index
    return d

def sphere_exteriors(code):
    seed=Diagram(tuple(code[0]),tuple(code[1]),(0,)); seed.check_planar()
    if len(seed.faces)!=len(code[1])+1: raise ValueError('sphere Euler/face count mismatch')
    out=[]
    for face in seed.faces:
        arcs=tuple(sorted({arc for arc,_ in face}))
        if not arcs or arcs in out: continue
        try: sphere_model(code,arcs)
        except ValueError: continue
        out.append(arcs)
    return out

def sphere_step(before,after,move):
    token=move.split(':'); op=token[0]
    reduction={'r1-':'remove_r1','r1+':'remove_r1','r2-':'remove_r2','r2+':'remove_r2','r3':'r3'}.get(op)
    if reduction is None: raise ValueError(f'unsupported sphere move {move}')
    inverse=op.endswith('+')
    pairs=[(after,before)] if inverse else [(before,after)]
    if op=='r3' and not inverse: pairs.append((after,before))
    for src,dst in pairs:
        for ext in sphere_exteriors(src):
            diagram=sphere_model(src,ext)
            for rw in _all_reductions(diagram):
                if rw.kind!=reduction or (rw.result.code,rw.result.signs)!=(tuple(dst[0]),tuple(dst[1])): continue
                if op=='r1-' and int(token[1])!=src[0][rw.internal_arcs[0]-1]: continue
                if op=='r2-':
                    sites=list(map(int,token[1].split(','))); labels=list(map(int,token[2].split(',')))
                    if [src[0][i] for i in sites]!=labels: continue
                    positions=sorted(pos for arc in rw.internal_arcs for pos in (arc-1,arc))
                    if sorted(sites)!=positions: continue
                return {'move':op,'source_exterior':list(ext),'target_exterior':list(rw.result.exterior),
                        'internal_arcs':list(rw.internal_arcs),'orientation':'inverse' if inverse else 'forward'}
    raise ValueError(f'no local planar-face witness for sphere move {move}')

def invert_steps(steps):
    inv={'add_r1':'remove_r1','remove_r1':'add_r1','add_r2':'remove_r2','remove_r2':'add_r2','r3':'r3'}
    return [{'before':x['after'],'after':x['before'],'kind':inv[x['kind']],
             'args':({'label':x['args']['label']} if inv[x['kind']]=='remove_r1' and 'label' in x['args'] else {})}
            for x in reversed(steps)]

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',type=Path,default=HERE/'search_certificate_verification.json'); args=ap.parse_args()
    records=[json.loads(x) for x in MANIFEST.read_text().splitlines() if x.strip()]
    traces=[]; bindings=[]; sphere_steps=0
    for rec in records:
        ev=rec['evidence']; cert=(PACKAGE/ev['result_path']).resolve(); raw=cert.read_bytes()
        digest=hashlib.sha256(raw).hexdigest()
        if digest!=ev['result_sha256']: raise SystemExit(f'certificate hash mismatch: {cert}')
        lines=raw.decode().splitlines(); h=lines[0].split('\t')
        wanted='connected-planar-oriented-v1' if rec['space']=='planar' else 'connected-sphere-oriented-v1'
        expected_job=f"{rec['space']}_{rec['id']}_{'rotation' if int(rec['bit'])==7 else 'mirror'}_up_to_reversal_bit{int(rec['bit'])}"
        if len(h)!=7 or h[0]!=wanted or h[1]!=ev['job_id'] or h[1]!=expected_job or h[2]!='identity': raise SystemExit(f'bad certificate header {cert}')
        if ev.get('result_header')!=h or ev.get('strict_replay_verified') is not True or rec.get('status')!='yes': raise SystemExit(f'certificate manifest binding/status mismatch {cert}')
        expected_operation='rotation_up_to_reversal' if int(rec['bit']) in (3,7) else 'mirror_up_to_reversal'
        if rec.get('operation')!=expected_operation: raise SystemExit(f'operation/bit mismatch {rec["id"]}')
        source=parse_code(rec['source_code']); target=parse_code(rec['target_code'])
        if transform(source,int(rec['bit']))!=target: raise SystemExit(f'bit transform does not bind source/target: {rec["id"]}')
        branches={}; header_center=parse_code(h[3])
        if h[3]!=h[4]: raise SystemExit(f'endpoint headers differ: {rec["id"]}')
        if h[2]!='identity' or h[6]!=('oriented-identity-v1' if rec['space']=='planar' else 'sphere-v1-oriented-identity-v1'): raise SystemExit(f'identity-transform header mismatch: {rec["id"]}')
        for line in lines[1:]:
            if line.startswith('step\t'):
                f=line.split('\t')
                if len(f)!=6: raise SystemExit(f'malformed step: {cert}')
                _,side,ix,before,move,after=f; kind,args0=parse_move(move)
                arr=branches.setdefault(side,[])
                if int(ix)!=len(arr): raise SystemExit(f'nonconsecutive branch steps: {rec["id"]}')
                arr.append({'before':parse_code(before),'after':parse_code(after),'kind':kind,'args':args0,'token':move})
            elif line.startswith('transform\t'):
                f=line.split('\t')
                if len(f)!=3 or f[1]!='identity': raise SystemExit(f'bad terminal transform line: {rec["id"]}')
                if parse_code(f[2])!=header_center: raise SystemExit(f'bad terminal header binding: {rec["id"]}')
        if not branches or set(branches)-{'L','R'}: raise SystemExit(f'bad branch inventory: {rec["id"]}')
        if sum(len(x) for x in branches.values())!=int(h[5]): raise SystemExit(f'declared step count mismatch: {rec["id"]}')
        for side,chain in branches.items():
            root_expect=source if side=='L' else target
            if not chain or not (chain[0]['before']==root_expect if rec['space']=='planar' else same_sphere(chain[0]['before'],root_expect)):
                raise SystemExit(f'{side} branch source binding mismatch {rec["id"]}')
            for a,b in zip(chain,chain[1:]):
                if (a['after'][0],a['after'][1])!=(b['before'][0],b['before'][1]) if rec['space']=='spherical' else a['after']!=b['before']:
                    raise SystemExit(f'branch discontinuity {rec["id"]}/{side}')
            if chain and chain[-1]['after']!=header_center and rec['space']=='planar': raise SystemExit(f'planar chain misses header terminal {rec["id"]}')
            if chain and not same_sphere(chain[-1]['after'],header_center) and rec['space']=='spherical': raise SystemExit(f'sphere chain misses terminal {rec["id"]}')
        if len(branches)==2:
            left,right=branches['L'],branches['R']
            if not left or not right: raise SystemExit(f'empty branch {rec["id"]}')
            if rec['space']=='planar':
                if left[-1]['after']!=right[-1]['after']: raise SystemExit(f'planar arms fail to meet {rec["id"]}')
            elif not same_sphere(left[-1]['after'],right[-1]['after']): raise SystemExit(f'sphere arms fail to meet {rec["id"]}')
            # Two-sided search output represents source->meet and target->meet.
            steps=left+invert_steps(right)
        else:
            steps=branches.get('L') or branches.get('R')
        endpoints=(steps[0]['before'],steps[-1]['after'])
        same=lambda a,b: (a==b if rec['space']=='planar' else same_sphere(a,b))
        if not ((same(endpoints[0],source) and same(endpoints[1],target)) or (same(endpoints[0],target) and same(endpoints[1],source))):
            raise SystemExit(f'certificate path endpoints do not match source/target: {rec["id"]}')
        if rec['space']=='planar':
            order=compare_gc(source,target)
            if order==0: raise SystemExit(f'bit endpoints are identical; no strict identity-reduction binding {rec["id"]}')
            input_code,terminal_code=(target,source) if order==1 else (source,target)
            if steps[0]['before']==terminal_code: steps=invert_steps(steps)
            if steps[0]['before']!=input_code or steps[-1]['after']!=terminal_code: raise SystemExit(f'cannot orient planar path {rec["id"]}')
            trace={'schema':'gauss-move-trace-v1','input':input_code,'result':'reduction_found','terminal':terminal_code,
                   'target':{'transform':'identity','gcode':terminal_code},'nodes':len(steps),
                   'max_crossings':max(len(x['before'][1]) for x in steps),'max_nodes':len(steps),'max_depth':len(steps),
                   'involution':False,'crossing_decrease':False,
                   'steps':[{'before':x['before'],'after':x['after'],'kind':x['kind'],'args':x['args']} for x in steps]}
            replay=verify_trace(trace)
            if replay['status']!='verified': raise SystemExit(f'planar replay failed: {rec["id"]}')
            traces.append(trace)
            replay_info={'mode':'independent planar face rewrite replay','steps':len(steps),'status':'verified'}
        else:
            witnesses=[]
            for side,chain in branches.items():
                for step in chain:
                    witnesses.append({'side':side,'token':step['token'],'witness':sphere_step(step['before'],step['after'],step['token'])})
            sphere_steps+=len(witnesses)
            replay_info={'mode':'independent spherical per-step planar-face replay','steps':len(witnesses),'status':'verified'}
        bindings.append({'space':rec['space'],'id':rec['id'],'bit':rec['bit'],'operation':rec['operation'],
                         'source_code':rec['source_code'],'target_code':rec['target_code'],
                         'certificate':ev['result_path'],'certificate_sha256':digest,'replay':replay_info})
    TRACE.write_text(''.join(json.dumps(t,separators=(',',':'))+'\n' for t in traces))
    out={'schema':'baseline-positive-search-replay-v1','status':'verified','records':len(records),
         'planar_records':sum(r['space']=='planar' for r in records),'spherical_records':sum(r['space']=='spherical' for r in records),
         'planar_traces_replayed':len(traces),'spherical_steps_replayed':sphere_steps,'bindings':bindings,
         'trace_sha256':hashlib.sha256(TRACE.read_bytes()).hexdigest()}
    (HERE/'search_certificate_replay_summary.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:out[k] for k in ('status','records','planar_traces_replayed','spherical_steps_replayed','trace_sha256')},indent=2))
if __name__=='__main__': main()
