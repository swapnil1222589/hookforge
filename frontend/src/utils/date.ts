/**
 * Parse an ISO timestamp returned by the backend as UTC (even if SQLite omitted 'Z')
 * and format it in the user's local browser timezone.
 */
export function parseUtcDate(value: string | Date): Date {
  if (value instanceof Date) return value;
  const trimmed = value.trim();
  const hasTz = /(?:Z|[+-]\d{2}:\d{2})$/i.test(trimmed);
  return new Date(hasTz ? trimmed : `${trimmed}Z`);
}

export function formatLocalDateTime(value: string | Date): string {
  return parseUtcDate(value).toLocaleString();
}

export function formatLocalTime(value: string | Date): string {
  return parseUtcDate(value).toLocaleTimeString();
}

export function formatLocalDate(value: string | Date): string {
  return parseUtcDate(value).toLocaleDateString();
}
