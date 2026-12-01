/** Format integer paise into Indian Rupee currency display (e.g. ₹14,820.00). */
export function formatInrFromPaise(paise: number, showDecimals = true): string {
  const inr = paise / 100;
  return `₹${inr.toLocaleString("en-IN", {
    minimumFractionDigits: showDecimals ? 2 : 0,
    maximumFractionDigits: showDecimals ? 2 : 0,
  })}`;
}

/** Convert integer paise into plain editable decimal string (e.g. 148200 -> "1482.00"). */
export function paiseToInput(paise: number | null | undefined): string {
  if (paise === null || paise === undefined) return "";
  return (paise / 100).toFixed(2);
}

/** Parse INR decimal string safely into integer paise, returning null when blank or invalid. */
export function inputToPaise(raw: string): number | null {
  const clean = raw.trim();
  if (!clean) return null;
  const parsed = Number(clean);
  if (!Number.isFinite(parsed) || parsed < 0) return null;
  return Math.round(parsed * 100);
}

export function formatShortDate(isoOrDate: string | null | undefined): string {
  if (!isoOrDate) return "—";
  const parsed = new Date(isoOrDate);
  if (Number.isNaN(parsed.getTime())) return isoOrDate;
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}
