/**
 * Browser composition for the first studio candidate.
 * Compare panels stay inside G8. Choosing an existing revision is wired here.
 */

import {CompareReview} from './compare.ts';
import type {CompareSlotId} from './compare-diff.ts';
import {STUDIO_MOUNTS} from './editor-contract.ts';
import type {DesignEditor} from './editor.ts';
import {
  STUDIO_DESIGN_REQUEST,
  compareHooks,
  openComparedCandidate,
  runFirstIntegration,
} from './integration.ts';
import type {IntegrationReport} from './integration.ts';

export type StudioIntegrationMount = {
  readonly compare: CompareReview;
  dispose(): void;
  run(): Promise<IntegrationReport>;
};

type Root = {querySelector(selector: string): unknown};

export function mountStudioIntegration(options: {readonly editor: DesignEditor; readonly root: Root}): StudioIntegrationMount | null {
  const requirements = html(options.root, STUDIO_MOUNTS.requirements);
  const checks = html(options.root, STUDIO_MOUNTS.checks);
  const packet = html(options.root, STUDIO_MOUNTS.packet);
  const compareHost = html(options.root, STUDIO_MOUNTS.compare);
  const candidates = html(options.root, STUDIO_MOUNTS.candidates);
  if (!requirements && !checks && !packet && !compareHost && !candidates) return null;

  const compare = new CompareReview({
    root: compareHost || candidates ? options.root : null,
    hooks: compareHooks(options.editor),
  });
  const status = document.createElement('output');
  status.id = 'studio-integration-status';
  status.textContent = '尚未运行。科学状态 unvalidated。离线双路是替身，不是真实双模型。';
  const detail = document.createElement('div');
  detail.id = 'studio-integration-detail';
  const button = document.createElement('button');
  button.type = 'button';
  button.id = 'studio-integration-run';
  button.textContent = '运行首版集成';
  if (requirements) {
    requirements.replaceChildren(
      marker(),
      heading('需求'),
      paragraph(STUDIO_DESIGN_REQUEST),
      list([
        '含安装件 ≤ 3 kg。3 kg 是工程上限，不是由外形推算的质量。',
        '保留尾门开合。机盖动画不能当作尾门间隙。',
        '保留尾灯区域。展长留在已登记的编辑上限内，本页不另测尾灯间隙。',
      ]),
      button,
      status,
      detail,
    );
  }
  const checksBody = document.createElement('div');
  checksBody.id = 'studio-integration-checks';
  checksBody.textContent = '运行后显示质量依据、未知尾门间隙和未知阻力。';
  if (checks) checks.replaceChildren(marker(), heading('检查'), checksBody);
  const packetBody = document.createElement('div');
  packetBody.id = 'studio-integration-packet';
  packetBody.textContent = '运行后离线复核完整包，并拒绝改动的一行。内部摘要不能证明身份或物理真实性。';
  if (packet) packet.replaceChildren(marker(), heading('离线评审包'), packetBody);
  claim(compareHost);
  claim(candidates);

  const onCandidateClick = (event: Event) => {
    const slot = slotOf(event.target);
    if (!slot) return;
    const outcome = openComparedCandidate(options.editor, slot);
    const name = slot === 'original' ? '原版' : slot;
    status.textContent = outcome === 'selected'
      ? `已打开${name}。比较模块没有调用 chooseCandidate。`
      : `${name} 还没有版本。比较没有改写设计。`;
  };
  candidates?.addEventListener('click', onCandidateClick);

  let running = false;
  const run = async (): Promise<IntegrationReport> => {
    if (running) return Promise.reject(new Error('首版集成正在运行。'));
    running = true;
    button.disabled = true;
    status.dataset.outcome = 'running';
    status.textContent = '正在运行首版集成。科学状态保持 unvalidated。';
    try {
      const report = await runFirstIntegration(options.editor, {compare});
      paint(status, detail, checksBody, packetBody, report);
      return report;
    } catch (error) {
      status.dataset.outcome = 'fail';
      status.textContent = error instanceof Error ? error.message : String(error);
      throw error;
    } finally {
      running = false;
      button.disabled = false;
    }
  };
  button.addEventListener('click', () => { void run().catch(() => undefined); });

  return {
    compare,
    run,
    dispose() {
      candidates?.removeEventListener('click', onCandidateClick);
      compare.dispose();
    },
  };
}

