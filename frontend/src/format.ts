const DAY = 86_400_000;

/** Days since 1970 of an ISO date or date-time; the server writes Europe/Berlin wall time. */
export function dayNumber(iso: string): number {
  const [, y, m, d, h = '0', min = '0'] = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?/.exec(iso)!;
  return Date.UTC(+y, +m - 1, +d, +h, +min) / DAY;
}

const LAST_DAY = Date.UTC(9999, 11, 31) / DAY; // later years have no four digits

export function isoDay(day: number): string {
  return new Date(Math.min(Math.floor(day), LAST_DAY) * DAY).toISOString().slice(0, 10);
}

export function shift(date: string, days: number): string {
  return isoDay(dayNumber(date) + days);
}

export function showDay(iso: string): string {
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
}

export function showMoment(iso: string): string {
  return `${showDay(iso)} ${iso.slice(11, 16)}`;
}

export function showPeriod(start: string | null, end: string | null): string {
  if (!start && !end) return "no date range";
  if (!end) return `from ${showMoment(start!)}`;
  if (!start) return `until ${showMoment(end)}`;
  return `${showMoment(start)} – ${showMoment(end)}`;
}

export const STATUS_LABELS: Record<string, string> = {
  Draft: "Draft",
  Requested: "Requested",
  'Under Coordination': "Under Coordination",
  Coordinated: "Coordinated",
  Confirmed: "Confirmed",
  'In Progress': "In Progress",
  Completed: "Completed",
  Postponed: "Postponed",
  Rejected: "Rejected",
  Cancelled: "Cancelled",
};

export const KIND_LABELS: Record<string, string> = {
  FS: "Outage",
  ABN: "Decommissioning",
  IBN: "Commissioning",
  PROJECT: "Project",
};

export const TYPE_LABELS: Record<string, string> = {
  UA: "Substation",
  SS: "Busbar",
  TR: "Transformer",
  SK: "Circuit",
  BEIN: "Leg",
  SKZ: "Section",
  VS: "Junction",
  KUE: "Cable transition",
  END: "Open end",
};

/** The kind of equipment in words. A map may name any type, also one such as "constructor". */
export function typeName(type: string): string {
  return Object.hasOwn(TYPE_LABELS, type) ? TYPE_LABELS[type] : type;
}
