import {mountPresence} from './editor-contract.ts';
import {STUDIO_MOUNTS} from './editor-contract.ts';
import type {DesignViewport, MountPresence, StudioEditorHooks} from './editor-contract.ts';
import {DesignEditor, memoryDesignStore} from './editor.ts';
import type {DesignStore} from './editor.ts';

/**
 * G5 manual-mode composition entry.
 * Builds and operates with no G8, G9, or G10 panel loaded.
 * G11 may append wiring after `connectManualStudio`. Do not remove this function.
 *
 * Mount contract (elements are created by studio.html / studio-main):
 * - G8: #studio-mount-compare, #studio-mount-candidates. Hooks: subscribeSelection, subscribeVersion, cameraSnapshot, chooseCandidate.
 * - G9: #studio-mount-requirements. The manual lock remains in #studio-editor.
 * - G10: #studio-mount-packet. Use applyPreview and the saved document text. Do not write this file.
 * - Placeholders carry data-studio-placeholder="g5" and may be replaced.
 */
export type ConnectManualOptions = {
  readonly viewport?: DesignViewport | null;
  readonly pointerTarget?: EventTarget | null;
  readonly store?: DesignStore;
  readonly root?: {querySelector(selector: string): unknown} | null;
  readonly holderId?: string;
  readonly lockToken?: string;
  readonly fixture?: 'unbound' | 'synthetic';
};

export type ManualStudio = {
  readonly mounts: typeof STUDIO_MOUNTS;
  readonly foundMounts: MountPresence;
  readonly editor: DesignEditor;
  readonly hooks: StudioEditorHooks;
  dispose(): void;
};

export function connectManualStudio(options: ConnectManualOptions = {}): ManualStudio {
  const editor = new DesignEditor({
    viewport: options.viewport ?? null,
    pointerTarget: options.pointerTarget ?? null,
    store: options.store ?? memoryDesignStore(),
    holderId: options.holderId,
    lockToken: options.lockToken,
  });
  if (options.fixture === 'synthetic') editor.openSyntheticFixture();
  const hooks = editor.hooks();
  return {
    mounts: STUDIO_MOUNTS,
    foundMounts: mountPresence(options.root),
    editor,
    hooks,
    dispose(): void { editor.dispose(); },
  };
}
