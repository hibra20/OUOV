export type Kind = 'FS' | 'ABN' | 'IBN' | 'PROJECT';
export type Mode = 'massnahmen' | 'netzstand';

export interface ImportReport {
  id: string | null;
  kind: 'map' | 'plan';
  filename: string;
  valid: boolean;
  errors: number;
  warnings: number;
  checks: { label: string; detail: string; state: 'passed' | 'warning' | 'failed' }[];
  issues: Issue[];
  summary: string[];
}

export interface Equipment {
  id: string;
  type: string;
  code: string;
  name: string;
  uuid: string | null;
  voltage: number | null;
  operator: string | null;
  conductor: string | null;
  parent: string | null;
  circuit: string | null;
  stations: string[];
  drawn: boolean;
}

export interface MapData {
  filename?: string | null;
  title: string;
  schema_id: string;
  revision: string | null;
  line_width: number;
  svg: string;
  elements: Equipment[];
}

export interface Issue {
  severity: 'error' | 'warning';
  sheet: string;
  row: number | null;
  column: string | null;
  message: string;
  kind: 'missing' | 'mismatch' | 'undrawn' | null;
  reference: string | null;
  entry: string | null;
  // what is needed to correct the file
  cell?: string | null; // of a workbook, e.g. "E7"
  line?: number | null; // of a map file
  found?: string | null;
  expected?: string | null;
  fix?: string | null;
}

export interface TableSheet {
  name: string;
  measures?: boolean; // the sheet the measures are read from
  headers: string[];
  rows: [number, string[]][]; // the row number of Excel and the cells
}

export interface Tables {
  filename: string;
  sheets: TableSheet[];
}

export interface EditorSheet {
  name: string;
  kind: 'measures' | 'projects' | 'links';
  measures: boolean;
  columns: { key: string; title: string }[];
  /** Row number, cells, and for cells that stay as they are (by column position) the reason. */
  rows: [number, string[], Record<string, string>][];
}

/** The loaded plan as the table that can be edited. */
export interface EditorView {
  filename: string;
  version: number;
  meeting: { id: string; title: string; modified_by: string } | null;
  sheets: EditorSheet[];
  issues: Issue[];
}

export interface PlanChanges {
  version: number;
  modified_by: string;
  comment: string;
  cells: { sheet: string; row: number; key: string; value: string }[];
  added: { sheet: string; values: Record<string, string> }[];
  deleted: { sheet: string; row: number }[];
}

export type EditResult =
  | { saved: true; plan: Plan; added_rows: number[] }
  | { saved: false; message: string; issues: Issue[]; added_rows: number[] };

export interface GraphNode {
  key: string;
  id: string | null;
  type: string | null;
  code: string | null;
  name: string;
  voltage: number | null;
  line: number | null;
  x: number | null;
  y: number | null;
  state: 'ok' | 'problem' | 'unvollstaendig' | 'fehlt';
  attributes: Record<string, string>;
  problems: string[];
  /** Of measures and projects: where they stand in the workbook. */
  sheet?: string;
  row?: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  kind: 'teil' | 'stromkreis' | 'von' | 'nach' | 'betrifft' | 'projekt' | 'umfasst';
}

export interface GraphData {
  title: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  problems: Issue[];
}

export interface Measure {
  fs_id?: string;
  myop_start?: string | null;
  myop_end?: string | null;
  myop_status?: string;
  revision?: number;
  id: string;
  type: 'FS' | 'ABN' | 'IBN';
  status: string;
  start: string;
  end: string | null;
  project_id: string | null;
  tso: string | null;
  reason: string | null;
  responsible: string | null;
  comment: string | null;
  targets: { element_id: string; row: number }[];
}

export interface Project {
  id: string;
  name: string;
  color: string;
  status: string;
  start: string | null;
  end: string | null;
  element_ids: string[];
}

export interface Plan {
  discussion_history?: DiscussionEntry[];
  meetings?: Meeting[];
  row_order?: string[];
  filename: string;
  imported_at: string;
  measures: Measure[];
  projects: Project[];
  issues: Issue[];
}

export interface PlanVersion { id: string; name: string; saved_at: string; bytes: number }
export interface PlanState {
  start: string | null; end: string | null; status: string; element_ids: string[];
  [key: string]: string | string[] | null;
}
export interface PlanChange {
  key: string; kind: 'measure' | 'project'; id: string; change: 'added' | 'removed' | 'changed';
  fields: string[]; element_ids: string[]; before: PlanState | null; after: PlanState | null;
}
export interface PlanComparison { before: string; after: string; planning_state: string; changes: PlanChange[]; notes: string[]; issues: Issue[]; version: number }

export interface ViewFilter {
  planning_state?: 'original' | 'myop';
  start: string | null;
  end: string | null;
  mode: Mode;
  kinds: Kind[];
  statuses: string[];
  projects: string[] | null;
  operators: string[] | null;
}

export interface Meeting {
  id: string;
  date: string;
  title: string;
  participants: string;
  modified_by: string;
  ended_at: string | null;
}

export interface DateChange {
  fs_id: string;
  revision: number;
  start: string;
  end: string;
}

export interface DiscussionEntry {
  id: string;
  fs_id: string | null;
  project_id: string | null;
  meeting_id: string | null;
  meeting_date: string;
  recorded_at: string;
  modified_by: string;
  kind: 'original' | 'proposal' | 'confirmed' | 'open' | 'comment';
  previous_start: string | null;
  previous_end: string | null;
  new_start: string | null;
  new_end: string | null;
  comment: string;
  revision: number;
}

export interface DiscussionRequest {
  meeting_id: string;
  kind: 'proposal' | 'confirmed' | 'open' | 'comment';
  comment: string;
  changes?: DateChange[];
  fs_id?: string;
  project_id?: string;
}

export interface Ring {
  kind: Kind;
  color: string;
  sources: string[];
}

/** Equipment that does not exist at the end of the window; `since` is the ABN, or the IBN still to come. */
export interface Gone {
  element_id: string;
  reason: 'decommissioned' | 'not_yet_commissioned';
  measure_id: string;
  since: string;
}

export interface Scene {
  highlights: { element_id: string; rings: Ring[] }[];
  hidden: Gone[]; // removed from the picture
  absent: Gone[]; // stays drawn, in grey
  active: number[];
  active_projects: string[];
  hints: { kind: string; message: string; measure_ids: string[]; element_ids: string[]; start?: string | null; end?: string | null }[];
}
export type PlanNotice = Scene['hints'][number];

export interface Meta {
  workspace?: string;
  problem?: string | null; // why stored files could not be restored
  window: boolean; // runs in its own window instead of a browser
  statuses: string[];
  colours: Record<Kind, string>;
}
