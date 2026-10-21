"""Generate the platform lock from an actual pip resolution report (local admin)."""

import argparse
import hashlib
import json
import importlib.metadata
from pathlib import Path


class RuntimeIdentityError(Exception):
    def __init__(self, package: str):
        self.package = package
        super().__init__(f"installed identity differs: {package}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    packages = []
    for item in report["install"]:
        meta = item["metadata"]
        download = item["download_info"]
        packages.append({
            "name": meta["name"], "version": meta["version"],
            "url": download["url"],
            "sha256": download["archive_info"]["hashes"]["sha256"],
            "license": meta.get("license_expression") or meta.get("license")
            or [s for s in meta.get("classifier", []) if s.startswith("License ::")],
        })
        if args.installed:
            dist = importlib.metadata.distribution(meta["name"])
            if dist.version != meta["version"]:
                raise RuntimeIdentityError(meta["name"])
            packages[-1]["license"] = dist.metadata.get("License-Expression") or dist.metadata.get("License") or packages[-1]["license"]
            packages[-1]["licenseFiles"] = [
                {"file": str(entry), "sha256": hashlib.sha256(dist.locate_file(entry).read_bytes()).hexdigest()}
                for entry in dist.files or [] if ("license" in str(entry).lower() or "copying" in str(entry).lower())
                and dist.locate_file(entry).is_file()]
    packages.sort(key=lambda p: p["name"].lower())
    root = Path(__file__).parent
    lock = "# Windows x64 / Python 3.12.6; generated from pip --report\n"
    lock += "".join(f'{p["name"]}=={p["version"]} --hash=sha256:{p["sha256"]}\n' for p in packages)
    (root / "requirements-win-cp312.lock").write_bytes(lock.encode("ascii"))
    (root / "runtime-packages.json").write_text(json.dumps({
        "python": "3.12.6", "platform": "win_amd64", "packages": packages,
        "lockSha256": hashlib.sha256(lock.encode()).hexdigest(),
    }, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
