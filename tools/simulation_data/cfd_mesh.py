"""Original rectilinear bluff-body mesh; no CAD assets or implicit mesher."""
from collections import defaultdict
import json
import math
from pathlib import Path
from .common import finite


def block_faces(ids):
    return [[ids[i] for i in face] for face in
            ((0,4,7,3), (1,2,6,5), (0,1,5,4), (3,7,6,2), (0,3,2,1), (4,5,6,7))]


def mesh_description(height, body_height, factor):
    finite([height, body_height, factor])
    if height not in (.15, .25) or body_height not in (1., 1.2) or factor not in (1., 1.5, 2.):
        raise ValueError("outside frozen geometry/mesh domain")
    axes = ([-20., -2.1, 2.1, 10.], [-5., -.9, .9, 5.], [0., height, height+body_height, 6.])
    counts = [[math.ceil(n*factor) for n in ns] for ns in ((12,12,10),(8,6,8),(3,8,10))]
    vertices = [(x,y,z) for z in axes[2] for y in axes[1] for x in axes[0]]
    vid = lambda i,j,k: i+4*j+16*k
    blocks, all_faces = [], defaultdict(list)
    for k in range(3):
        for j in range(3):
            for i in range(3):
                if (i,j,k) == (1,1,1):
                    continue
                ids = [vid(i+di,j+dj,k+dk) for di,dj,dk in
                       ((0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1))]
                blocks.append({"vertices": ids, "counts": [counts[0][i],counts[1][j],counts[2][k]]})
                for face in block_faces(ids):
                    all_faces[tuple(sorted(face))].append(face)
    boundary = {key: [] for key in ("inlet", "outlet", "outer", "ground", "body")}
    for faces in all_faces.values():
        if len(faces) == 2:
            continue
        if len(faces) != 1:
            raise ValueError("non-manifold mesh")
        face = faces[0]
        points = [vertices[i] for i in face]
        if all(p[0] == 10. for p in points):
            name = "inlet"
        elif all(p[0] == -20. for p in points):
            name = "outlet"
        elif all(p[2] == 0. for p in points):
            name = "ground"
        elif any(all(p[a] == value for p in points) for a,value in ((1,-5.),(1,5.),(2,6.))):
            name = "outer"
        else:
            name = "body"
        boundary[name].append(face)
    return {"vertices": vertices, "blocks": blocks, "boundary": boundary,
            "cells": sum(math.prod(b["counts"]) for b in blocks)}


def header(name, cls="dictionary"):
    return f"FoamFile\n{{ version 2.0; format ascii; class {cls}; object {name}; }}\n"


