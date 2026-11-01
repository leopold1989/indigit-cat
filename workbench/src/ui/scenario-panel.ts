export const SCENARIOS = [
  {id: 'acceleration', label: '直线加速', throttle: .65, brake: 0, initialSpeedMps: 0, steerAngleRad: 0, crossWindMps: 0},
  {id: 'coast', label: '滑行', throttle: 0, brake: 0, initialSpeedMps: 0, steerAngleRad: 0, crossWindMps: 0},
  {id: 'brake', label: '制动', throttle: 0, brake: .7, initialSpeedMps: 27.7777777778, steerAngleRad: 0, crossWindMps: 0},
  {id: 'turn', label: '恒定半径转弯', throttle: 0, brake: 0, initialSpeedMps: 18, steerAngleRad: 4 * Math.PI / 180, crossWindMps: 0},
  {id: 'crosswind', label: '侧风', throttle: .35, brake: 0, initialSpeedMps: 0, steerAngleRad: 0, crossWindMps: 12},
] as const;
export const ROADS = [
  {id: 'dry', label: '干燥'}, {id: 'wet', label: '湿润'}, {id: 'snow', label: '积雪'}, {id: 'ice', label: '结冰'},
] as const;
export type Preset = typeof SCENARIOS[number]['id'];
export type Scenario = Preset | 'custom';
export type Road = typeof ROADS[number]['id'];
export type Model = 'legacy' | 'extended' | 'dynamic';
export type Powertrain = 'electric' | 'combustion';
export type ScenarioEffects = Pick<typeof SCENARIOS[number], 'throttle' | 'brake' | 'initialSpeedMps' | 'steerAngleRad' | 'crossWindMps'>;

export function scenarioEffects(preset: Preset): ScenarioEffects {
  const row = SCENARIOS.find(item => item.id === preset);
  if (!row) throw new RangeError('Unknown scenario');
  return row;
}

export function scenarioUnavailable(model: Model, preset: Preset): string {
  if (model === 'dynamic') return '动态模型使用完整导入文件；场景字段由该文件定义。';
  if (model === 'legacy' && (preset === 'turn' || preset === 'crosswind')) return '转向与侧风需要扩展模型。';
  return '';
}

/** The host owns the draft; selecting a preset never submits or starts a run. */
export class ScenarioPanel {
  readonly element: HTMLElement;
  private readonly scenario: HTMLSelectElement;
  private readonly road: HTMLSelectElement;
  private readonly reason: HTMLParagraphElement;
  private readonly abort = new AbortController();
  constructor(host: HTMLElement, callbacks: {
    readonly preset: (value: Preset) => void;
    readonly custom: () => void;
    readonly road: (value: Road) => void;
  }, idPrefix = 'configuration') {
    this.element = document.createElement('div');
    this.element.className = 'scenario-panel';
    this.scenario = document.createElement('select'); this.scenario.id = idPrefix + '-scenario';
    this.scenario.dataset.field = 'scenario';
    this.scenario.add(new Option('自定义草稿', 'custom'));
    for (const preset of SCENARIOS) this.scenario.add(new Option(preset.label, preset.id));
    this.road = document.createElement('select'); this.road.id = idPrefix + '-road'; this.road.dataset.field = 'road';
    for (const road of ROADS) this.road.add(new Option(road.label, road.id));
    for (const [text, control] of [['场景预设', this.scenario], ['路面附着', this.road]] as const) {
      const label = document.createElement('label'); label.htmlFor = control.id; label.textContent = text;
      const row = document.createElement('p'); row.append(label, control); this.element.append(row);
    }
    this.reason = document.createElement('p'); this.reason.id = idPrefix + '-scenario-reason';
    this.scenario.setAttribute('aria-describedby', this.reason.id); this.road.setAttribute('aria-describedby', this.reason.id);
    this.element.append(this.reason); host.append(this.element);
    this.scenario.addEventListener('change', () => {
      if(this.scenario.disabled)return;
      if(this.scenario.value==='custom'){callbacks.custom();return;}
      const preset = SCENARIOS.find(p => p.id === this.scenario.value);
      if (preset) callbacks.preset(preset.id);
    }, {signal: this.abort.signal});
    this.road.addEventListener('change', () => {
      const road = ROADS.find(r => r.id === this.road.value);
      if (road && !this.road.disabled) callbacks.road(road.id);
    }, {signal: this.abort.signal});
  }
  update(model: Model, scenario: Scenario, road: Road, lockedReason: string): void {
    this.scenario.value = scenario; this.road.value = road;
    this.scenario.disabled = !!lockedReason || model === 'dynamic';
    this.road.disabled = !!lockedReason || model !== 'extended';
    for (const option of Array.from(this.scenario.options)) {
      const preset = SCENARIOS.find(p => p.id === option.value);
      const reason = preset ? scenarioUnavailable(model, preset.id) : '';
      option.disabled = !!reason; option.title = reason;
    }
    this.reason.textContent = lockedReason || (model === 'dynamic'
      ? '动态文件定义全部工况；此处不覆盖导入值。'
      : model === 'legacy' ? '旧版无路面、转向与侧风状态；相关输入不提交。' : '预设只更改五个初始输入；坡度与纵向风保持草稿值。');
  }
  dispose(): void { this.abort.abort(); this.element.remove(); }
}
