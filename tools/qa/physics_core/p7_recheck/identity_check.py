#!/usr/bin/env python3
"""Read-only identity and evidence-digest check for PHYS-CORE-1218 P1–P6.

Does not write into predecessor worktrees. Exits 2 when a commit, parent,
product tree, or remote branch is not the claimed delivery. Digest gaps are
recorded and do not by themselves hide a matching commit.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

BASELINE = "3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a"
P7 = Path("/data1/physics-audit/P7")
PREDECESSORS = [
    {
        "id": "P1",
        "issue": 398,
        "commit": "8284c8f6658a130d77ef9c7ec6e566414c970087",
        "branch": "physics-audit/p1-lateral-stability",
        "worktree": "/data1/physics-audit/P1",
        "tree": "0b08909e0fc4b16e714a27b5e80c0ec2e429c0c2",
        "qa": "tools/qa/physics_core/p1_lateral_stability",
    },
    {
        "id": "P2",
        "issue": 399,
        "commit": "f9ef614769fc6474027fec0f34ca72579c3e4502",
        "branch": "physics-audit/p2-combined-grip",
        "worktree": "/data1/physics-audit/P2",
        "tree": "963b4d3a74223d82afbdc7231c7fba7121ddae89",
        "qa": "tools/qa/physics_core/p2_combined_grip",
    },
    {
        "id": "P3",
        "issue": 400,
        "commit": "8ade96f68016d16ca7beaa9f367548e278192a83",
        "branch": "physics-audit/p3-aero-admission",
        "worktree": "/data1/physics-audit/P3",
        "tree": "cf1428a0b7a62f619f7b1378b465b228bf4b9fbd",
        "qa": "tools/qa/physics_core/p3_aero_admission",
    },
    {
        "id": "P4",
        "issue": 401,
        "commit": "4b78de3af8e2532e987434293f5a28e647fe9021",
        "branch": "physics-audit/p4-geometry",
        "worktree": "/data1/physics-audit/P4",
        "tree": "2a1be29820aac1f2a8915828014b3146450cff41",
        "qa": "tools/qa/physics_core/p4_geometry",
    },
    {
        "id": "P5",
        "issue": 402,
        "commit": "d57bb8948ff36585215d382a277b7a6c667153da",
        "branch": "physics-audit/p5-trajectory",
        "worktree": "/data1/physics-audit/P5",
        "tree": "979521a4954facd90ffd553163fe09b7c4465073",
        "qa": "tools/qa/physics_core/p5_trajectory",
    },
    {
        "id": "P6",
        "issue": 403,
        "commit": "48900f0652f809ce135c0014846dfebefce9f22d",
        "branch": "physics-audit/p6-power-balance",
        "worktree": "/data1/physics-audit/P6",
        "tree": "22e56ff533aa46348699d28c12446f1bb5797aaa",
        "qa": "tools/qa/physics_core/p6_power_balance",
    },
]

PRODUCT_PATHS = [
    "src/lateral.cpp",
    "src/extended.cpp",
    "src/simulation.cpp",
    "src/tire.cpp",
    "src/prototype_aero.cpp",
    "src/component_vehicle.cpp",
    "include/vehicle/lateral.hpp",
    "include/vehicle/extended.hpp",
    "include/vehicle/simulation.hpp",
    "include/vehicle/prototype_aero.hpp",
]


def git(repo: str, *args: str) -> str:
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sum_file(path: Path) -> list[tuple[str, str]]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            rows.append((parts[0], " ".join(parts[1:])))
    return rows


def check_sums(root: Path, relative_sum: str) -> list[dict]:
    sum_path = root / relative_sum
    results = []
    if not sum_path.is_file():
        return [{"file": relative_sum, "status": "missing"}]
    for digest, name in parse_sum_file(sum_path):
        candidate = (sum_path.parent / name).resolve() if not name.startswith("/") else Path(name)
        if not candidate.is_file():
            repo_copy = sum_path.parent / Path(name).name
            candidate = repo_copy if repo_copy.is_file() else candidate
        if not candidate.is_file():
            results.append({"file": name, "expected": digest, "status": "missing"})
            continue
        actual = sha256_file(candidate)
        results.append({
            "file": str(candidate),
            "expected": digest,
            "actual": actual,
            "status": "match" if actual == digest else "mismatch",
        })
    return results


def gh_status(issue: int) -> dict:
    env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
    try:
        raw = subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/leopold1989/indigit-cat/issues/{issue}/comments",
                "--jq",
                ".[-1] | {id, created: .created_at, head: .body[0:240]}",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=30,
        )
        return {"status": "read", "latest": json.loads(raw)}
    except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as failure:
        return {"status": "unavailable", "detail": str(failure)}


def main() -> int:
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/data1/physics-audit/P7-evidence/identity.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    blockers = []
    digest_gaps = []
    report = {
        "baseline": BASELINE,
        "scientific_validation": "unvalidated",
        "study_identity": "not an RD72 study",
        "host": {
            "system": platform.platform(),
            "python": platform.python_version(),
        },
        "toolchain": {},
        "p7": {},
        "predecessors": [],
        "product_identity": {},
        "differences": [],
    }
    for tool in ("g++", "cmake", "ninja"):
        try:
            report["toolchain"][tool] = subprocess.check_output([tool, "--version"], text=True).splitlines()[0]
        except (subprocess.SubprocessError, OSError) as failure:
            report["toolchain"][tool] = f"unavailable: {failure}"
            blockers.append(f"toolchain {tool}")

    head = git(str(P7), "rev-parse", "HEAD")
    report["p7"] = {
        "worktree": str(P7),
        "branch": git(str(P7), "rev-parse", "--abbrev-ref", "HEAD"),
        "head": head,
        "parent": git(str(P7), "rev-parse", "HEAD^@").split(),
        "tree": git(str(P7), "rev-parse", "HEAD^{tree}"),
        "baseline_is_ancestor": subprocess.call(
            ["git", "-C", str(P7), "merge-base", "--is-ancestor", BASELINE, "HEAD"]
        )
        == 0,
    }
    dirty = [line for line in git(str(P7), "status", "--porcelain", "-uall").splitlines() if line]
    outside = []
    for line in dirty:
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if not path.startswith("tools/qa/physics_core/p7_recheck/"):
            outside.append(line)
    report["p7"]["dirty_outside_scope"] = outside
    if outside:
        blockers.append("P7 worktree has changes outside tools/qa/physics_core/p7_recheck/")
    if not report["p7"]["baseline_is_ancestor"]:
        blockers.append("baseline is not an ancestor of P7 HEAD")

    baseline_src = git(str(P7), "rev-parse", f"{BASELINE}:src")
    baseline_include = git(str(P7), "rev-parse", f"{BASELINE}:include")
    product = {"baseline_src": baseline_src, "baseline_include": baseline_include, "commits": []}
    remotes = {}
    try:
        env = {key: value for key, value in os.environ.items() if "proxy" not in key.lower()}
        listed = subprocess.check_output(
            ["git", "-C", str(P7), "ls-remote", "--heads", "origin"],
            text=True,
            env=env,
            timeout=40,
        )
        for line in listed.splitlines():
            sha, ref = line.split()
            remotes[ref] = sha
        report["remote_read"] = "ok"
    except (subprocess.SubprocessError, OSError) as failure:
        report["remote_read"] = str(failure)
        blockers.append("could not read origin heads")

    for item in PREDECESSORS:
        repo = item["worktree"]
        actual_head = git(repo, "rev-parse", "HEAD")
        parent = git(repo, "rev-parse", f"{actual_head}^")
        tree = git(repo, "rev-parse", f"{actual_head}^{{tree}}")
        branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
        src = git(repo, "rev-parse", f"{actual_head}:src")
        include = git(repo, "rev-parse", f"{actual_head}:include")
        names = git(repo, "diff", "--name-only", BASELINE, actual_head).splitlines()
        outside_qa = [name for name in names if not name.startswith(item["qa"] + "/")]
        clean = git(repo, "status", "--porcelain")
        remote_ref = f"refs/heads/{item['branch']}"
        remote_sha = remotes.get(remote_ref)
        merged_into_p7 = (
            subprocess.call(["git", "-C", str(P7), "merge-base", "--is-ancestor", actual_head, "HEAD"]) == 0
        )
        file_ids = {
            path: git(repo, "rev-parse", f"{actual_head}:{path}")
            for path in PRODUCT_PATHS
        }
        baseline_ids = {path: git(str(P7), "rev-parse", f"{BASELINE}:{path}") for path in PRODUCT_PATHS}
        product_mismatch = [path for path in PRODUCT_PATHS if file_ids[path] != baseline_ids[path]]
        entry = {
            "id": item["id"],
            "issue": item["issue"],
            "branch": branch,
            "branch_expected": item["branch"],
            "worktree": repo,
            "commit": actual_head,
            "commit_expected": item["commit"],
            "parent": parent,
            "tree": tree,
            "tree_expected": item["tree"],
            "src_tree": src,
            "include_tree": include,
            "clean": clean == "",
            "diff_files": names,
            "diff_outside_qa": outside_qa,
            "remote": remote_sha,
            "merged_into_p7": merged_into_p7,
            "product_blobs_match_baseline": product_mismatch == [],
            "github_latest_comment": gh_status(item["issue"]),
        }
        if item["id"] == "P1":
            entry["digests"] = check_sums(Path(repo), item["qa"] + "/results/SHA256SUMS")
        elif item["id"] == "P2":
            entry["digests"] = check_sums(Path(repo), item["qa"] + "/results/sha256.txt")
        elif item["id"] == "P3":
            entry["digests"] = check_sums(Path(repo), item["qa"] + "/results/compact.json.sha256")
        elif item["id"] == "P4":
            results = Path(repo) / item["qa"] / "results.txt"
            expected = "93b25e85d77144d1ff1553e733bd2e90315a1e1dbbc325a15c44a03b9294ccff"
            actual = sha256_file(results) if results.is_file() else None
            entry["digests"] = [{
                "file": str(results),
                "expected": expected,
                "actual": actual,
                "status": "match" if actual == expected else "mismatch" if actual else "missing",
            }]
        elif item["id"] == "P5":
            entry["digests"] = check_sums(Path(repo), item["qa"] + "/results/SHA256SUMS")
        elif item["id"] == "P6":
            summary = Path(repo) / item["qa"] / "results" / "summary.json"
            recorded = None
            if summary.is_file():
                recorded = json.loads(summary.read_text()).get("observation_sha256")
            observation = Path("/data1/physics-audit/P6-evidence/observations/p6_observations.json")
            actual = sha256_file(observation) if observation.is_file() else None
            entry["digests"] = [{
                "file": str(observation),
                "expected": recorded,
                "actual": actual,
                "status": "match" if actual and actual == recorded else "missing" if actual is None else "mismatch",
                "note": "observation blob is outside the commit; summary.json records the digest",
            }]
        for digest in entry["digests"]:
            if digest["status"] != "match":
                digest_gaps.append(f"{item['id']} {digest['file']} {digest['status']}")
        checks = {
            "commit": actual_head == item["commit"],
            "parent": parent == BASELINE,
            "tree": tree == item["tree"],
            "branch": branch == item["branch"],
            "clean": clean == "",
            "src": src == baseline_src,
            "include": include == baseline_include,
            "diff_scope": outside_qa == [],
            "remote": remote_sha == item["commit"],
            "not_merged_into_p7": not merged_into_p7,
            "product_blobs": product_mismatch == [],
        }
        entry["checks"] = checks
        for name, ok in checks.items():
            if not ok:
                blockers.append(f"{item['id']} {name}")
        product["commits"].append({
            "id": item["id"],
            "src": src,
            "include": include,
            "match": src == baseline_src and include == baseline_include,
        })
        report["predecessors"].append(entry)

    report["product_identity"] = product
    report["product_identity"]["single_solver_tree"] = all(row["match"] for row in product["commits"])
    report["differences"] = [
        "Each predecessor commit has the baseline as its only parent.",
        "src and include tree ids match the baseline, so the product solvers and headers are the same blobs.",
        "The commits differ only by their own tools/qa/physics_core directory.",
        "This recheck runs on one Linux host. No second operating system or compiler was executed.",
        "CMAKE_BUILD_TYPE is left unset, matching the predecessor probe builds.",
        "Floating-point format of the rerun is binary64. Python's float is also binary64; that is not a second-precision check.",
        "Inputs are not shared. P1's counterexample overrides mass, axle distances, and cornering stiffness. P2–P6 extended cases use assumedExtendedDemo and then different speed, steer, throttle, drag, and road values. P3 uses a prototype aero fixture. P4's component control is a separate mathematical fixture.",
        "Solver entries differ: lateral::advance, ExtendedExperiment, tire::evaluate, admitPrototypeAero, assumedExtendedDemo, and ComponentVehicle.",
    ]
    report["digest_gaps"] = digest_gaps
    report["blockers"] = blockers
    report["ready"] = blockers == []
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(f"identity ready={report['ready']} blockers={len(blockers)} digest_gaps={len(digest_gaps)}")
    for blocker in blockers:
        print("BLOCK", blocker)
    for gap in digest_gaps:
        print("DIGEST", gap)
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    sys.exit(main())
