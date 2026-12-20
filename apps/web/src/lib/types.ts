// View objects returned by the API (see services/api/.../commands/snapshot.py and coordination.py).

export type Role = "coordinator" | "contributor" | "observer";
export type OrderState = "PLANNED" | "READY" | "ACTIVE" | "DONE" | "HOLD" | "CANCELLED";

export interface Interval { start: string | null; end: string | null }

export interface ResourceRef { resourceId: string; key: string; name: string; units?: number }

export interface Activity {
  activityId: string;
  orderId: string;
  key: string;
  title: string;
  zone: string | null;
  fixed: boolean;
  minutes: number;
  state: OrderState;
  published: Interval | null;
  resources: ResourceRef[];
  predecessors: { activityId: string; key: string; lag: number }[];
  assignedToMe: boolean;
  orderVersion?: number;
  minMinutes?: number;
  optional?: boolean;
  baseline?: Interval | null;
  actual?: Interval;
  forecastEnd?: string | null;
  forecast?: { start: string | null; end: string | null; delayMinutes: number; fixedAtRisk: boolean } | null;
  holdReason?: string | null;
  notes?: string;
}

export interface Alert { id: string; kind: string; ref: string; severity: string; params: Record<string, unknown>; createdAt: string }

export interface Notification {
  notificationId: string; revision: number; orderId: string; key: string; title: string;
  status: "SENT" | "ACKNOWLEDGED" | "SUPERSEDED"; old: Interval; new: Interval; sentAt: string; acknowledgedAt: string | null;
}

export interface ProposalSummary {
  proposalId: string; rank: number; baseRevision: number; factsVersion: number; expiresAt: string;
  headline: Headline | null; optimal: boolean | null; changes: number;
}

export interface Headline {
  changed: number; maxDelayMinutes: number; added: string[]; omitted: string[]; shortened: string[];
  fixedStarts: { key: string; start: string; kept: boolean; slackMinutes: number | null }[];
}

export interface Change {
  key: string; ref: string; title: string; reason: "REQUESTED" | "OMITTED" | "SHORTENED" | "RESCHEDULED";
  old: Interval; new: Interval | null; displacedMinutes: number | null; resources: string[];
}

export interface ProposalDetail {
  proposalId: string; status: string; rank: number; baseRevision: number; factsVersion: number; expiresAt: string;
  changes: Change[]; slots: { key: string; title: string; start: string; end: string; present: boolean; fixed: boolean }[];
  requiresConsent: { key: string; ref: string; kind: "OMIT" | "SHORTEN"; minutes?: number }[];
  headline: Headline; optimal: boolean;
  impactedAssignments: { userId: string; displayName: string; resource: string; changes: string[] }[];
}

export interface Explanation { code: string; refs: string[]; titles?: (string | null)[]; data?: Record<string, unknown> }

export interface Snapshot {
  eventId: string; name: string; timezone: string; mode: "live" | "rehearsal"; role: Role; runId: string;
  runStatus: "planning" | "live" | "closed"; dispatchPaused: boolean;
  clock: { mode: "real" | "simulated"; rate: number; now: string };
  serverTime: string; revision: number; factsVersion: number; sequence: number;
  window: Interval; nextFixedStart: string | null;
  activities: Activity[];
  resources: { id: string; key: string; name: string; kind: string; capacity: number; mobile: boolean }[];
  myResourceId: string | null;
  requests?: { requestId: string; key: string; status: string; payload: { title: string; durationMinutes: number }; forecast: Interval | null }[];
  alerts?: Alert[];
  notifications?: Notification[];
  pendingApprovals?: ProposalSummary[];
  workflow?: { id: string; state: string; version: string; updatedAt: string } | null;
  lastJob?: { jobId: string; status: string; outcome: string | null; explanation: Explanation[] | null } | null;
  acknowledgements?: Acknowledgement[];
}

/** Coordinator view: instructions of the published revision and whether each was acknowledged. */
export interface Acknowledgement {
  notificationId: string; recipient: string; key: string; status: "SENT" | "ACKNOWLEDGED" | "SUPERSEDED";
  revision: number; escalated: boolean;
}

export interface ApiErrorBody { code: string; message: string; fields: Record<string, string>; correlationId: string; refresh?: string }

export interface Session {
  userId: string; displayName: string; locale: "en" | "de"; csrfToken: string;
  memberships: { eventId: string | null; role: string | null; resourceId: string | null }[];
}
