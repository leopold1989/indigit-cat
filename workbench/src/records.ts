import { MODEL, SOLVER, evaluate, validateConfig } from './model.ts';
import type { Config, PairSample, Sample } from './model.ts';
export const FORMAT='three-workbench-envelope-1';
export const SCHEMA='three-workbench-record-1';
export const FRAME='RH_X_FORWARD_Y_LEFT_Z_UP';
export const UNITS={t:'s',x:'m',v:'m/s',acceleration:'m/s^2',driveForce:'N',contactForce:'N',drag:'N',downforce:'N',rollingForce:'N',gradeForce:'N',normalForce:'N',gripLimit:'N',wheelPower:'W',sourcePower:'W',driveEnergy:'J',dragEnergy:'J',rollingEnergy:'J',gradeEnergy:'J',energyResidual:'J',holdForce:'N',airSpeed:'m/s'};
export type Payload={schema:string;model:string;solver:string;runId:string;createdAt:string;configHash:string;config:Config;inputProvenance:'assumed';outputProvenance:'estimated';scientificStatus:'unvalidated';frame:string;units:typeof UNITS;completion:'completed'|'cancelled';samples:PairSample[]};
export type Envelope={format:string;payloadJson:string;sha256:string;review?:Verdict};
export type Check={code:string;passed:boolean;detail:string};
export type Verdict={status:'accepted'|'quarantined'|'rejected';checks:Check[];maxReferenceError?:number};
export function canonical(value:unknown):string {
  if(value===null || typeof value==='string' || typeof value==='boolean') return JSON.stringify(value);
  if(typeof value==='number') {if(!Number.isFinite(value)) throw new Error('非有限数值不能编码');return JSON.stringify(value);}
  if(Array.isArray(value)) return '['+value.map(canonical).join(',')+']';
  if(typeof value==='object') return '{'+Object.keys(value as object).sort().map(k=>JSON.stringify(k)+':'+canonical((value as Record<string,unknown>)[k])).join(',')+'}';
  throw new Error('不可编码字段');
}
export async function hash(value:string):Promise<string> {return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(n=>n.toString(16).padStart(2,'0')).join('');}
export async function makeEnvelope(config:Config,samples:PairSample[],runId:string,completion:Payload['completion']):Promise<Envelope> {
  validateConfig(config);
  const payload:Payload={schema:SCHEMA,model:MODEL,solver:SOLVER,runId,createdAt:new Date().toISOString(),configHash:await hash(canonical(config)),config:structuredClone(config),inputProvenance:'assumed',outputProvenance:'estimated',scientificStatus:'unvalidated',frame:FRAME,units:UNITS,completion,samples};
  const payloadJson=canonical(payload);return {format:FORMAT,payloadJson,sha256:await hash(payloadJson)};
}
export function getPayload(e:Envelope):Payload {return JSON.parse(e.payloadJson) as Payload;}
function keys(o:unknown,expected:string[],name:string):asserts o is Record<string,unknown> {if(!o||typeof o!=='object'||Array.isArray(o)||Object.keys(o).sort().join('|')!==[...expected].sort().join('|')) throw new Error(name+': 缺失或未知字段');}
function comparisonScale(sample:Sample,key:keyof Sample):number {
  // A near-zero residual subtracts large energies. Python replay independently checks these work terms.
  return key==='energyResidual'?Math.max(1,...(['driveEnergy','dragEnergy','rollingEnergy','gradeEnergy'] as const).map(k=>Math.abs(sample[k]))):Math.max(1,Math.abs(sample[key]));
}
export async function inspectEnvelope(value:unknown):Promise<{payload:Payload|null;verdict:Verdict}> {
  const checks:Check[]=[];
  function pass(code:string,detail:string){checks.push({code,passed:true,detail});}
  let phase='envelope';
  try {
    keys(value,typeof value==='object'&&value!==null&&'review' in value?['format','payloadJson','sha256','review']:['format','payloadJson','sha256'],'envelope');
    if(value.format!==FORMAT||typeof value.payloadJson!=='string'||typeof value.sha256!=='string'||value.payloadJson.length>25000000) throw new Error('不支持的封装/超出25MB限制');
    if(await hash(value.payloadJson)!==value.sha256) throw new Error('SHA-256不一致，数据已损坏或被修改');
    const p=JSON.parse(value.payloadJson) as Payload;
    if(canonical(p)!==value.payloadJson) throw new Error('非规范JSON或重复字段');
    pass(phase,'规范JSON与完整数据SHA-256一致');phase='identity';
    keys(p,['schema','model','solver','runId','createdAt','configHash','config','inputProvenance','outputProvenance','scientificStatus','frame','units','completion','samples'],'payload');
    if(p.schema!==SCHEMA||p.model!==MODEL||p.solver!==SOLVER||p.frame!==FRAME||p.inputProvenance!=='assumed'||p.outputProvenance!=='estimated'||p.scientificStatus!=='unvalidated') throw new Error('模型/版本/坐标/来源不匹配；旧模型不可混用');
    if(typeof p.runId!=='string'||!/^[a-zA-Z0-9-]{8,80}$/.test(p.runId)||typeof p.createdAt!=='string'||!Number.isFinite(Date.parse(p.createdAt))) throw new Error('运行身份或日期无效');
    if(canonical(p.units)!==canonical(UNITS)) throw new Error('单位合同不匹配');
    if(!['completed','cancelled'].includes(p.completion)) throw new Error('未知完成状态');
    pass(phase,'当前模型/求解器、SI单位与坐标一致');phase='configuration';
    validateConfig(p.config);
    if(await hash(canonical(p.config))!==p.configHash) throw new Error('冻结配置摘要不一致');
    pass(phase,'配置范围与冻结配置SHA-256通过');phase='samples';
    const expected=Math.round(p.config.duration/p.config.sampleDt)+1;
    if(!Array.isArray(p.samples)||p.samples.length<1||p.samples.length>expected||(p.completion==='completed'&&p.samples.length!==expected)||(p.completion==='cancelled'&&p.samples.length>=expected)) throw new Error('样本数与完成状态不符');
    let maxEnergy=0;
    for(let i=0;i<p.samples.length;i++) {
      const pair=p.samples[i]!;keys(pair,['A','B'],`sample ${i}`);
      for(const id of ['A','B'] as const) {
        const s=pair[id];keys(s,Object.keys(UNITS),`sample ${i}/${id}`);
        for(const [k,v] of Object.entries(s)) if(typeof v!=='number'||!Number.isFinite(v)) throw new Error(`样本${i}/${id}.${k}: 非有限值`);
        if(Math.abs(s.t-i*p.config.sampleDt)>1e-10||s.v<0||s.x<0) throw new Error(`样本${i}/${id}: 时间重复/越界/位移无效`);
        if(i===0&&(s.x!==0||s.v!==p.config.initialSpeed||s.driveEnergy!==0||s.dragEnergy!==0||s.rollingEnergy!==0||s.gradeEnergy!==0)) throw new Error('首样本不是冻结初始状态');
        const computed=evaluate(p.config,p.config[id],s,s.t);
        for(const k of Object.keys(UNITS) as (keyof Sample)[]) if(Math.abs(s[k]-computed[k])>1e-8*comparisonScale(computed,k)) throw new Error(`样本${i}/${id}.${k}: 力/功率恒等式不一致`);
        maxEnergy=Math.max(maxEnergy,Math.abs(s.energyResidual)/Math.max(1,s.driveEnergy,Math.abs(s.gradeEnergy)));
      }
    }
    if(maxEnergy>2e-5) throw new Error(`能量闭合相对残差${maxEnergy}超过工程容差2e-5`);
    pass(phase,`${p.samples.length}对完整样本，时间/有限值/力功率/能量通过；最大归一残差 ${maxEnergy.toExponential(2)}`);
    pass('completion',p.completion==='completed'?'求解完成；工程通过不等于科学验证':'用户取消：仅保留完整前缀，隔离且不得当完成结果');
    return {payload:p,verdict:{status:p.completion==='completed'?'accepted':'quarantined',checks}};
  } catch(e) {checks.push({code:phase,passed:false,detail:e instanceof Error?e.message:String(e)});return {payload:null,verdict:{status:'rejected',checks}};}
}
export function toCsv(p:Payload):string {
  const columns=Object.keys(UNITS) as (keyof Sample)[];
  const lines=[`# schema=${p.schema};model=${p.model};runId=${p.runId};configSha256=${p.configHash};scientificStatus=unvalidated;completion=${p.completion}`,['vehicle',...columns.map(k=>`${k}[${UNITS[k]}]`)].join(',')];
  for(const pair of p.samples) for(const id of ['A','B'] as const) lines.push([id,...columns.map(k=>pair[id][k].toPrecision(16))].join(','));
  return lines.join('\n')+'\n';
}
