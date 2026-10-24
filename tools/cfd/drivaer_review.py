"""Connect EVD-032's admitted files to the existing offline review tools."""

import argparse
import hashlib
import html
import json
from pathlib import Path
import sys

from tools.cfd import dataset_extract, mean_flow, smoke_preview


def build_review(input_dir: Path, output_dir: Path) -> Path:
    """Use pinned adapters; publish the index only after all packages complete.

    A failed run may retain its newly owned partial directory for diagnosis.
    Existing output directories are never modified. This is not an AeroMap or
    a scientific-validation admission path.
    """
    if output_dir.exists():
        raise FileExistsError(f"review output already exists: {output_dir}")
    registry_path = Path(dataset_extract.__file__).with_name("dataset_registry.json")
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    sources = [source for source in registry["sources"] if source["dataset"] == "lboro"]
    output_dir.mkdir()
    rows: list[str] = []
    receipts: list[dict[str, str]] = []
    columns = ["PIV Plane", "Drag Force (N)", "Lift Force (N)", "Side Force (N)",
               "Pitching Moment (Nm)", "Yawing Moment (Nm)", "Rolling Moment (Nm)"]
    for source in sources:
        body = source["case_id"]
        metadata = dict(source, schema="cfd-source-1", configuration_id=None,
                        provenance="measured", source_frame_description=None,
                        source_frame_reference=None)
        metadata_path = output_dir / f"{body}-source.json"
        with metadata_path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(metadata, stream, ensure_ascii=False, allow_nan=False, indent=2)
        package = dataset_extract.extract("lboro", input_dir / f"{body}_Force.csv", metadata_path)
        dataset_extract.write_package_exclusive(package, output_dir / body)
        receipts.append({"name": f"{body}_Force.csv", "sha256": package["input_hashes"]["coefficients"]})
        for observation in package["observations"]:
            values = observation["values"]
            cells = "".join(f"<td>{html.escape(str(values[key]))}</td>" for key in columns)
            rows.append(f"<tr><th scope='row'>{html.escape(body)}</th>{cells}</tr>")
    flow = mean_flow.extract(input_dir / "FASTBACK_Y=0_FlowField_Mean.dat", output_dir / "flow")
    smoke_preview.bundle(flow, output_dir / "flow.html")
    receipts.append({"name": "FASTBACK_Y=0_FlowField_Mean.dat", "sha256": mean_flow.SOURCE["sha256"]})
    header = "".join(f"<th scope='col'>{html.escape(name)}</th>" for name in ["形态", *columns])
    links = " · ".join(f"<a href='{source['case_id']}/sample.json'>{source['case_id']} 完整来源/20列</a>" for source in sources)
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DrivAer 实测基准 · EVD-032</title>
<style>:root{{color-scheme:dark;font:16px/1.7 'Segoe UI','Microsoft YaHei UI',sans-serif;background:#111923;color:#edf3fa}}
*{{box-sizing:border-box}}body{{max-width:1280px;margin:auto;padding:24px}}h1{{font-size:32px;line-height:1.3}}h2{{font-size:24px}}
a{{color:#73e0c3;display:inline-block;min-height:44px;padding:8px 0;overflow-wrap:anywhere}}a:focus-visible{{outline:3px solid #ffc37c;outline-offset:3px}}
.notice{{background:#3b3020;padding:24px;border-radius:8px}}.table{{overflow-x:auto;background:#1c2937;padding:16px;border-radius:8px}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:14px}}th,td{{padding:12px;text-align:left;border-bottom:1px solid #6e8093;white-space:nowrap}}
caption{{text-align:left;padding-bottom:16px;color:#bbc9d8}}code{{overflow-wrap:anywhere}}section{{margin:32px 0}}li{{margin:8px 0}}</style></head><body>
<header><p>数字汽车 / 实测资料独立查看</p><h1>DrivAer 风洞基准</h1><p>EVD-032 · measured 来源 · scientificState=unvalidated · map_eligible=false · 未经独立复核</p></header>
<div class="notice"><strong>仅限源 DrivAer 几何的非商业研究，不参与当前车辆求解。</strong>
<p>25%缩比、40 m/s、固定地面、零偏航附近；不能验证原创车壳或 BMW/Tesla。源码已有登记的三份力CSV和一个二维切面已逐字节核对，其他101份文件本次没有接入。</p></div>
<section><h2>二维实测平均尾流</h2><p>FASTBACK，源坐标 X/Z，Y=0。保留 -9999 无效掩码、有效零速与逆流；没有第三速度分量，不合成瞬态湍流，不积分车辆力。</p>
<a href="flow.html">打开实测二维烟流查看器 →</a><p>使用已有 REQ-032 查看器；可暂停、重置、慢放和查看缺测遮罩。短烟丝是平均场中的数值示踪，不是实测瞬时录像。</p></section>
<section><h2>三种形态的平均载荷</h2><p>每种8个测量截面记录，共24行；不是速度/偏航/离地高度地图。按原字段保留，未转换为车体CG六分量，也未用DAT精度覆盖CSV。</p>
<p>{links}</p><div class="table" tabindex="0" role="region" aria-label="原始平均载荷表"><table><caption>载荷：N；力矩：N·m；源坐标及参考点尚未认证为项目车体CG。宽表可横向滚动。</caption><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div></section>
<section><h2>未接入的内容</h2><ul><li>压力Cp测点缺三角拓扑、法向和面积，不导入为车壳压力面。</li><li>Pressure/FlowField/Force 彼此不同时相关；CSV和DAT不能作为独立标定/验证集。</li><li>FASTSim与其他本次被否决资料不填充基线参数。</li></ul></section>
<section><h2>来源、许可与复现</h2><p>Varney / Passmore / Wittmeier / Kuthada；Loughborough University；DOI 10.17028/rd.lboro.12881213.v1；发布文件24605960；CC-BY-NC-4.0。</p>
<p>许可原文：<a href="https://creativecommons.org/licenses/by-nc/4.0/">CC BY-NC 4.0</a>。本地修改：严格解析、单位字段保留与掩码安全可视化。原始数据及本报告仅保留本地，不进入开源/教育版发行包；再分发与商业使用须另审许可。</p>
<a href="integration.json">查看本次输入哈希与接入范围</a><p>此页面不证明完整105文件或完整ZIP已在本机重新验证；不改变冻结科学验收状态。</p></section></body></html>"""
    index = output_dir / "index.html"
    receipt = {"schema": "drivaer-local-review-1", "evidence": "EVD-032", "inputs": receipts,
               "scientificState": "unvalidated", "map_eligible": False,
               "independentReview": "not_independently_reviewed", "license": "CC-BY-NC-4.0",
               "use": "local noncommercial DrivAer geometry reference only",
               "index_sha256": hashlib.sha256(page.encode("utf-8")).hexdigest()}
    with (output_dir / "integration.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, ensure_ascii=False, allow_nan=False, indent=2)
    with index.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(page)
    marker = (receipt["index_sha256"] + "\n").encode("ascii")
    temporary_marker = output_dir / "COMPLETE.tmp"
    with temporary_marker.open("xb") as stream:
        if stream.write(marker) != len(marker):
            raise OSError("short write of COMPLETE.tmp")
    if temporary_marker.read_bytes() != marker:
        raise OSError("COMPLETE.tmp readback mismatch")
    temporary_marker.rename(output_dir / "COMPLETE")
    return index


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        index = build_review(args.input_dir, args.output_dir)
    except (OSError, ValueError) as error:
        print(f"drivaer-review: {error}", file=sys.stderr)
        return 2
    print(index)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
