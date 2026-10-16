"""Export the authored Qt shell to an offline design preview. No C++ build.

The small, fail-closed translator only accepts the current pure sedan helpers
and neutralShellGeometry patch lambda. Geometry expressions are extracted from
C++ on every export, rather than maintaining a second styled vehicle model.
"""
from pathlib import Path
import hashlib
import re

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "include/vehicle/display_geometry.hpp"
SCENE = ROOT / "src/vehicle_scene.cpp"


def balanced(text, start):
    depth = 1
    i = start
    while depth:
        i += 1
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
    return text[start + 1:i]


def translate(body):
    body = re.sub(r"//[^\n]*", "", body)
    body = re.sub(r"namespace d = vehicle::display;", "", body)
    body = body.replace("Shell result;", "let result=[];")
    body = re.sub(r"result\.reserve\([^;]+;", "", body)
    body = re.sub(r"constexpr std::array<[^>]+> (\w+)\{([^}]+)\};", r"const \1=[\2];", body)
    body = re.sub(r"for\s*\(double (\w+)\s*:\s*\{([^}]+)\}\)", r"for(const \1 of [\2])", body)
    body = re.sub(r"\[(?:=)?\]\(double u, double v\)", "function(u,v)", body)
    body = re.sub(r"return (?:Vec)?\{([^{}]+)\};", r"return point(\1);", body)
    body = re.sub(r"\bconst (?:double|auto)\b", "const", body)
    body = re.sub(r"\b(?:double|int)\b", "let", body)
    body = re.sub(r"\bd::", "", body)
    body = body.replace("std::clamp", "clamp")
    body = body.replace("std::copysign", "copySign")
    for name in ("abs", "pow", "sqrt", "max", "min", "exp", "sin", "cos"):
        body = body.replace("std::" + name, "Math." + name)
    if "std::" in body or "Vec{" in body or "double " in body:
        raise ValueError("Unsupported C++ geometry expression; update translator explicitly")
    return body


def export():
    header, scene = HEADER.read_text(encoding="utf-8"), SCENE.read_text(encoding="utf-8")
    js = "const pi=Math.PI,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),copySign=(a,b)=>Math.abs(a)*(b<0?-1:1),point=(x,y,z)=>({x,y,z});\n"
    track = re.search(r"neutralWheelY\s*=\s*([\d.]+)", header).group(1)
    js += f"const neutralWheelY={track};\n"
    for name, args in (("sedanWidth", "x"), ("sedanDeck", "x"), ("sedanArchBottom", "x"), ("sedanRoof", "x"), ("sedanRoofPatch", "u,v"), ("sedanBodySurface", "x,t"), ("sedanWindshield", "u,v"), ("sedanBacklight", "u,v"), ("sedanSideWindow", "u,v,door,side")):
        start = header.index("{", header.index(name + "("))
        js += f"function {name}({args}){{{translate(balanced(header,start))}}}\n"
    begin = scene.index("static const Shell shell = [] {", scene.index("const Shell& neutralShellGeometry()"))
    start = scene.index("{", begin)
    js += "function sourceShell(){" + translate(balanced(scene, start)) + "}\n"
    template = (ROOT / "tools/design-review/scene-preview-template.html").read_text(encoding="utf-8")
    digest = hashlib.sha256((header + scene).encode()).hexdigest()
    output = template.replace("/* SOURCE_GEOMETRY */", js).replace("SOURCE_SHA256", digest)
    target = ROOT / "tools/design-review/scene-upgrade.html"
    target.write_text("\n".join(line.rstrip() for line in output.splitlines()) + "\n", encoding="utf-8")
    print(f"Wrote {target.relative_to(ROOT)}; C++ source SHA256 {digest}")


if __name__ == "__main__":
    export()
