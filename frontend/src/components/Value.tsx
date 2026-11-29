import type { Availability, Reading } from "../types";

const MISSING: Record<Exclude<Availability, "detected">, string> = {
  unavailable: "Not available",
  unsupported: "Not supported",
  permission_denied: "Permission required",
  collection_error: "Read error",
};

/** Shows a reading, or why it is missing. Never substitutes a value. */
export function Value<T>({ reading, format }: {
  reading: Reading<T> | undefined; format?: (value: T) => string;
}) {
  if (reading && reading.status === "detected" && reading.value !== null) {
    return <>{format ? format(reading.value) : String(reading.value)}</>;
  }
  const status = reading && reading.status !== "detected" ? reading.status : "unavailable";
  return <span className={`missing ${status}`}>{MISSING[status]}</span>;
}
