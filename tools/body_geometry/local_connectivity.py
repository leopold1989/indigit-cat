"""Recompute the installed checkMesh face statistics on a frozen local extraction."""
from collections import Counter,defaultdict
import json

from .local_diagnosis import BASE
from .package import write_json


def shared_chain(face,common):
    starts=[i for i,v in enumerate(face) if v in common and face[i-1] not in common]
    if len(starts)!=1:
        return None
    out=[]
    i=starts[0]
    while face[i] in common:
        out.append(face[i])
        i=(i+1)%len(face)
        if i==starts[0]:
            return None
    return out if len(out)==len(common) else None


def main():
    local=json.loads((BASE/'local-mesh.json').read_text())
    faces={int(k):v for k,v in local['faces'].items()}
    points={int(k):v for k,v in local['points_m'].items()}
    ids=sorted(local['sets']['edgeFaces'])
    baffles,contained,order=[],[],[]
    for pos,i in enumerate(ids):
        a=faces[i]['points']
        aa=set(a)
        for j in ids[pos+1:]:
            b=faces[j]['points']
            common=aa.intersection(b)
            n=len(common)
            if n==len(a) or n==len(b):
                if len(a)==len(b):
                    reverse=any(a==b[k:]+b[:k] for k in range(len(b)))
                    bb=list(reversed(b))
                    opposite=any(a==bb[k:]+bb[:k] for k in range(len(bb)))
                    baffles.append({'faceA':i,'faceB':j,'vertexCount':n,'sameOrientedRing':reverse,'oppositeOrientedRing':opposite,'patches':[faces[i]['patch'],faces[j]['patch']]})
                else:
                    contained.append({'faceA':i,'faceB':j,'sizeA':len(a),'sizeB':len(b),'commonPointIds':sorted(common),'patches':[faces[i]['patch'],faces[j]['patch']]})
            elif n>=2:
                ca,cb=shared_chain(a,common),shared_chain(b,common)
                if ca is None or cb is None or (ca!=cb and ca!=list(reversed(cb))):
                    order.append({'faceA':i,'faceB':j,'commonPointIds':sorted(common),'chainA':ca,'chainB':cb,'patches':[faces[i]['patch'],faces[j]['patch']]})
    # Source increments error counts once per lower-index anchor face, not per pair.
    duplicate_anchor=len({r['faceA'] for r in contained})
    order_anchor=len({r['faceA'] for r in order})
    counts={'bafflePairs':len(baffles),'containedPointSetPairs':len(contained),'duplicateAnchorFaces':duplicate_anchor,
            'nonconsecutiveSharedPointPairs':len(order),'nonconsecutiveAnchorFaces':order_anchor}
    if (len(baffles),duplicate_anchor,order_anchor)!=(4,79,79):
        raise ValueError('local recomputation does not match native semantics '+repr(counts))
    edge_faces=defaultdict(list)
    for f,row in faces.items():
        if row['patch']=='body':
            pp=row['points']
            for a,b in zip(pp,pp[1:]+pp[:1]):
                edge_faces[tuple(sorted((a,b)))].append(f)
    bad_edges=[{'pointIds':edge,'points_m':[points[i] for i in edge],'incidentBodyFaces':ff} for edge,ff in edge_faces.items() if len(ff)>2]
    bad_endpoints=set(i for row in bad_edges for i in row['pointIds'])
    report={'schema':'local-connectivity-mechanism-1','counts':counts,'baffles':baffles,'pointSetContainmentPairs':contained,'nonconsecutivePairs':order,
            'bodyNonmanifoldEdges':bad_edges,'bodyEdgeEndpointIds':sorted(bad_endpoints),
            'matchesNativeEightConflictPoints':bad_endpoints==set(local['sets']['nonManifoldPoints']),
            'interpretation':'native79 is anchor-face count, not79 identical geometry faces; differing-size mesh polygons contain one another point set; partial overlap requires geometric interpretation',
            'stageOfCreation':'unknown_per_face_without_intermediate_meshes'}
    write_json(BASE/'connectivity-mechanism.json',report)
    print(json.dumps({'counts':counts,'baffles':baffles,'bodyNonmanifoldEdges':bad_edges,'matchesNativeEightConflictPoints':report['matchesNativeEightConflictPoints']}))


if __name__=='__main__':
    main()
