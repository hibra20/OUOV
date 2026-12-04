export type Kind = 'FS' | 'ABN' | 'IBN' | 'PROJECT';
export type Mode = 'massnahmen' | 'netzstand';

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
}

export interface Measure {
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
  filename: string;
  imported_at: string;
  measures: Measure[];
  projects: Project[];
  issues: Issue[];
}

export interface ViewFilter {
  start: string | null;
  end: string | null;
  mode: Mode;
  kinds: Kind[];
  statuses: string[];
  projects: string[] | null;
  operators: string[] | null;
}

export interface Ring {
  kind: Kind;
  color: string;
  sources: string[];
}

export interface Scene {
  highlights: { element_id: string; rings: Ring[] }[];
  hidden: { element_id: string; reason: 'decommissioned' | 'not_yet_commissioned'; measure_id: string; since: string }[];
  active: number[];
  active_projects: string[];
  hints: { kind: string; message: string; measure_ids: string[]; element_ids: string[] }[];
}

export interface Meta {
  window: boolean; // runs in its own window instead of a browser
  statuses: string[];
  colours: Record<Kind, string>;
}
