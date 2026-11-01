import {NativeError, object, text} from '../native-client.ts';
import type {NativeRun} from '../native-client.ts';
import {element, reading, readingNode, selectedSample} from './telemetry.ts';
import {RESET_UNAVAILABLE} from './run-controls.ts';

export type QtRow = {readonly id:string;readonly label:string;readonly qtSource:string;readonly kind:string;readonly binding:string;readonly unit:string;readonly reason:string};
export const QT_ROWS: readonly QtRow[] = [
  {
    "id": "QTP-0019",
    "label": "道路、空气和轴转速独立",
    "qtSource": "src/desktop.cpp:874",
    "kind": "capability",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0023",
    "label": "冻结配置",
    "qtSource": "src/desktop.cpp:894",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0024",
    "label": "本地 DrivAer 资料",
    "qtSource": "src/desktop.cpp:898",
    "kind": "local",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0032",
    "label": "能力边界",
    "qtSource": "src/desktop.cpp:1005",
    "kind": "capability",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0033",
    "label": "显示说明",
    "qtSource": "src/desktop.cpp:1012",
    "kind": "presentation",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0034",
    "label": "温度颜色刻度",
    "qtSource": "src/desktop.cpp:1019",
    "kind": "presentation",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0037",
    "label": "配置草稿",
    "qtSource": "src/desktop.cpp:1045",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0040",
    "label": "参数搜索",
    "qtSource": "src/desktop.cpp:1068",
    "kind": "presentation",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0081",
    "label": "双车支持边界",
    "qtSource": "src/desktop.cpp:1184",
    "kind": "capability",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0088",
    "label": "参数来源账本",
    "qtSource": "src/desktop.cpp:1250",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0111",
    "label": "求解设置和模型身份",
    "qtSource": "src/desktop.cpp:1305",
    "kind": "identity",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0112",
    "label": "QStringLiteral(\"%1 km/h\").arg(state.speedMps * 3.6, 0, 'f', 1)",
    "qtSource": "src/desktop.cpp:1320",
    "kind": "reading",
    "binding": "motion.speedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0113",
    "label": "QStringLiteral(\"%1 s\").arg(state.timeS, 0, 'f', 3)",
    "qtSource": "src/desktop.cpp:1321",
    "kind": "reading",
    "binding": "motion.timeS",
    "unit": "s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0114",
    "label": "QStringLiteral(\"%1 m\").arg(state.positionM, 0, 'f', 1)",
    "qtSource": "src/desktop.cpp:1322",
    "kind": "reading",
    "binding": "motion.positionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0115",
    "label": "仪表标题",
    "qtSource": "src/desktop.cpp:1341",
    "kind": "presentation",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0135",
    "label": "生命周期和诊断",
    "qtSource": "src/desktop.cpp:1438",
    "kind": "status",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0158",
    "label": "局部压力",
    "qtSource": "src/desktop.cpp:1662",
    "kind": "local",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0159",
    "label": "力分解",
    "qtSource": "src/desktop.cpp:1679",
    "kind": "forces",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0160",
    "label": "坐标和作用点说明",
    "qtSource": "src/desktop.cpp:1683",
    "kind": "forces",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0161",
    "label": "图表时间窗",
    "qtSource": "src/desktop.cpp:1692",
    "kind": "chart",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0165",
    "label": "速度通道",
    "qtSource": "src/desktop.cpp:1699",
    "kind": "chart",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0166",
    "label": "温度通道",
    "qtSource": "src/desktop.cpp:1700",
    "kind": "chart",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0168",
    "label": "导出状态",
    "qtSource": "src/desktop.cpp:1727",
    "kind": "export",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0192",
    "label": "provenanceLedger: 基础质量 mass",
    "qtSource": "src/desktop.cpp:5093",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0193",
    "label": "provenanceLedger: 轮半径",
    "qtSource": "src/desktop.cpp:5094",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0194",
    "label": "provenanceLedger: 阻力面积 CdA",
    "qtSource": "src/desktop.cpp:5095",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0195",
    "label": "provenanceLedger: 滚阻系数",
    "qtSource": "src/desktop.cpp:5096",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0196",
    "label": "provenanceLedger: 附着系数",
    "qtSource": "src/desktop.cpp:5097",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0197",
    "label": "provenanceLedger: 初速",
    "qtSource": "src/desktop.cpp:5101",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0198",
    "label": "provenanceLedger: 时长",
    "qtSource": "src/desktop.cpp:5102",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0199",
    "label": "provenanceLedger: 公共步长",
    "qtSource": "src/desktop.cpp:5103",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0200",
    "label": "provenanceLedger: 油门",
    "qtSource": "src/desktop.cpp:5104",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0201",
    "label": "provenanceLedger: 制动",
    "qtSource": "src/desktop.cpp:5105",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0202",
    "label": "provenanceLedger: 顺风 +t（道路切向空气速度）",
    "qtSource": "src/desktop.cpp:5106",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0203",
    "label": "provenanceLedger: 恒坡 rise/run",
    "qtSource": "src/desktop.cpp:5107",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0204",
    "label": "provenanceLedger: 载荷",
    "qtSource": "src/desktop.cpp:5110",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0205",
    "label": "provenanceLedger: 总质量",
    "qtSource": "src/desktop.cpp:5111",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0206",
    "label": "provenanceLedger: 环境温度",
    "qtSource": "src/desktop.cpp:5112",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0207",
    "label": "provenanceLedger: 路温",
    "qtSource": "src/desktop.cpp:5113",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0208",
    "label": "provenanceLedger: 海拔",
    "qtSource": "src/desktop.cpp:5114",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0209",
    "label": "provenanceLedger: 胎压",
    "qtSource": "src/desktop.cpp:5115",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0210",
    "label": "provenanceLedger: 附件功率",
    "qtSource": "src/desktop.cpp:5116",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0211",
    "label": "provenanceLedger: 附加阻力面积",
    "qtSource": "src/desktop.cpp:5117",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0212",
    "label": "provenanceLedger: 引擎初温（仅燃油模型使用）",
    "qtSource": "src/desktop.cpp:5118",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0213",
    "label": "provenanceLedger: 轮胎初温",
    "qtSource": "src/desktop.cpp:5119",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0214",
    "label": "provenanceLedger: 轮胎热容量（每轴）",
    "qtSource": "src/desktop.cpp:5120",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0215",
    "label": "provenanceLedger: 引擎热容量（仅燃油模型使用）",
    "qtSource": "src/desktop.cpp:5121",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0216",
    "label": "provenanceLedger: 轮转动惯量（每轴）",
    "qtSource": "src/desktop.cpp:5122",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0217",
    "label": "provenanceLedger: 轮胎纵向刚度（每轴）",
    "qtSource": "src/desktop.cpp:5123",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0218",
    "label": "provenanceLedger: 轴距",
    "qtSource": "src/desktop.cpp:5124",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0219",
    "label": "provenanceLedger: 质心高度",
    "qtSource": "src/desktop.cpp:5125",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0220",
    "label": "provenanceLedger: 前静载比例",
    "qtSource": "src/desktop.cpp:5126",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0221",
    "label": "provenanceLedger: 前轮距",
    "qtSource": "src/desktop.cpp:5127",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0222",
    "label": "provenanceLedger: 后轮距",
    "qtSource": "src/desktop.cpp:5128",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0223",
    "label": "provenanceLedger: 前侧倾刚度比例",
    "qtSource": "src/desktop.cpp:5129",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0224",
    "label": "provenanceLedger: 前驱扭矩比例",
    "qtSource": "src/desktop.cpp:5130",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0225",
    "label": "provenanceLedger: 前轮转角 +左",
    "qtSource": "src/desktop.cpp:5131",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0226",
    "label": "provenanceLedger: 侧风 +Y",
    "qtSource": "src/desktop.cpp:5132",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0227",
    "label": "provenanceLedger: 侧风阻力面积",
    "qtSource": "src/desktop.cpp:5133",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0228",
    "label": "provenanceLedger: 横摆惯量",
    "qtSource": "src/desktop.cpp:5134",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0229",
    "label": "provenanceLedger: 前侧偏刚度",
    "qtSource": "src/desktop.cpp:5135",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0230",
    "label": "provenanceLedger: 后侧偏刚度",
    "qtSource": "src/desktop.cpp:5136",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0231",
    "label": "provenanceLedger: EV 扭矩包络上限",
    "qtSource": "src/desktop.cpp:5142",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0232",
    "label": "provenanceLedger: EV 功率包络上限",
    "qtSource": "src/desktop.cpp:5143",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0233",
    "label": "provenanceLedger: ICE 扭矩表最大值（调制前）",
    "qtSource": "src/desktop.cpp:5145",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "冻结参数及其来源未由 NativeRun 导出；等待服务真实配置读回。"
  },
  {
    "id": "QTP-0234",
    "label": "state.roadGrade",
    "qtSource": "src/desktop.cpp:5360",
    "kind": "reading",
    "binding": "motion.roadGrade",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0235",
    "label": "state.speedMps",
    "qtSource": "src/desktop.cpp:5369",
    "kind": "reading",
    "binding": "motion.speedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0236",
    "label": "state.timeS",
    "qtSource": "src/desktop.cpp:5370",
    "kind": "reading",
    "binding": "motion.timeS",
    "unit": "s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0237",
    "label": "state.positionM",
    "qtSource": "src/desktop.cpp:5371",
    "kind": "reading",
    "binding": "motion.positionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0238",
    "label": "state.driveForceN",
    "qtSource": "src/desktop.cpp:5373",
    "kind": "reading",
    "binding": "quantity.driveForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0239",
    "label": "state.aeroForceN",
    "qtSource": "src/desktop.cpp:5374",
    "kind": "reading",
    "binding": "quantity.aeroLongitudinalForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0240",
    "label": "state.brakeForceN",
    "qtSource": "src/desktop.cpp:5375",
    "kind": "reading",
    "binding": "quantity.brakeForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0241",
    "label": "state.rollingForceN",
    "qtSource": "src/desktop.cpp:5376",
    "kind": "reading",
    "binding": "quantity.rollingForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0242",
    "label": "state.gravityForceN",
    "qtSource": "src/desktop.cpp:5377",
    "kind": "reading",
    "binding": "quantity.gravityWorldZForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0243",
    "label": "state.normalForceN",
    "qtSource": "src/desktop.cpp:5378",
    "kind": "reading",
    "binding": "quantity.normalForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0244",
    "label": "state.accelerationMps2",
    "qtSource": "src/desktop.cpp:5379",
    "kind": "reading",
    "binding": "motion.accelerationMps2",
    "unit": "m/s²",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0245",
    "label": "state.shaftSpeedRadS",
    "qtSource": "src/desktop.cpp:5383",
    "kind": "reading",
    "binding": "quantity.shaftSpeedRadS",
    "unit": "rad/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0246",
    "label": "state.shaftTorqueNm",
    "qtSource": "src/desktop.cpp:5384",
    "kind": "reading",
    "binding": "motion.shaftTorqueNm",
    "unit": "N*m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0247",
    "label": "state.mechanicalPowerW",
    "qtSource": "src/desktop.cpp:5385",
    "kind": "reading",
    "binding": "motion.mechanicalPowerW",
    "unit": "W",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0248",
    "label": "state.kineticEnergyJ",
    "qtSource": "src/desktop.cpp:5386",
    "kind": "reading",
    "binding": "quantity.kineticEnergyJ",
    "unit": "J",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0249",
    "label": "state.energyResidualJ",
    "qtSource": "src/desktop.cpp:5387",
    "kind": "reading",
    "binding": "motion.energyResidualJ",
    "unit": "J",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0250",
    "label": "e.pathRadiusM",
    "qtSource": "src/desktop.cpp:5390",
    "kind": "reading",
    "binding": "extended.pathRadiusM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0251",
    "label": "e.axles[0].longitudinalForceN",
    "qtSource": "src/desktop.cpp:5392",
    "kind": "reading",
    "binding": "quantity.frontContactForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0252",
    "label": "e.axles[1].longitudinalForceN",
    "qtSource": "src/desktop.cpp:5393",
    "kind": "reading",
    "binding": "quantity.rearContactForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0253",
    "label": "state.aeroForceN",
    "qtSource": "src/desktop.cpp:5394",
    "kind": "reading",
    "binding": "quantity.aeroLongitudinalForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0254",
    "label": "state.accelerationMps2",
    "qtSource": "src/desktop.cpp:5395",
    "kind": "reading",
    "binding": "motion.accelerationMps2",
    "unit": "m/s²",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0255",
    "label": "e.axles[0].slipRatio",
    "qtSource": "src/desktop.cpp:5396",
    "kind": "reading",
    "binding": "extended.axles.0.slipRatio",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0256",
    "label": "e.axles[1].slipRatio",
    "qtSource": "src/desktop.cpp:5397",
    "kind": "reading",
    "binding": "extended.axles.1.slipRatio",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0257",
    "label": "前 / 后轴滑移功率（原生独立值；Qt 合计未重算）",
    "qtSource": "src/desktop.cpp:5398",
    "kind": "reading",
    "binding": "extended.axles.0.slipPowerW",
    "unit": "W",
    "reason": "Qt 合计前后轴 slipPowerW；本模块分别显示原生各轴值，不重算合计。"
  },
  {
    "id": "QTP-0258",
    "label": "e.relativeAirSpeedMps",
    "qtSource": "src/desktop.cpp:5399",
    "kind": "reading",
    "binding": "extended.relativeAirSpeedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0259",
    "label": "e.yawRateRadS",
    "qtSource": "src/desktop.cpp:5400",
    "kind": "reading",
    "binding": "extended.yawRateRadS",
    "unit": "rad/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0260",
    "label": "e.lateralAccelerationMps2",
    "qtSource": "src/desktop.cpp:5401",
    "kind": "reading",
    "binding": "extended.lateralAccelerationMps2",
    "unit": "m/s²",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0261",
    "label": "e.engineTemperatureK",
    "qtSource": "src/desktop.cpp:5407",
    "kind": "reading",
    "binding": "quantity.engineTemperatureK",
    "unit": "K",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0262",
    "label": "e.gear",
    "qtSource": "src/desktop.cpp:5408",
    "kind": "reading",
    "binding": "quantity.gearIndex",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0263",
    "label": "e.shiftPhase",
    "qtSource": "src/desktop.cpp:5409",
    "kind": "reading",
    "binding": "extended.shiftPhase",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0264",
    "label": "e.boostFraction",
    "qtSource": "src/desktop.cpp:5410",
    "kind": "reading",
    "binding": "quantity.boostFraction",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0265",
    "label": "e.engineTorqueFactor",
    "qtSource": "src/desktop.cpp:5411",
    "kind": "reading",
    "binding": "extended.engineTorqueFactor",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0266",
    "label": "e.engineHeatInputW",
    "qtSource": "src/desktop.cpp:5412",
    "kind": "reading",
    "binding": "extended.engineHeatInputW",
    "unit": "W",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0267",
    "label": "e.frontDriveTorqueFraction",
    "qtSource": "src/desktop.cpp:5416",
    "kind": "reading",
    "binding": "extended.frontDriveTorqueFraction",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0268",
    "label": "e.axles[0].tireTemperatureK",
    "qtSource": "src/desktop.cpp:5424",
    "kind": "reading",
    "binding": "quantity.frontTireTemperatureK",
    "unit": "K",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0269",
    "label": "e.axles[1].tireTemperatureK",
    "qtSource": "src/desktop.cpp:5425",
    "kind": "reading",
    "binding": "quantity.rearTireTemperatureK",
    "unit": "K",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0270",
    "label": "e.axles[0].effectiveFriction",
    "qtSource": "src/desktop.cpp:5426",
    "kind": "reading",
    "binding": "extended.axles.0.effectiveFriction",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0271",
    "label": "e.axles[1].effectiveFriction",
    "qtSource": "src/desktop.cpp:5427",
    "kind": "reading",
    "binding": "extended.axles.1.effectiveFriction",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0272",
    "label": "e.airDensityKgM3",
    "qtSource": "src/desktop.cpp:5428",
    "kind": "reading",
    "binding": "extended.airDensityKgM3",
    "unit": "kg/m³",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0273",
    "label": "e.sourcePowerW",
    "qtSource": "src/desktop.cpp:5429",
    "kind": "reading",
    "binding": "quantity.sourcePowerW",
    "unit": "W",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0274",
    "label": "e.mechanicalEnergyResidualJ",
    "qtSource": "src/desktop.cpp:5430",
    "kind": "reading",
    "binding": "quantity.mechanicalEnergyResidualJ",
    "unit": "J",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0275",
    "label": "e.thermalEnergyResidualJ",
    "qtSource": "src/desktop.cpp:5431",
    "kind": "reading",
    "binding": "quantity.thermalEnergyResidualJ",
    "unit": "J",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0276",
    "label": "v.consumedFuelKg",
    "qtSource": "src/desktop.cpp:5452",
    "kind": "reading",
    "binding": "quantity.fuelConsumedKg",
    "unit": "kg",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0277",
    "label": "v.remainingFuelKg",
    "qtSource": "src/desktop.cpp:5453",
    "kind": "reading",
    "binding": "quantity.fuelRemainingKg",
    "unit": "kg",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0278",
    "label": "v.initialFuelKg",
    "qtSource": "src/desktop.cpp:5454",
    "kind": "reading",
    "binding": "extended.fuel.initialFuelKg",
    "unit": "kg",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0279",
    "label": "v.endpoint.mechanical.shaftPowerW",
    "qtSource": "src/desktop.cpp:5455",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0280",
    "label": "v.endpoint.mechanical.rearPowerW",
    "qtSource": "src/desktop.cpp:5456",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0281",
    "label": "v.generation",
    "qtSource": "src/desktop.cpp:5457",
    "kind": "reading",
    "binding": "extended.fuel.generation",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0282",
    "label": "d.lastRecorded",
    "qtSource": "src/desktop.cpp:5458",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0283",
    "label": "d.recordedSamples",
    "qtSource": "src/desktop.cpp:5459",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0284",
    "label": "d.snapshot.axles[0].tireTemperatureK",
    "qtSource": "src/desktop.cpp:5471",
    "kind": "reading",
    "binding": "quantity.frontTireTemperatureK",
    "unit": "K",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0285",
    "label": "d.snapshot.axles[1].tireTemperatureK",
    "qtSource": "src/desktop.cpp:5472",
    "kind": "reading",
    "binding": "quantity.rearTireTemperatureK",
    "unit": "K",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0286",
    "label": "d.recordingFailed",
    "qtSource": "src/desktop.cpp:5475",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0287",
    "label": "statusText",
    "qtSource": "src/desktop.cpp:5499",
    "kind": "status",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0288",
    "label": "stateKind",
    "qtSource": "src/desktop.cpp:5500",
    "kind": "status",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0289",
    "label": "src/desktop.cpp:5501 speedKmh",
    "qtSource": "src/desktop.cpp:5501",
    "kind": "reading",
    "binding": "motion.speedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0290",
    "label": "src/desktop.cpp:5502 timeS",
    "qtSource": "src/desktop.cpp:5502",
    "kind": "reading",
    "binding": "motion.timeS",
    "unit": "s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0291",
    "label": "src/desktop.cpp:5503 distanceM",
    "qtSource": "src/desktop.cpp:5503",
    "kind": "reading",
    "binding": "motion.positionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0292",
    "label": "parametersEnabled",
    "qtSource": "src/desktop.cpp:5504",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0293",
    "label": "draftPending",
    "qtSource": "src/desktop.cpp:5505",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0294",
    "label": "draftText",
    "qtSource": "src/desktop.cpp:5506",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0295",
    "label": "diagnostic",
    "qtSource": "src/desktop.cpp:5507",
    "kind": "diagnostic",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0296",
    "label": "state.roadGrade",
    "qtSource": "src/desktop.cpp:5521",
    "kind": "reading",
    "binding": "motion.roadGrade",
    "unit": "1",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0297",
    "label": "state.roadAngleRad",
    "qtSource": "src/desktop.cpp:5522",
    "kind": "reading",
    "binding": "motion.roadAngleRad",
    "unit": "rad",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0298",
    "label": "state.gravityAlongRoadForceN",
    "qtSource": "src/desktop.cpp:5523",
    "kind": "reading",
    "binding": "quantity.gravityAlongRoadForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0299",
    "label": "state.gravityForceN",
    "qtSource": "src/desktop.cpp:5524",
    "kind": "reading",
    "binding": "quantity.gravityWorldZForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0300",
    "label": "state.normalForceN",
    "qtSource": "src/desktop.cpp:5525",
    "kind": "reading",
    "binding": "quantity.normalForceN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0301",
    "label": "state.domainReactionN",
    "qtSource": "src/desktop.cpp:5526",
    "kind": "reading",
    "binding": "quantity.domainReactionN",
    "unit": "N",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0302",
    "label": "state.worldXPositionM",
    "qtSource": "src/desktop.cpp:5527",
    "kind": "reading",
    "binding": "motion.worldXPositionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0303",
    "label": "state.worldZPositionM",
    "qtSource": "src/desktop.cpp:5528",
    "kind": "reading",
    "binding": "motion.worldZPositionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0304",
    "label": "state.potentialEnergyJ",
    "qtSource": "src/desktop.cpp:5529",
    "kind": "reading",
    "binding": "quantity.potentialEnergyJ",
    "unit": "J",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0334",
    "label": "v.stable",
    "qtSource": "src/paired_window.cpp:634",
    "kind": "unavailable",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0718",
    "label": "Qt 状态卡 statusText",
    "qtSource": "qml/CardPanel.qml:63",
    "kind": "status",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0719",
    "label": "Qt 状态卡 stateKind",
    "qtSource": "qml/CardPanel.qml:63",
    "kind": "status",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0720",
    "label": "CardPanelBridge.ui.speedKmh / host pushTelemetry, or selected part.speedKmh",
    "qtSource": "qml/CardPanel.qml:67",
    "kind": "reading",
    "binding": "motion.speedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0721",
    "label": "CardPanelBridge.ui.timeS / host pushTelemetry, or selected part.timeS",
    "qtSource": "qml/CardPanel.qml:74",
    "kind": "reading",
    "binding": "motion.timeS",
    "unit": "s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0722",
    "label": "CardPanelBridge.ui.distanceM / host pushTelemetry, or selected part.distanceM",
    "qtSource": "qml/CardPanel.qml:80",
    "kind": "reading",
    "binding": "motion.positionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0729",
    "label": "Qt 状态卡 diagnostic",
    "qtSource": "qml/CardPanel.qml:103",
    "kind": "diagnostic",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0731",
    "label": "Qt 草稿文字",
    "qtSource": "qml/CardPanel.qml:112",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0732",
    "label": "Qt 草稿待应用",
    "qtSource": "qml/CardPanel.qml:112",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0739",
    "label": "Qt 参数范围",
    "qtSource": "qml/CardPanel.qml:117",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0741",
    "label": "Qt 数值控件可用性",
    "qtSource": "qml/CardPanel.qml:122",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0744",
    "label": "Qt 参数可编辑性",
    "qtSource": "qml/CardPanel.qml:128",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0745",
    "label": "Qt 重置可用性",
    "qtSource": "qml/CardPanel.qml:128",
    "kind": "reset",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0746",
    "label": "Qt 草稿待应用",
    "qtSource": "qml/CardPanel.qml:128",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0756",
    "label": "Qt 开关可用性",
    "qtSource": "qml/CardPanel.qml:141",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0760",
    "label": "Qt 数值控件可用性",
    "qtSource": "qml/CardPanel.qml:145",
    "kind": "frozen",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0766",
    "label": "实时遥测卡",
    "qtSource": "qml/CardPanel.qml:152",
    "kind": "telemetry",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0767",
    "label": "CardPanelBridge.ui.speedKmh / host pushTelemetry, or selected part.speedKmh",
    "qtSource": "qml/CardPanel.qml:153",
    "kind": "reading",
    "binding": "motion.speedMps",
    "unit": "m/s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0768",
    "label": "CardPanelBridge.ui.timeS / host pushTelemetry, or selected part.timeS",
    "qtSource": "qml/CardPanel.qml:153",
    "kind": "reading",
    "binding": "motion.timeS",
    "unit": "s",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0769",
    "label": "CardPanelBridge.ui.distanceM / host pushTelemetry, or selected part.distanceM",
    "qtSource": "qml/CardPanel.qml:153",
    "kind": "reading",
    "binding": "motion.positionM",
    "unit": "m",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  },
  {
    "id": "QTP-0770",
    "label": "速度历史",
    "qtSource": "qml/CardPanel.qml:154",
    "kind": "chart",
    "binding": "",
    "unit": "",
    "reason": "对应 Qt 内部数据尚未由 NativeRun 导出；不推断或填 0。"
  }
] as const;
export type Formula = {readonly id:string;readonly formula:string;readonly models:readonly string[];readonly sourceRefs:readonly string[];readonly unavailableReason:string;readonly purpose:string};
export type PhysicsCatalog = {readonly schemaVersion:string;readonly domain:string;readonly formulas:readonly Formula[];readonly sources:Readonly<Record<string,string>>};
/** Parse only the published catalog metadata needed by this read-only view. */
export function parsePhysicsCatalog(value:unknown):PhysicsCatalog {
  const v=object(value);
  if(v.schemaVersion!=='physics-catalog-v1')throw new NativeError('UnknownSchema','Expected physics-catalog-v1');
  const formulas=Object.entries(object(v.checks)).map(([id,raw]):Formula=>{
    const row=object(raw);
    if(!Array.isArray(row.models)||!Array.isArray(row.sourceRefs))throw new NativeError('InvalidType','Catalog formula lists absent');
    return {id,formula:text(row.formula),models:row.models.map(text),sourceRefs:row.sourceRefs.map(text),unavailableReason:text(row.unavailableReason),purpose:text(row.purpose)};
  });
  const sources:Record<string,string>={};for(const [name,hash]of Object.entries(object(v.sourcesSha256)))sources[name]=text(hash);
  return {schemaVersion:text(v.schemaVersion),domain:text(v.domain),formulas,sources};
}
export type NativePointSelection = {readonly runId:string;readonly generation:number;readonly acceptedStep:number;readonly side:'A'|'B';readonly quantity:string;readonly frame:string;readonly point:string};
export type RowObservation = {readonly rowId:string;readonly binding:string;readonly available:boolean;readonly text:string};
export function qtReadingPath(row:QtRow,run:NativeRun):string {
  if(run.job.status?.identity.model!=='legacy') {
    switch(row.id){case 'QTP-0238':return 'quantity.driveTorqueOverRadiusN';case 'QTP-0240':return 'quantity.brakeTorqueOverRadiusN';case 'QTP-0241':return 'quantity.rollingTorqueOverRadiusN';}
  }
  return row.binding;
}
export function observeQtRow(row:QtRow,run:NativeRun,side:'A'|'B',step?:number):RowObservation {
  if(row.binding){const q=reading(run,side,qtReadingPath(row,run),row.unit,step);return {rowId:row.id,binding:row.binding,available:q.value!==null,text:q.value===null?q.unavailableReason:String(q.value)+' '+q.unit};}
  let value:string;
  switch(row.kind){
    case 'status': value=run.job.state;break;
    case 'diagnostic': value=run.job.error??('recording '+(run.job.status?.recordingStatus??'unavailable')+' · engineering '+(run.job.status?.engineeringValidation??'unavailable'));break;
    case 'identity': value=JSON.stringify(run.job.status?.identity??null);break;
    case 'capability': value='模型 '+(run.job.status?.identity.model??'unavailable')+' · 科学 unvalidated · 非 CFD；无悬架/俯仰/侧倾求解；无厂家校准精度声明。';break;
    case 'forces': value='frame 与作用点以各 native Quantity 为准；重力投影不是第二个力；空间接触点未解析。';break;
    case 'chart': value='只读显示已提交 native 样本；5/10/20 s 窗；速度与温度独立通道；最多 600 点；不改变求解时间。';break;
    case 'telemetry': value='原生样本卡：'+run.job.runId+' / generation '+run.job.status?.generation+' / committed '+run.job.status?.committedStep;break;
    case 'reset':return {rowId:row.id,binding:'disabled reset',available:false,text:RESET_UNAVAILABLE};
    default:return {rowId:row.id,binding:row.kind,available:false,text:row.reason};
  }
  return {rowId:row.id,binding:row.kind,available:true,text:value};
}

