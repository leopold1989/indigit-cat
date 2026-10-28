"""Materialize an exact installed-writer final mesh as a history-free restart case."""
import json,re,shutil
from pathlib import Path
from .mesh_audit import labels,list_body
from .stage_compare import digest


def materialize(source,log,dest):
    if dest.exists():raise ValueError('restart destination already exists')
    text=log.read_text(errors='replace')
    if not re.search(r'^End\s*$',text,re.M):raise ValueError('native stage did not finish')
    times=re.findall(r'Writing mesh to time (\S+)',text)
    if not times:raise ValueError('no final native writer receipt')
    final=times[-1];poly=source/final/'polyMesh' if final!='constant' else source/'constant/polyMesh'
    required=('points','faces','owner','neighbour','boundary','cellLevel','pointLevel')
    if not all((poly/name).exists() for name in required):raise ValueError('final writer snapshot is not complete: '+final)
    nc,nf,np=None,None,None
    count=re.findall(r'mesh : cells:\s*(\d+)\s+faces:\s*(\d+)\s+points:\s*(\d+)',text)
    if count:nc,nf,np=map(int,count[-1])
    else:raise ValueError('native final dimensions not found')
    owner=labels(poly/'owner');neighbor=labels(poly/'neighbour')
    actual={'cells':max(owner+neighbor)+1,'faces':list_body(poly/'faces')[0],'points':list_body(poly/'points')[0]}
    if actual!={'cells':nc,'faces':nf,'points':np} or len(owner)!=nf or len(neighbor)>nf:raise ValueError('final mesh dimensions mismatch')
    if len(labels(poly/'cellLevel'))!=nc or len(labels(poly/'pointLevel'))!=np:raise ValueError('level addressing mismatch')
    dest.mkdir()
    for child in source.iterdir():
        if child.is_dir() and re.fullmatch(r'[0-9.]+',child.name):continue
        if child.name=='constant':
            shutil.copytree(child,dest/'constant',ignore=lambda path,names:['polyMesh'] if Path(path)==child else [])
        elif child.is_dir():shutil.copytree(child,dest/child.name)
        else:shutil.copyfile(child,dest/child.name)
    shutil.copytree(poly,dest/'constant/polyMesh')
    files={str(p.relative_to(poly)):{'bytes':p.stat().st_size,'sha256':digest(p)} for p in poly.rglob('*') if p.is_file()}
    for rel,row in files.items():
        p=dest/'constant/polyMesh'/rel
        if p.stat().st_size!=row['bytes'] or digest(p)!=row['sha256']:raise ValueError('restart copy mismatch '+rel)
    return {'sourceCase':str(source),'sourceFinalTime':final,'destinationCase':str(dest),'nativeDimensions':actual,
            'meshPayloadBytesUnchanged':True,'numericHistoryOmittedFromOperationalRestart':True,
            'reason':'immutable raw history retained separately; omit old numeric times so new stage cannot mix stale face files with fresh points',
            'files':files,'headersUnchanged':'location strings retained; payload relocated to constant for startTime0; baseline reproduction must still be measured'}
