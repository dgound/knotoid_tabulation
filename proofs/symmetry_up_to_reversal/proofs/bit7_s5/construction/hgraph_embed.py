#!/usr/bin/env python3
"""Portable candidate search copied from the archived hgraph_s3_batch.py."""
import itertools, time
import hgraph_extraction_pilot as pilot
import rotation_diagnostic_core as diag
MAX_LANE_ORDERS=512
MAX_VALID_EMBEDDINGS=2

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


