import {mountPresence} from './editor-contract.ts';
import {STUDIO_MOUNTS} from './editor-contract.ts';
import type {DesignViewport, MountPresence, StudioEditorHooks} from './editor-contract.ts';
import {DesignEditor, memoryDesignStore} from './editor.ts';
import type {DesignStore} from './editor.ts';
import {mountStudioIntegration} from './integration-mount.ts';
import type {StudioIntegrationMount} from './integration-mount.ts';

/**
 * Composition entry. `connectManualStudio` still builds when later panels are absent.
 *
 * Mount contract (elements are created by studio.html / studio-main):
 * - G8 fills #studio-mount-compare and #studio-mount-candidates and does not call chooseCandidate.
 *   Opening an existing revision is wired here, because that hook writes the open design.
 *   A missing slot is withheld. C is created by explicit review approval, not by a compare click.
 * - G9: #studio-mount-requirements. The manual lock remains in #studio-editor.
 * - G10: #studio-mount-packet. The integration calls exportReviewPacket and recheckReviewPacket.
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
  readonly integration: StudioIntegrationMount | null;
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
  const integration = options.root ? mountStudioIntegration({editor, root: options.root}) : null;
  return {
    mounts: STUDIO_MOUNTS,
    foundMounts: mountPresence(options.root),
    editor,
    hooks,
    integration,
    dispose(): void {
      integration?.dispose();
      editor.dispose();
    },
  };
}
