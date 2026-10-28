"""Export the authored Qt shell to an offline design preview. No C++ build.

The small, fail-closed translator only accepts the current pure sedan helpers
and shared neutral-body patch visitor. Geometry expressions are extracted from
C++ on every export, rather than maintaining a second styled vehicle model.
"""
from pathlib import Path
import hashlib
import re
import argparse

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "include/vehicle/display_geometry.hpp"
MASTER = ROOT / "include/vehicle/neutral_body.hpp"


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


def preview_patch_calls(body):
    """Drop the visitor's first (component) argument with balanced parentheses."""
    result = []
    cursor = 0
    for match in re.finditer(r'\bvisit\(', body):
        result.append(body[cursor:match.start()])
        start = match.end()
        depth = 0
        quoted = False
        for i in range(start, len(body)):
            char = body[i]
            if char == '"':
                quoted = not quoted
            elif not quoted:
                if char == '(':
                    depth += 1
                elif char == ')':
                    depth -= 1
                elif char == ',' and depth == 0:
                    break
        else:
            raise ValueError('missing component argument')
        result.append('patch(result,')
        cursor = i + 1
    result.append(body[cursor:])
    return ''.join(result)


def export(target=None):
    header, master = HEADER.read_text(encoding="utf-8"), MASTER.read_text(encoding="utf-8")
    js = "const pi=Math.PI,clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),copySign=(a,b)=>Math.abs(a)*(b<0?-1:1),point=(x,y,z)=>({x,y,z});\n"
    for name in ('neutralWheelY', 'sedanArchRadius'):
        value = re.search(rf"{name}\s*=\s*([\d.]+)", header).group(1)
        js += f"const {name}={value};\n"
    for name, args in (("sedanWidth", "x"), ("sedanDeck", "x"), ("sedanArchBottom", "x"), ("sedanRoof", "x"), ("sedanRoofPatch", "u,v"), ("sedanBodySurface", "x,t"), ("sedanWindshield", "u,v"), ("sedanBacklight", "u,v"), ("sedanSideWindow", "u,v,door,side")):
        start = header.index("{", header.index(name + "("))
        js += f"function {name}({args}){{{translate(balanced(header,start))}}}\n"
    body = balanced(master, master.index("{", master.index("void visitNeutralBodyPatches")))
    # Discard component labels only; retain the shared callback expressions.
    body = preview_patch_calls(body)
    body = re.sub(r'return Point\{([^{}]+)\};', r'return Vec{\1};', body)
    body = "Shell result;" + body + "return result;"
    js += "function sourceShell(){" + translate(body) + "}\n"
    template = (ROOT / "tools/design-review/scene-preview-template.html").read_text(encoding="utf-8")
    digest = hashlib.sha256((header + master).encode()).hexdigest()
    output = template.replace("/* SOURCE_GEOMETRY */", js).replace("SOURCE_SHA256", digest)
    target = target or ROOT / "tools/design-review/scene-upgrade.html"
    target.write_text("\n".join(line.rstrip() for line in output.splitlines()) + "\n", encoding="utf-8")
    print(f"Wrote {target}; C++ source SHA256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    export(parser.parse_args().output)
