"""Safe Tietze elimination functions copied from hgraph_s3_pilot.py."""
from collections import Counter

def inv(w):
    return [-x for x in reversed(w)]


def free_reduce(w):
    out=[]
    for x in w:
        if out and out[-1] == -x:
            out.pop()
        else:
            out.append(x)
    return out


def cyclic_reduce(w):
    out=free_reduce(w)
    while len(out)>1 and out[0] == -out[-1]:
        out=out[1:-1]
    return out


def substitute(w, images):
    out=[]
    for x in w:
        if abs(x) in images:
            piece=images[abs(x)]
            out.extend(piece if x>0 else inv(piece))
        else:
            out.append(x)
    return free_reduce(out)


def safe_tietze(generators, relators, peripherals):
    """Eliminate a generator occurring once in one relator; track all words."""
    relators=[cyclic_reduce(r) for r in relators]
    relators=[r for r in relators if r]
    images={g:[g] for g in generators}
    gens=list(generators)
    trace=[]
    while True:
        choice=None
        for ri,r in enumerate(relators):
            counts=Counter(abs(x) for x in r)
            hit=next((g for g,n in counts.items() if n==1),None)
            if hit is not None:
                pos=next(i for i,x in enumerate(r) if abs(x)==hit)
                choice=(ri,hit,pos)
                break
        if choice is None:
            break
        ri,g,pos=choice
        r=relators.pop(ri)
        x=r[pos]
        remainder=free_reduce(r[pos+1:]+r[:pos])
        image=inv(remainder) if x>0 else remainder
        # Update reconstruction words for every original generator.
        for original in images:
            images[original]=substitute(images[original],{g:image})
        images[g]=free_reduce(image)
        # Substitute in all remaining relators and peripheral words.
        relators=[cyclic_reduce(substitute(r,{g:image})) for r in relators]
        relators=[r for r in relators if r]
        peripherals={k:[substitute(w,{g:image}) for w in ws]
                     for k,ws in peripherals.items()}
        gens.remove(g)
        trace.append({"eliminated":g,"solved_word":image,"from_relator":r})
    return gens, relators, peripherals, images, trace


