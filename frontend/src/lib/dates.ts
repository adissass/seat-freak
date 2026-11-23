function offsetMinutes(at: number, zone: string) {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: zone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).formatToParts(new Date(at));
  const get = (type: string) => Number(parts.find((p) => p.type === type)!.value);
  const local = Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"));
  return (local - at) / 60000;
}

/** ISO instant for local midnight of `day` (YYYY-MM-DD) plus `addDays`, in `zone`. */
export function zonedDayStart(day: string, zone: string, addDays = 0) {
  const [year, month, date] = day.split("-").map(Number);
  const wall = Date.UTC(year, month - 1, date + addDays);
  let at = wall - offsetMinutes(wall, zone) * 60000;
  at = wall - offsetMinutes(at, zone) * 60000;
  return new Date(at).toISOString();
}
