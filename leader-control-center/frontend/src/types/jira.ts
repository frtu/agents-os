// Jira extension wire types (spec 005), mirroring backend/app/extensions/jira/models.py.
// They extend the core types in ./domain.ts, which stay unchanged: these fields
// are present only when the backend runs with the Jira extension
// (app.extensions.jira.main:app).
import type {
  Epic,
  Initiative,
  InitiativeBoardView,
  InitiativeSummary,
  Story,
  StoryCardView,
  Task,
} from "./domain";

// FR-8: filled from the item's Jira link (null when unlinked or JIRA_BASE_URL unset).
export interface JiraFields {
  jiraKey?: string | null;
  jiraUrl?: string | null;
}

// Assignee is core (spec 006, types/domain.ts); the extension adds the Jira link only.
export interface JiraInitiative extends Initiative, JiraFields {}

export interface JiraEpic extends Epic, JiraFields {}

export interface JiraStory extends Story, JiraFields {}

export interface JiraTask extends Task, JiraFields {}

export interface JiraInitiativeSummary extends Omit<InitiativeSummary, "initiative" | "epics"> {
  initiative: JiraInitiative;
  epics: JiraEpic[];
}

export interface JiraStoryCardView extends Omit<StoryCardView, "story"> {
  story: JiraStory;
}

export interface JiraInitiativeBoardView
  extends Omit<InitiativeBoardView, "initiative" | "columns" | "epics"> {
  initiative: JiraInitiative;
  epics: JiraEpic[];
  columns: Record<keyof InitiativeBoardView["columns"], JiraStoryCardView[]>;
}

export type SyncDirection = "pull" | "push" | "both";
export type SyncPreference = "local" | "remote";
export type SyncAction =
  | "created-local"
  | "updated-local"
  | "created-remote"
  | "updated-remote"
  | "unchanged"
  | "conflict"
  | "skipped"
  | "error";

export interface JiraLinkView {
  collection: string;
  itemId: string;
  title?: string | null;
  key: string;
  url?: string | null;
}

export interface JiraStatus {
  linksEnabled: boolean;
  importEnabled: boolean; // spec 005 FR-24
  syncEnabled: boolean;
  host?: string | null;
  deployment: string;
  projectKey?: string | null;
  missing: string[];
}

export interface SyncItem {
  collection: string;
  itemId?: string | null;
  key?: string | null;
  title?: string | null;
  action: SyncAction;
  detail?: string | null;
}

export interface SyncReport {
  direction: SyncDirection;
  dryRun: boolean;
  items: SyncItem[];
  counts: Record<string, number>;
}