function paint(status: HTMLOutputElement, detail: HTMLElement, checks: HTMLElement, packet: HTMLElement, report: IntegrationReport): void {
  status.dataset.outcome = 'pass';
  status.dataset.scientific = report.scientificValidation;
  status.dataset.packet = report.packet.consistent ? 'consistent' : 'rejected';
  status.dataset.tampered = report.packet.tamperedCode;
  status.dataset.clearance = report.clearance.status;
  status.dataset.drag = report.drag.status;
  status.dataset.label = report.approved.label;
  status.dataset.mass = report.mass.number;
  status.dataset.objection = String(report.objection.count);
  status.dataset.host = report.noHost.sent ? 'sent' : 'local';
  status.dataset.visual = report.visual.status;
  status.dataset.dualModel = report.realDualModel;
  status.dataset.humanTrial = report.humanTrial;
  status.dataset.nativeDisplay = report.nativeDisplay;
  status.textContent = `已生成 ${report.approved.label}。质量 ${report.mass.number} ${report.mass.unit}，间隙 ${report.clearance.status}，阻力 ${report.drag.status}。科学状态 ${report.scientificValidation}。`;
  detail.textContent = [
    `质疑：${report.objection.text}`,
    '已拒绝高度冲突，没有平均，也没有让后到的一侧生效。',
    `已明确批准 A 的高度和 B 的展长，生成 ${report.approved.label}。`,
    '源版本仍可打开。撤销、重做和重新打开已在这条候选里执行。',
    '改一个尺寸会使相关证据失效。旋转镜头不会。',
    '无宿主时可以直接编辑，调用没有发送。',
    '真人试验 NOT_RUN。真实双模型 NOT_RUN。原生画面不由这条候选代替。',
  ].join('');
  checks.textContent = `${report.mass.basis} 质量 ${report.mass.status} ${report.mass.number} ${report.mass.unit}，约束 ${report.massConstraint.status}。尾门间隙 ${report.clearance.status}。阻力 ${report.drag.status}。`;
  packet.textContent = `完整包一致：${report.packet.consistent}。身份证明 ${report.packet.identityProven}。物理真实性 ${report.packet.physicalTruthProven}。改动的行 ${report.packet.tamperedCode}。`;
}

function html(root: Root, id: string): HTMLElement | null {
  if (typeof HTMLElement !== 'function') return null;
  const found = root.querySelector(`#${id}`);
  return found instanceof HTMLElement ? found : null;
}

function marker(): HTMLSpanElement {
  const node = document.createElement('span');
  node.dataset.studioPlaceholder = 'g5';
  node.hidden = true;
  return node;
}

function claim(host: HTMLElement | null): void {
  if (!host || host.querySelector('[data-studio-placeholder="g5"]')) return;
  host.append(marker());
}

function heading(text: string): HTMLHeadingElement {
  const node = document.createElement('h2');
  node.textContent = text;
  return node;
}

function paragraph(text: string): HTMLParagraphElement {
  const node = document.createElement('p');
  node.textContent = text;
  return node;
}

function list(items: readonly string[]): HTMLUListElement {
  const node = document.createElement('ul');
  for (const item of items) {
    const row = document.createElement('li');
    row.textContent = item;
    node.append(row);
  }
  return node;
}

function slotOf(target: EventTarget | null): CompareSlotId | null {
  if (!(target instanceof Element)) return null;
  const slot = target.closest('[data-compare-slot]')?.getAttribute('data-compare-slot');
  if (slot === 'original' || slot === 'A' || slot === 'B' || slot === 'C') return slot;
  return null;
}
