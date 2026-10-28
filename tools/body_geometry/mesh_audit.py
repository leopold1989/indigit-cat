"""Finite-precision diagnostic line traversal of an archived ASCII OpenFOAM mesh."""
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import re

from .engineering import cross,dot,sub,lerp


def list_body(path):
    text=re.sub(r'/\*.*?\*/|//[^\n]*','',path.read_text(),flags=re.S)
    match=re.fullmatch(r'\s*(\d+)\s*\((.*)\)\s*;?\s*',text[text.index('}')+1:],flags=re.S)
    if not match:
        raise ValueError('unsupported ASCII mesh list '+str(path))
    return int(match[1]),match[2]


def labels(path):
    n,text=list_body(path)
    values=list(map(int,re.findall(r'\d+',text)))
    if len(values)!=n:
        raise ValueError('mesh label count mismatch')
    return values


def hit_triangle(a,b,tri):
    d=sub(b,a)
    p,q,r=tri
    e1,e2=sub(q,p),sub(r,p)
    h=cross(d,e2)
    determinant=dot(e1,h)
    if abs(determinant)<1e-14:
        return None
    s=sub(a,p)
    u=dot(s,h)/determinant
    qq=cross(s,e1)
    v=dot(d,qq)/determinant
    t=dot(e2,qq)/determinant
    if -1e-10<=u<=1+1e-10 and v>=-1e-10 and u+v<=1+1e-10 and 0<=t<=1:
        return t
    return None


def trace_witness(points,faces,owner,neighbor,patch,levels,body_point,wheel_point,wheel):
    a,b=lerp(body_point,wheel_point,-.5),lerp(body_point,wheel_point,1.5)
    lo=[min(a[k],b[k])-1e-10 for k in range(3)]
    hi=[max(a[k],b[k])+1e-10 for k in range(3)]
    hits=[]
    for f,ids in enumerate(faces):
        pp=[points[i] for i in ids]
        if any(max(p[k] for p in pp)<lo[k] or min(p[k] for p in pp)>hi[k] for k in range(3)):
            continue
        values=[t for i in range(1,len(pp)-1) for t in [hit_triangle(a,b,(pp[0],pp[i],pp[i+1]))] if t is not None]
        if values:
            # One planar face can hit both fan triangles on their common diagonal.
            if max(values)-min(values)>1e-7:
                return {'status':'unknown','reason':'nonplanar/overlapping face gives separated line intersections','face0':f}
            hits.append((sum(values)/len(values),f))
    hits.sort()
    clusters=[]
    for t,f in hits:
        if clusters and abs(t-clusters[-1]['t'])*math.dist(a,b)<1e-8:
            clusters[-1]['faces'].append(f)
        else:
            clusters.append({'t':t,'faces':[f]})
    def boundary_hits(name):
        return [i for i,event in enumerate(clusters) if any(patch.get(f)==name for f in event['faces'])]
    bodyhits,wheelhits=boundary_hits('body'),boundary_hits(wheel)
    if not bodyhits or not wheelhits:
        return {'status':'unknown','reason':'required source-gap line does not cross both named mesh boundaries','bodyEvents':bodyhits,'wheelEvents':wheelhits}
    start=min(bodyhits,key=lambda i:abs(clusters[i]['t']-.25))
    end=min(wheelhits,key=lambda i:abs(clusters[i]['t']-.75))
    if start>=end:
        return {'status':'failed','reason':'boundary order reversed or merged'}
    def cells(event):
        out=set()
        for f in event['faces']:
            out.add(owner[f])
            if f<len(neighbor):
                out.add(neighbor[f])
        return out
    intervals=[]
    for i in range(start,end):
        common=cells(clusters[i])&cells(clusters[i+1])
        if len(common)!=1:
            return {'status':'unknown','reason':'ambiguous edge/vertex crossing or inconsistent cell adjacency','candidateCells':sorted(common)}
        cell=next(iter(common))
        intervals.append({'cell0':cell,'level':levels[cell],'lineWidth_m':(clusters[i+1]['t']-clusters[i]['t'])*math.dist(a,b)})
    p=lerp(a,b,clusters[start]['t'])
    q=lerp(a,b,clusters[end]['t'])
    good=len(intervals)>=4 and all(v['level']>=5 for v in intervals)
    return {'status':'target_met' if good else 'target_not_met','wheel':wheel,
            'sourceBodyPoint_m':body_point,'sourceWheelPoint_m':wheel_point,'sourceGap_m':math.dist(body_point,wheel_point),
            'meshBodyHit_m':p,'meshWheelHit_m':q,'meshFluidGapOnLine_m':math.dist(p,q),
            'bodyAlongLineDisplacement_m':math.dist(p,body_point),'wheelAlongLineDisplacement_m':math.dist(q,wheel_point),
            'fluidCellIntervals':intervals,'fluidCellCount':len(intervals),
            'method':'face-fan line intersections plus owner/neighbour adjacency; finite double precision; four diagnostic lines, not global minimum certification'}


