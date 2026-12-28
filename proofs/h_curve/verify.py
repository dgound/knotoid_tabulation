"""One S6 H-curve count for all 107 pairs."""
import itertools,json,os,subprocess,sys,csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

D=Path(__file__).resolve().parent
sys.path.insert(0,str(D/'src'))
import audit_construction as audit, hgraph_embed, hgraph_extraction_pilot as pilot, rotation_diagnostic_core as diag
data=json.loads((D/'inputs.json').read_text())

edges=('zero','plus_tail','plus_head','minus_tail','minus_head')
def transformed(code,g):
    visits=list(map(int,code['gauss'].split()))
    signs=code['signs'];outer=list(map(int,code['exterior'].split()))
    if g&4:visits.reverse();outer=sorted(len(visits)-x for x in outer)
    if g&1:visits=[-i for i in visits]
    if bool(g&1)!=bool(g&2):signs=signs.translate(str.maketrans('+-','-+'))
    return '\t'.join((' '.join(map(str,visits)),signs,' '.join(map(str,outer))))
def geometry(name,g,code):
    text=transformed(code,g)
    w,s,e=text.split('\t')
    visits=list(map(int,w.split()))
    ext=list(map(int,e.split()))
    geom,events,orders,why=hgraph_embed.lane_candidates(visits,list(s),ext)
    assert not why
    choices=[]
    for order in orders:
        candidate=pilot.build_candidate(name,visits,list(s),ext,events,order)
        ew=candidate['edge_words']
        sg=list(candidate['crossing_signs'])
        routes,ew2,sg2,_=audit.rebuild_edge_words((tuple(visits),s,tuple(ext)),dict(order_choices=order,edge_words=ew,signs=sg))
        assert ew==ew2 and sg==sg2
        assert all(routes[k]==geom[k] for k in ('tail_to_exterior','head_to_exterior'))
        gm,rels=audit.independent_relators(ew,sg)
        reference=pilot.relation_data(ew,sg)
        assert reference['generator_names']==gm
        assert [r['word'] for r in reference['crossing_relators']]==rels[:-3]
        for tr,hr,ip in itertools.product((False,True),(False,True),itertools.permutations((1,2,3))):
            faces,boundary=diag.faces_and_boundary(ew,sg,ext,len(s),tr,hr,ip)
            if faces!=len(sg)+4 or boundary!=sorted(ext):continue
            args=(ew,sg,tr,hr,[0,*ip])
            rotations=audit._rotate_hgraph(*args)
            check=audit.audit_hgraph_geometry(ew,sg,ext,len(s),tr,hr,[0,*ip])
            assert check['genus_zero'] and check['exterior_matches_source']
            vertex=[]
            for v in ('tail','head','inf'):
                word=[]
                for edge,arc,side in rotations[v,0]:
                    idx=sum(x<0 for x in ew[edge][:arc])
                    word.append((-1 if side else 1)*gm[edge][idx])
                vertex.append(word)
            choices.append((ew,sg,gm,rels,vertex))
    assert choices and all(q[:2]==choices[0][:2] for q in choices)
    accepted=[q for q in choices if all(canonical(x)==canonical(y) for x,y in zip(q[3][-3:],q[4]))]
    assert len(accepted)==1
    ew,sg,gm,rels,vertex=accepted[0]
    return dict(generator_names=gm,crossing_relators=rels[:-3],vertex_relators_raw=vertex)

def canonical(w):
    return min(tuple(x[i:]+x[:i]) for x in (w,[-j for j in reversed(w)]) for i in range(len(w)))

def plan(v):
 g=v['generator_names']
 assert len(g['plus_tail'])==len(g['plus_head'])==1
 unknown=g['zero']
 eqs=[r for r in v['crossing_relators'] if all(abs(i)<=g['plus_head'][0] for i in r)]
 assert len(eqs)==len(unknown)-1
 for n in (1,2,3,4):
    for seed in itertools.combinations(unknown,n):
        known=set(seed)|{g['plus_tail'][0],g['plus_head'][0]};todo=eqs.copy();steps=[]
        while todo:
            for r in todo:
                m=[i for i,x in enumerate(r) if abs(x) not in known]
                if len(m)>1:continue
                pos=m[0] if m else 4
                if m:known.add(abs(r[pos]))
                steps.append([pos,*r]);todo.remove(r);break
            else:break
        if not todo and known.issuperset(unknown):return seed,steps
 raise ValueError('no plan')
def request(v):
    gm=v['generator_names']
    gs=sorted(i for k in edges for i in gm[k])
    assert gs==list(range(1,len(gs)+1))
    cross=v['crossing_relators'];vertex=v['vertex_relators_raw']
    assert all(len(w)==4 and w[0]==-w[2] and w[1]>0 and w[3]<0 for w in cross)
    seed,ordered=plan(v)
    yield [len(gs),*[len(gm[e]) for e in edges],len(seed),*seed]
    assert [i for e in edges for i in gm[e]]==gs
    for pos,a,b,c,d in ordered:
        assert pos in (1,3,4)
        yield [pos,a,b,-d]
    for w in vertex:yield [len(w),*w]
    for w in cross:yield w
def compute(args):
    exe,buf=args
    z=subprocess.run([str(exe)],input=buf,text=True,capture_output=True,check=True)
    return list(map(int,z.stdout.split()))
def main(tmp):
    exe=tmp/'count'
    subprocess.run([os.environ.get('CXX','c++'),'-O3','-std=c++17',str(D/'count.cpp'),'-o',str(exe)],check=True)
    items=[]
    assert len(data)==107 and len(set(p["pair"] for p in data))==107
    assert len({n for p in data for n in p['pair'].split('/')})==214
    assert all(len(p['A']['signs'])==len(p['B']['signs']) for p in data)
    assert sorted(len(p['A']['signs']) for p in data)==[5]*6+[6]*101
    for rec in data:
        for name,k in zip(rec['pair'].split('/'),'AB'):
            for g in range(8):
                v=geometry(name,g,rec[k])
                rows=list(request(v))
                items.append('\n'.join(' '.join(map(str,row)) for row in rows)+'\n')
    assert len(items)==1712
    threads=min(8,max(1,int(os.environ.get('WORKERS','4'))))
    tasks=[(exe,''.join(items[i::threads])) for i in range(threads)]
    with ThreadPoolExecutor(max_workers=threads) as pool:
        batches=list(pool.map(compute,tasks))
    assert sum(map(len,batches))==len(items)
    counts=[batches[i%threads][i//threads] for i in range(len(items))]
    summary=[]
    for j,p in enumerate(data):
        a=counts[j*16:j*16+8];b=counts[j*16+8:j*16+16]
        assert sum(a)!=sum(b),(p['pair'],a,b)
        summary.append([p['pair'],sum(a),sum(b),*a,*b])
    assert all(n%720==0 for n in counts)
    with (tmp/'computed.tsv').open('w',newline='') as f:
        out=csv.writer(f,delimiter='\t')
        out.writerow(['pair','sum_A','sum_B',*[f'{k}_{g}' for k in 'AB' for g in range(8)]])
        out.writerows(summary)
    assert (tmp/'computed.tsv').read_text()==(D/'results.tsv').read_text(), 'Counts differ from the supplied table'
    print('Verified',len(counts),'image counts. All',len(summary),'pairs have unequal sums.')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    with TemporaryDirectory() as tmp:main(Path(tmp))
