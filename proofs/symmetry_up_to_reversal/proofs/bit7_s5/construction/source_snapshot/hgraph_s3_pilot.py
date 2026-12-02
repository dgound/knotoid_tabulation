#!/usr/bin/env python3
"""Bounded S3 representation pilot for the reviewed planar H rotations."""
import hashlib, itertools, json, time
from collections import Counter
from pathlib import Path
import hgraph_extraction_pilot as pilot

ROOT = Path(__file__).resolve().parent
BASE = json.loads((ROOT / "hgraph_extraction_pilot.json").read_text())
DIAG = json.loads((ROOT / "hgraph_rotation_diagnostic.json").read_text())
MAX_SECONDS = 100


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


def perms_s3():
    return list(itertools.permutations(range(3)))


def mul(a,b):
    return tuple(a[b[i]] for i in range(3))


def invp(a):
    out=[0]*3
    for i,j in enumerate(a): out[j]=i
    return tuple(out)


def eval_word(word, assignment):
    z=(0,1,2)
    for x in word:
        v=assignment[abs(x)]
        z=mul(z,v if x>0 else invp(v))
    return z


def subgroup_order(gens):
    gens=list(gens)
    moves=gens+[invp(g) for g in gens]
    seen={(0,1,2)}
    stack=[(0,1,2)]
    while stack:
        a=stack.pop()
        for b in moves:
            c=mul(a,b)
            if c not in seen:
                seen.add(c); stack.append(c)
    return len(seen)


def cycle_type(p):
    seen=set(); lengths=[]
    for i in range(3):
        if i not in seen:
            j=i; n=0
            while j not in seen:
                seen.add(j); n+=1; j=p[j]
            lengths.append(n)
    return tuple(sorted(lengths,reverse=True))


def inverse_image_word(image, assignment):
    return eval_word(image,assignment)


def evaluate_presentation(label, edge_words, signs, elapsed_start):
    data=pilot.relation_data(edge_words,signs)
    generators=sorted({g for arr in data["generator_names"].values() for g in arr})
    rels=[x["word"] for x in data["crossing_relators"]]
    rels += [data["tail_vertex_relator"],data["head_vertex_relator"],data["infinity_vertex_relator"]]
    original_relators=[r[:] for r in rels]
    edge_start={e:data["generator_names"][e][0] for e in pilot.EDGES}
    edge_end={e:data["generator_names"][e][-1] for e in pilot.EDGES}
    peripherals={
        "tail":[[edge_start["zero"]],[edge_start["minus_tail"]],[edge_start["plus_tail"]]],
        "head":[[edge_end["zero"]],[edge_end["plus_head"]],[edge_end["minus_head"]]],
    }
    remaining, reduced, peripherals_after, images, trace = safe_tietze(generators,rels,peripherals)
    if len(remaining)>6:
        return {"label":label,"status":"skipped_free_rank_over_6","free_generators":len(remaining),
                "reduced_relators":reduced,"tietze_trace":trace}
    perms=perms_s3()
    nassign=len(perms)**len(remaining)
    order_counts=Counter()
    edge_counts=Counter()
    hom_count=0
    reconstructed_relators_verified=0
    assignments=itertools.product(perms,repeat=len(remaining))
    for idx,vals in enumerate(assignments):
        if time.monotonic()-elapsed_start > MAX_SECONDS:
            return {"label":label,"status":"timeout","free_generators":len(remaining),
                    "candidate_assignments":nassign,"checked_assignments":idx,
                    "total_homomorphisms_so_far":hom_count,"reduced_relators":reduced,
                    "tietze_trace":trace}
        amap=dict(zip(remaining,vals))
        if any(eval_word(r,amap)!=(0,1,2) for r in reduced):
            continue
        original_assignment={g:eval_word(images[g],amap) for g in generators}
        assert all(eval_word(r,original_assignment)==(0,1,2) for r in original_relators)
        reconstructed_relators_verified+=1
        hom_count+=1
        tail_vals=[eval_word(w,amap) for w in peripherals_after["tail"]]
        head_vals=[eval_word(w,amap) for w in peripherals_after["head"]]
        tord=subgroup_order(tail_vals)
        hord=subgroup_order(head_vals)
        order_counts[(tord,hord)]+=1
        ev=[eval_word(images[edge_start[e]],amap) for e in pilot.EDGES]
        types=tuple(cycle_type(x) for x in ev)
        edge_counts[(*types,tord,hord)]+=1
    order_obj={f"{t},{h}":n for (t,h),n in sorted(order_counts.items())}
    trans=Counter()
    for key,count in edge_counts.items():
        z,a,b,c,d,t,h=key
        trans[(z,d,c,b,a,h,t)]+=count
    mismatches=[]
    for key in sorted(set(edge_counts)|set(trans),key=repr):
        if edge_counts[key]!=trans[key]:
            mismatches.append({"profile":repr(key),"count":edge_counts[key],
                               "revrot_count":trans[key]})
    c_asym={}
    pairs=set(order_counts)
    for t,h in sorted({(t,h) for t,h in pairs}|{(h,t) for t,h in pairs}):
        diff=order_counts[(t,h)]-order_counts[(h,t)]
        if diff: c_asym[f"{t},{h}"]=diff
    return {
        "label":label,"status":"complete","group":"S3",
        "initial_generator_count":len(generators),"free_generators_after_tietze":len(remaining),
        "remaining_generator_ids":remaining,"reduced_relators":reduced,
        "total_homomorphisms":hom_count,
        "original_relator_reconstruction_verified_homomorphisms":reconstructed_relators_verified,
        "C_tail_head":order_obj,"C_asymmetry_count_differences":c_asym,
        "C_symmetric":not bool(c_asym),
        "full_edge_profile_cycle_types_plus_tail_head":[
            {"key":[list(x) if isinstance(x,tuple) else x for x in key],"count":count}
            for key,count in sorted(edge_counts.items(),key=repr)],
        "full_edge_profile_revrot_symmetric":not bool(mismatches),
        "full_edge_profile_revrot_mismatches":mismatches,
        "Tietze_reconstruction_words_for_original_generators":{str(g):w for g,w in images.items()},
        "tail_incident_generator_ids":[w[0] for w in peripherals["tail"]],
        "head_incident_generator_ids":[w[0] for w in peripherals["head"]],
        "tail_peripheral_words_after_elimination":peripherals_after["tail"],
        "head_peripheral_words_after_elimination":peripherals_after["head"],
        "Tietze_trace":trace,
    }