def make_case(path, speed, beta, height, body_height, mesh_factor):
    finite([speed,beta,height,body_height,mesh_factor])
    if speed not in (10.,20.) or beta not in (0.,5.):
        raise ValueError("outside frozen operating domain")
    mesh = mesh_description(height, body_height, mesh_factor)
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)

    def write(name, text):
        dest = path/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="ascii", newline="\n") as stream:
            stream.write(text)
    vector = lambda items: "("+" ".join(format(x,".12g") for x in items)+")"
    config = {"speed_mps": speed, "beta_deg": beta, "ride_height_m": height,
              "body_height_m": body_height, "mesh_factor": mesh_factor, "cells": mesh["cells"],
              "rho_kgpm3": 1.225, "nu_m2ps": 1.5e-5, "Sref_m2": 2.16, "Lref_m": 4.2,
              "CG_m": [0,0,.55], "iterations": 1000, "provenance": "assumed",
              "ground": "fixed_no_slip", "wheels": "absent", "roll_rad": 0., "pitch_rad": 0.,
              "runtime": "Ubuntu OpenFOAM 1912.200626-1", "model": "steady-RANS-kOmegaSST-original-box-1"}
    write("case.json", json.dumps(config, indent=2, sort_keys=True)+"\n")
    write("mesh.json", json.dumps(mesh, sort_keys=True)+"\n")
    block_text = header("blockMeshDict")+"convertToMeters 1;\nvertices\n(\n"
    block_text += "\n".join(vector(v) for v in mesh["vertices"])+"\n);\nblocks\n(\n"
    block_text += "\n".join("hex "+vector(b["vertices"])+" "+vector(b["counts"])+
                            " simpleGrading (1 1 1)" for b in mesh["blocks"])
    block_text += "\n);\nedges ();\nboundary\n(\n"
    for name, faces in mesh["boundary"].items():
        kind = "wall" if name in ("body","ground") else "patch"
        block_text += name+" { type "+kind+"; faces (\n"+"\n".join(vector(f) for f in faces)+"\n); }\n"
    write("system/blockMeshDict", block_text+"\n);\nmergePatchPairs ();\n")
    velocity = vector((-speed*math.cos(math.radians(beta)), speed*math.sin(math.radians(beta)), 0.))
    kinetic = 1.5*(speed*.01)**2
    omega = math.sqrt(kinetic)/(.09**.25*.1)
    dimensions = {"U": "0 1 -1 0 0 0 0", "p": "0 2 -2 0 0 0 0",
                  "k": "0 2 -2 0 0 0 0", "omega": "0 0 -1 0 0 0 0", "nut": "0 2 -1 0 0 0 0"}
    for field, value in (("U",velocity),("p","0"),("k",f"{kinetic:.12g}"),
                         ("omega",f"{omega:.12g}"),("nut","0")):
        text = header(field, "volVectorField" if field == "U" else "volScalarField")
        text += f"dimensions [{dimensions[field]}];\ninternalField uniform {value};\nboundaryField\n{{\n"
        for name in mesh["boundary"]:
            if field == "p":
                bc = "type fixedValue; value uniform 0;" if name == "outlet" else "type zeroGradient;"
            elif field == "nut":
                bc = ("type nutkWallFunction;" if name in ("body","ground") else "type calculated;")+" value uniform 0;"
            elif name in ("body","ground"):
                bc = {"U": "type fixedValue; value uniform (0 0 0);",
                      "k": f"type kqRWallFunction; value uniform {value};",
                      "omega": f"type omegaWallFunction; value uniform {value};"}[field]
            elif name == "inlet":
                bc = f"type fixedValue; value uniform {value};"
            else:
                bc = f"type inletOutlet; inletValue uniform {value}; value uniform {value};"
            text += name+" { "+bc+" }\n"
        write("0/"+field, text+"}\n")
    write("constant/transportProperties", header("transportProperties")+
          "transportModel Newtonian;\nnu [0 2 -1 0 0 0 0] 1.5e-5;\n")
    write("constant/turbulenceProperties", header("turbulenceProperties")+
          "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs on; }\n")
    write("system/controlDict", header("controlDict")+"""
application simpleFoam;
startFrom startTime; startTime 0; stopAt endTime; endTime 1000; deltaT 1;
writeControl timeStep; writeInterval 1000; purgeWrite 0;
writeFormat ascii; writePrecision 12; writeCompression off;
timeFormat general; timePrecision 8; runTimeModifiable false;
functions
{
    forces
    {
        type forces; libs ("libforces.so"); patches (body);
        rho rhoInf; rhoInf 1.225; CofR (0 0 0.55);
        log true; writeControl timeStep; writeInterval 1;
    }
}
""")
    write("system/fvSchemes", header("fvSchemes")+"""
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes
{
    default none;
    div(phi,U) bounded Gauss linearUpwind grad(U);
    div(phi,k) bounded Gauss upwind;
    div(phi,omega) bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
wallDist { method meshWave; }
""")
    write("system/fvSolution", header("fvSolution")+"""
solvers
{
    p { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.05; }
    "(U|k|omega)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-7; relTol 0.05; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent no; }
relaxationFactors { fields { p 0.3; } equations { U 0.7; k 0.7; omega 0.7; } }
""")
    return config
