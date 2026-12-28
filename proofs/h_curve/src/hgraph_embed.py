#!/usr/bin/env python3
"""Orders of parallel auxiliary arcs along each crossed segment."""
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
