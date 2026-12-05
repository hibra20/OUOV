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
  if (!start && !end) return 'ohne Zeitraum';
  if (!end) return `ab ${showMoment(start!)}`;
  if (!start) return `bis ${showMoment(end)}`;
  return `${showMoment(start)} – ${showMoment(end)}`;
}

export const STATUS_DE: Record<string, string> = {
  Draft: 'Entwurf',
  Requested: 'Beantragt',
  'Under Coordination': 'In Abstimmung',
  Coordinated: 'Abgestimmt',
  Confirmed: 'Bestätigt',
  'In Progress': 'In Durchführung',
  Completed: 'Abgeschlossen',
  Postponed: 'Verschoben',
  Rejected: 'Abgelehnt',
  Cancelled: 'Storniert',
};

export const KIND_DE: Record<string, string> = {
  FS: 'Freischaltung',
  ABN: 'Außerbetriebnahme',
  IBN: 'Inbetriebnahme',
  PROJECT: 'Projekt',
};

export const TYPE_DE: Record<string, string> = {
  UA: 'Umspannanlage',
  SS: 'Sammelschiene',
  TR: 'Transformator',
  SK: 'Stromkreis',
  BEIN: 'Bein',
  SKZ: 'Abschnitt',
  VS: 'Virtuelle Station',
  KUE: 'Kabelübergang',
  END: 'Offenes Ende',
};

/** The kind of equipment in words. A map may name any type, also one such as "constructor". */
export function typeName(type: string): string {
  return Object.hasOwn(TYPE_DE, type) ? TYPE_DE[type] : type;
}
