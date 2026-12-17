import {BRACKET_STUDIO_EXAMPLE} from './bracket-example.ts';
import {mountPresence} from './editor-contract.ts';
import {STUDIO_MOUNTS} from './editor-contract.ts';
import type {DesignViewport, MountPresence, StudioEditorHooks} from './editor-contract.ts';
import {DesignEditor, memoryDesignStore} from './editor.ts';
import type {DesignStore} from './editor.ts';
import {mountStudioIntegration} from './integration-mount.ts';
import type {StudioIntegrationMount} from './integration-mount.ts';
import {LIP_BODY_ID} from './lip-basis.ts';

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

/**
 * G12 registers a second example. The rear-lip path above is unchanged.
 * `rear-lip` still enters through `connectManualStudio`. `mount-bracket` is the other object.
 */
export const REAR_LIP_STUDIO_EXAMPLE = Object.freeze({
  id: 'rear-lip' as const,
  objectKind: 'car-rear-lip' as const,
  originalId: LIP_BODY_ID,
  entry: 'connectManualStudio' as const,
});

export const STUDIO_EXAMPLES = Object.freeze([REAR_LIP_STUDIO_EXAMPLE, BRACKET_STUDIO_EXAMPLE]);

export function selectStudioExample(exampleId: string): (typeof STUDIO_EXAMPLES)[number] {
  const found = STUDIO_EXAMPLES.find(example => example.id === exampleId);
  if (!found) throw new Error(`工作室没有示例 ${exampleId}。尾唇集成保持原样。`);
  return found;
}
