#!/usr/bin/env python3
"""S3 H-graph screen for controls and residuals with unique planar extraction."""
import hashlib, itertools, json, time
from collections import Counter
from pathlib import Path
import hgraph_extraction_pilot as pilot
import hgraph_rotation_diagnostic as diag
import hgraph_s3_pilot as s3

ROOT=Path(__file__).resolve().parent
UP=ROOT.parents[1]
RES=UP/"resolution_37/w1/planar_residuals.jsonl"
MAX_SECONDS=130
MAX_LANE_ORDERS=512
MAX_VALID_EMBEDDINGS=2

CONTROLS={
 "4_93":"-1 2 -3 1 -4 3 -2 4|-++-|1 3 6",
 "5_100":"-1 -2 2 3 -4 1 -5 4 -3 5|-+++-|2",
}


def lane_candidates(visits,signs,exterior):
    geom=pilot.dual_tree_paths(visits,signs,exterior)
    events=pilot.path_events(visits,signs,geom)
    repeated={}
    all_arcs=sorted({e["arc"] for e in events})
    for arc in all_arcs:
        ids=[e["event"] for e in events if e["arc"]==arc]
        if len(ids)>1: repeated[arc]=ids
    if len(repeated)>9:
        return geom,events,[],f"lane_order_count_2^{len(repeated)} exceeds cap"
    keys=list(repeated)
    orders=[]
    for flips in itertools.product((False,True),repeat=len(keys)):
        order={}
        for arc,flip in zip(keys,flips):
            ids=repeated[arc]
            order[str(arc)]=ids[::-1] if flip else ids[:]
        for arc in all_arcs:
            if arc not in repeated:
                order[str(arc)]=[e["event"] for e in events if e["arc"]==arc]
        orders.append(order)
        if len(orders)>MAX_LANE_ORDERS:
            return geom,events,[],f"lane_order_cap_{MAX_LANE_ORDERS}"
    return geom,events,orders,None


def find_embeddings(label,code,deadline):
    visits,signs,ext=pilot.code_parts(code)
    geom,events,orders,why=lane_candidates(visits,signs,ext)
    if why:return {"label":label,"status":"skipped","reason":why}
    valid=[]
    for oi,order in enumerate(orders):
        candidate=pilot.build_candidate(label,visits,signs,ext,events,order)
        edge_words=candidate["edge_words"]
        allsigns=list(candidate["crossing_signs"])
        for tr,hr in itertools.product((False,True),repeat=2):
            for ip in itertools.permutations((1,2,3)):
                f,boundary=diag.faces_and_boundary(edge_words,allsigns,ext,len(signs),tr,hr,ip)
                if f==len(allsigns)+4 and boundary==sorted(ext):
                    valid.append({"order_index":oi,"order_choices":order,
                                  "tail_reversed":tr,"head_reversed":hr,
                                  "infinity_order_indices":[0,*ip],
                                  "faces":f,"edge_words":edge_words,
                                  "signs":allsigns,
                                  "dual_paths":{"tail_to_exterior":geom["tail_to_exterior"],
                                                "head_to_exterior":geom["head_to_exterior"],
                                                "through_arcs":[e["arc"] for e in events]}})
                    if len(valid)>=MAX_VALID_EMBEDDINGS:
                        break
            if len(valid)>=MAX_VALID_EMBEDDINGS:break
        if len(valid)>=MAX_VALID_EMBEDDINGS:break
        if time.monotonic()>deadline:
            return {"label":label,"status":"timeout_extract","checked_lane_orders":oi+1,
                    "valid_embeddings_found":len(valid),"exterior":ext}
    if len(valid)!=1:
        return {"label":label,"status":"skipped",
                "reason":"no_genus0_exterior_embedding" if not valid else "multiple_embeddings",
                "lane_orders_tested":len(orders),"valid_embeddings_found":len(valid),
                "exterior":ext}
    return {"label":label,"status":"unique_embedding","exterior":ext,
            "candidate_lane_orders":len(orders),"embedding":valid[0]}