/** Selected points are native semantic references only, never invented coordinates. */
export function renderPhysicsPanel(host:HTMLElement,run:NativeRun,catalog:PhysicsCatalog,
  onPoint:(selection:NativePointSelection|null)=>void=()=>{},step?:number):void {
  const previousSelection=host.querySelector<HTMLSelectElement>('select[aria-label="选择力或力矩"]')?.value;
  const panel=element('section','','method');panel.setAttribute('aria-label','物理解释');
  panel.append(element('h3','物理解释 · native 样本 / catalog'),element('p',catalog.domain),element('p','执行完成不等于科学验证。参数来源未由当前 API 导出；不得将 native 来源标签当成 measured。'));
  const label=element('label','选择力 / 力矩 '),select=element('select');select.setAttribute('aria-label','选择力或力矩');
  const placeholder=element('option','选择原生条目');placeholder.value='';select.append(placeholder);
  const sample=selectedSample(run,step);
  for(const side of sample?.sides??[])for(const q of side.quantities.filter(q=>q.unit==='N'||q.unit==='N*m')){const o=element('option',side.id+' '+q.name);o.value=side.id+':'+q.name;select.append(o);}
  if(previousSelection && Array.from(select.options).some(o=>o.value===previousSelection))select.value=previousSelection;
  label.append(select);const selected=element('div');selected.setAttribute('aria-live','polite');
  const choose=()=>{
    const [sideId,name]=select.value.split(':'); const side=sample?.sides.find(s=>s.id===sideId),q=side?.quantities.find(q=>q.name===name);
    selected.replaceChildren();delete selected.dataset.highlightPoint;
    if(!side||!q){onPoint(null);return;}
    const output=readingNode(reading(run,side.id,'quantity.'+q.name,q.unit,step));
    selected.append(output,element('p','含义：'+q.meaning),element('p','frame：'+q.frame+' · 作用点：'+(q.point??'unavailable · '+q.pointUnavailableReason)),element('p','来源：native '+run.job.runId+' / generation '+sample?.generation+' / step '+sample?.acceptedStep));
    if(q.value!==null&&q.point!==null&&q.point!=='not applicable'&&sample){
      selected.dataset.highlightPoint=q.point;onPoint({runId:run.job.runId,generation:sample.generation,acceptedStep:sample.acceptedStep,side:side.id,quantity:q.name,frame:q.frame,point:q.point});
      selected.append(element('p','已选择 native 参考点 '+q.point+'；不提供或推断空间坐标/力臂。'));
    }else{delete selected.dataset.highlightPoint;onPoint(null);selected.append(element('p','未高亮空间点：'+(q.unavailableReason||q.pointUnavailableReason||'无空间参考点。')));}
  };
  select.addEventListener('change',choose);panel.append(label,selected);choose();
  const formulaList=element('details');formulaList.open=true;formulaList.append(element('summary','公式、来源与有效域（仅解释，不在浏览器求解）'));
  for(const formula of catalog.formulas){const row=element('section');row.dataset.formula=formula.id;
    row.append(element('h4',formula.id),element('code',formula.formula),element('p','有效域：'+formula.models.join(', ')+' · '+formula.unavailableReason),element('p','公式来源：'+formula.sourceRefs.join(' · ')+' · '+formula.purpose));
    if(!formula.models.includes(sample?.model??''))row.append(element('p','当前模型不适用；不输出此公式的重算结果。'));formulaList.append(row);}
  panel.append(formulaList);
  const coverage=element('details');coverage.append(element('summary','Qt 适用条目逐行追溯 · '+QT_ROWS.length));
  const wrap=element('div','','table-wrap'),table=element('table');table.append(element('caption','Qt 解释/诊断映射；unavailable 表示依赖未导出，不是已完成 Qt 集成。'));
  const head=element('tr');for(const title of ['Qt 条目 / 源','原生绑定','A','B'])head.append(element('th',title));const thead=element('thead');thead.append(head);table.append(thead);const body=element('tbody');
  for(const row of QT_ROWS){const binding=qtReadingPath(row,run),tr=element('tr');tr.dataset.qtRow=row.id;const title=element('td',row.id+' '+row.label);title.append(element('small',row.qtSource));tr.append(title,element('td',binding||row.kind));
    for(const side of ['A','B']as const){const cell=element('td'),observed=observeQtRow(row,run,side,step);cell.dataset.available=String(observed.available);
      if(binding)cell.append(readingNode(reading(run,side,binding,row.unit,step)));else cell.textContent=observed.text;tr.append(cell);}body.append(tr);}
  table.append(body);wrap.append(table);coverage.append(wrap);panel.append(coverage);
  const sources=element('details');sources.append(element('summary','Catalog 固定源码 SHA256'));
  for(const [file,hash]of Object.entries(catalog.sources))sources.append(element('p',file+' · '+hash));panel.append(sources);host.replaceChildren(panel);
}
