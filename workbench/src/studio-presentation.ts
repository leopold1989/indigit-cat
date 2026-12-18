import {designMountDiagnostic} from './display-loader.ts';

/** Shown while the design surface is current. The engineering tail mount stays closed. */
export const DESIGN_BIND_REFUSAL = '造型展示面已显示。尾唇挂点仍是工程轮廓，不能绑到这张造型面上。已拒绝绑定。';

export type ShownPresentation = {
  readonly object: 'body' | 'engine';
  readonly presentation?: 'design' | 'native';
  readonly designSurfaceId?: string;
  readonly engineeringBodyId: string;
};

export type PresentationMountStep =
  | {readonly action: 'release'; readonly notice: ''}
  | {readonly action: 'refuse'; readonly notice: string}
  | {readonly action: 'bind'; readonly engineeringBodyId: string; readonly notice: ''};

/** The notice follows the packet on screen, not the previous presentation. */
export function presentationMountStep(shown: ShownPresentation): PresentationMountStep {
  if (shown.object !== 'body') return {action: 'release', notice: ''};
  if (shown.presentation === 'design') {
    return {action: 'refuse', notice: designMountDiagnostic(shown.designSurfaceId ?? '') ?? DESIGN_BIND_REFUSAL};
  }
  return {action: 'bind', engineeringBodyId: shown.engineeringBodyId, notice: ''};
}

export function applyPresentationMount(editor: {
  closePart(): void;
  acceptOriginalBody(identity: {engineeringBodyId: string}): void;
}, step: PresentationMountStep): string {
  if (step.action === 'bind') {
    try {
      editor.acceptOriginalBody({engineeringBodyId: step.engineeringBodyId});
      return '';
    } catch (error) {
      return error instanceof Error ? error.message : String(error);
    }
  }
  editor.closePart();
  return step.notice;
}