def audit(poly,witnesses):
    n,text=list_body(poly/'points')
    points=[tuple(map(float,row.split())) for row in re.findall(r'\(([^()]*)\)',text)]
    assert len(points)==n
    n,text=list_body(poly/'faces')
    faces=[list(map(int,row.split())) for row in re.findall(r'\d+\(([^()]*)\)',text)]
    assert len(faces)==n
    owner,neighbor,levels=labels(poly/'owner'),labels(poly/'neighbour'),labels(poly/'cellLevel')
    patches=[]
    for name,section in re.findall(r'(\w+)\s*\{([^{}]+)\}',(poly/'boundary').read_text()):
        start=re.search(r'\bstartFace\s+(\d+)',section)
        size=re.search(r'\bnFaces\s+(\d+)',section)
        if start and size:
            patches.append({'name':name,'startFace':int(start[1]),'nFaces':int(size[1])})
    patch={i:p['name'] for p in patches for i in range(p['startFace'],p['startFace']+p['nFaces'])}
    edge_patches=defaultdict(set)
    for f,name in patch.items():
        ids=faces[f]
        for a,b in zip(ids,ids[1:]+ids[:1]):
            edge_patches[tuple(sorted((a,b)))].add(name)
    pairs=Counter()
    for names in edge_patches.values():
        if 'body' in names:
            for wheel in ('wheel_FL','wheel_FR','wheel_RL','wheel_RR'):
                if wheel in names:
                    pairs[wheel]+=1
    traces=[]
    for record in witnesses:
        p,q=record['witness_m']
        traces.append(trace_witness(points,faces,owner,neighbor,patch,levels,p,q,record['componentB']))
    bad={name:labels(poly/'sets'/name) for name in ('skewFaces','cellDeterminant','concaveCells') if (poly/'sets'/name).exists()}
    cellsets=set(bad.get('cellDeterminant',[]))|set(bad.get('concaveCells',[]))
    touches=defaultdict(set)
    for f,name in patch.items():
        if owner[f] in cellsets:
            touches[owner[f]].add(name)
    return {'schema':'diagnostic-mesh-audit-1','points':len(points),'faces':len(faces),'cells':len(levels),
            'cellLevelCounts':dict(Counter(levels)),'patches':patches,
            'bodyWheelSharedEdges':dict(pairs),'bodyWheelTopologyTargetMet':not pairs,
            'gapWitnessTraces':traces,'fourGapTargetsMet':all(v['status']=='target_met' for v in traces),
            'badSetCounts':{name:len(ids) for name,ids in bad.items()},
            'badCellDirectPatches':{name:dict(Counter('+'.join(sorted(touches[c])) or 'interior_no_direct_boundary_face' for c in ids)) for name,ids in bad.items() if name!='skewFaces'},
            'solverReady':False,'mapEligible':False,'independentReview':'not_run'}
