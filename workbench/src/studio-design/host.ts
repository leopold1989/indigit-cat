/**
 * Public host boundary. Offline demo and exchange stay on the G3 port and the G6 checks.
 * A real online host call is NOT_RUN.
 */

export {
  HOST_APPROVAL,
  HOST_COST_UNKNOWN,
  HOST_EXPORT_SCHEMA,
  HOST_FRAGMENT_SCHEMA,
  HOST_ONLINE,
  HOST_REJECT_CODES,
  HOST_REPLY_SCHEMA,
  HOST_SCHEMA,
  HOST_SCIENTIFIC_VALIDATION,
  HostBoundaryError,
} from './host-contract.ts';

export type {
  HostCapability,
  HostConnection,
  HostCost,
  HostPermission,
  HostReadiness,
  HostRejectCode,
  HostSnapshot,
} from './host-contract.ts';

export {confirmFragment, previewScope} from './host-fragment.ts';
export type {HostConfirmedFragment, HostDraft, HostFragmentSelection, HostScopePreview} from './host-fragment.ts';

export {buildChallengeExport, buildProposeExport, evaluateReply, exportIdFor} from './host-exchange.ts';
export type {HostChallengeExport, HostExportEnvelope, HostProposeExport} from './host-exchange.ts';

export {buildHostPanel} from './host-panel.ts';
export type {HostLanePanel, HostUsagePanel} from './host-panel.ts';

export {createHostBoundary} from './host-boundary.ts';
export type {HostAttachment, HostBoundary, HostBoundaryOptions, HostLaneHandlers, HostRejection, HostRun} from './host-boundary.ts';

export {createOfflineDemoHandlers, runOfflineDualDemo} from './host-demo.ts';