def main():
    start=time.monotonic()
    cases={}
    # No-crossing H control: x,c,a at tail; h,b,d at head; c,a,b,d at infinity.
    trivial_words={e:[] for e in pilot.EDGES}
    trivial_signs=[]
    cases["trivial_zero"]=evaluate_presentation("trivial_zero",trivial_words,trivial_signs,start)
    # Use the unique Euler-zero/exterior-preserving candidate for each code.
    for name,row in BASE["rows"].items():
        valid=DIAG["results"][name]["valid_genus0_and_exterior_current"]
        assert len(valid)==1, (name,len(valid))
        chosen=valid[0]
        candidate=row["candidates"][chosen["candidate_index"]]
        cases[name]=evaluate_presentation(name,chosen["edge_words"],
                                          list(candidate["crossing_signs"]),start)
    payload={
        "status":"bounded S3 representation pilot; exploratory, no proof-status import",
        "source_rotation_orders":"unique genus-zero/exterior-preserving rows in hgraph_rotation_diagnostic.json",
        "vertex_relators":"all crossing relators plus tail, head, and infinity relators",
        "S3_convention":"permutations of 0,1,2; products evaluated consistently",
        "results":cases,
        "elapsed_seconds":round(time.monotonic()-start,3),
    }
    payload["script_sha256"]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (ROOT/"hgraph_s3_pilot.json").write_text(json.dumps(payload,indent=2)+"\n")
    for name,result in cases.items():
        print(name,result["status"],"free",result.get("free_generators_after_tietze"),
              "rels",len(result.get("reduced_relators",[])),
              "hom",result.get("total_homomorphisms"),
              "C",result.get("C_tail_head"),
              "C_asym",result.get("C_asymmetry_count_differences"),
              "full_revrot",result.get("full_edge_profile_revrot_symmetric"))
    print("elapsed",payload["elapsed_seconds"])


if __name__=="__main__": main()