def evaluate_unique(label,extraction,deadline):
    e=extraction["embedding"]
    data=pilot.relation_data(e["edge_words"],e["signs"])
    generators=sorted({g for arr in data["generator_names"].values() for g in arr})
    original_rels=[x["word"] for x in data["crossing_relators"]]
    original_rels += [data["tail_vertex_relator"],data["head_vertex_relator"],data["infinity_vertex_relator"]]
    edge_start={edge:data["generator_names"][edge][0] for edge in pilot.EDGES}
    edge_end={edge:data["generator_names"][edge][-1] for edge in pilot.EDGES}
    peripherals={
      "tail":[[edge_start["zero"]],[edge_start["minus_tail"]],[edge_start["plus_tail"]]],
      "head":[[edge_end["zero"]],[edge_end["plus_head"]],[edge_end["minus_head"]]],
    }
    remain,rels,pafter,images,trace=s3.safe_tietze(generators,original_rels,peripherals)
    if len(remain)>5:
        return {"status":"skipped","reason":"free_rank_over_5","free_generators":len(remain),
                "reduced_relators":rels}
    homs=Counter(); edgeprof=Counter(); checked=0; checked_original=0
    perms=s3.perms_s3(); total=6**len(remain)
    for i,vals in enumerate(itertools.product(perms,repeat=len(remain))):
        if time.monotonic()>deadline:
            return {"status":"timeout_s3","free_generators":len(remain),
                    "candidate_assignments":total,"checked_assignments":i}
        amap=dict(zip(remain,vals))
        if any(s3.eval_word(r,amap)!=(0,1,2) for r in rels):continue
        original_assignment={g:s3.eval_word(images[g],amap) for g in generators}
        assert all(s3.eval_word(r,original_assignment)==(0,1,2) for r in original_rels)
        checked_original+=1
        tail=[s3.eval_word(w,amap) for w in pafter["tail"]]
        head=[s3.eval_word(w,amap) for w in pafter["head"]]
        tord=s3.subgroup_order(tail); hord=s3.subgroup_order(head)
        homs[tord,hord]+=1
        edges=[s3.eval_word(images[edge_start[x]],amap) for x in pilot.EDGES]
        types=tuple(s3.cycle_type(x) for x in edges)
        edgeprof[(*types,tord,hord)]+=1
        checked+=1
    trans=Counter()
    for k,n in edgeprof.items():
        z,a,b,c,d,t,h=k
        trans[(z,d,c,b,a,h,t)]+=n
    mismatch=[{"key":repr(k),"count":edgeprof[k],"revrot_count":trans[k]}
              for k in sorted(set(edgeprof)|set(trans),key=repr) if edgeprof[k]!=trans[k]]
    diff={}
    for t,h in sorted({p for p in homs}|{(h,t) for t,h in homs}):
        if homs[t,h]!=homs[h,t]:diff[f"{t},{h}"]=homs[t,h]-homs[h,t]
    return {"status":"complete","group":"S3","generator_count":len(generators),
            "free_generators":len(remain),"reduced_relators":rels,
            "total_homomorphisms":checked,
            "original_relators_reconstruction_verified":checked_original,
            "C_tail_head":{f"{t},{h}":n for (t,h),n in sorted(homs.items())},
            "C_asymmetry_differences":diff,"C_symmetric":not bool(diff),
            "full_edge_profile_revrot_symmetric":not bool(mismatch),
            "full_edge_profile_revrot_mismatches":mismatch,
            "full_edge_profile":[{"cycle_types":[list(v) for v in k[:5]],
                                  "tail_order":k[5],"head_order":k[6],"count":n}
                                 for k,n in sorted(edgeprof.items(),key=repr)],
            "original_generator_reconstruction":{str(k):v for k,v in images.items()},
            "peripheral_original_generator_ids":{
                "tail":[w[0] for w in peripherals["tail"]],
                "head":[w[0] for w in peripherals["head"]]},
            "peripheral_reconstruction_words":pafter,
            "tietze_trace":trace}


def main():
    started=time.monotonic(); deadline=started+MAX_SECONDS
    code_map=dict(CONTROLS)
    residuals={}
    for line in RES.read_text().splitlines():
        r=json.loads(line); residuals[r["id"]]=r["source_code"]
    code_map.update(residuals)
    outputs={}
    for label,code in code_map.items():
        if time.monotonic()>deadline:
            outputs[label]={"status":"not_started_runtime_cap"};continue
        extraction=find_embeddings(label,code,deadline)
        if extraction["status"]!="unique_embedding":
            outputs[label]={"extraction":extraction}
            continue
        result=evaluate_unique(label,extraction,deadline)
        outputs[label]={"extraction":extraction,"s3":result}
        if result.get("C_asymmetry_differences") or result.get("full_edge_profile_revrot_mismatches"):
            payload={"status":"asymmetry_witness_found_stop","cases":outputs,
                     "elapsed_seconds":round(time.monotonic()-started,3)}
            break
    else:
        payload={"status":"completed_bounded_screen","cases":outputs,
                 "elapsed_seconds":round(time.monotonic()-started,3)}
    payload["source_files"]={
        "pilot_script_sha256":hashlib.sha256((ROOT/"hgraph_extraction_pilot.py").read_bytes()).hexdigest(),
        "rotation_diagnostic_sha256":hashlib.sha256((ROOT/"hgraph_rotation_diagnostic.py").read_bytes()).hexdigest(),
        "input_residuals_sha256":hashlib.sha256(RES.read_bytes()).hexdigest(),
        "control_source":"output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt",
    }
    payload["script_sha256"]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (ROOT/"hgraph_s3_batch.json").write_text(json.dumps(payload,indent=2)+"\n")
    print(payload["status"],"elapsed",payload["elapsed_seconds"],"processed",len(outputs),
          "unique",sum(v.get("s3",{}).get("status")=="complete" for v in outputs.values()),
          "skipped",sum(v.get("extraction",{}).get("status")=="skipped" for v in outputs.values()))
    for name,v in outputs.items():
        ext=v.get("extraction",{})
        s=v.get("s3",{})
        print(name,ext.get("status"),ext.get("reason"),s.get("status"),
              "free",s.get("free_generators"),"hom",s.get("total_homomorphisms"),
              "Casym",s.get("C_asymmetry_differences"),
              "full",s.get("full_edge_profile_revrot_symmetric"))


if __name__=="__main__":main()

