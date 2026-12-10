/** Indian 15-character GSTIN format and Mod-36 checksum validator. */

const GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const GSTIN_REGEX = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

export function isValidGstin(raw?: string | null): boolean {
  if (!raw) return false;
  const code = raw.trim().toUpperCase();
  if (!GSTIN_REGEX.test(code)) return false;

  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const val = GSTIN_CHARS.indexOf(code[i]);
    if (val < 0) return false;
    const factor = i % 2 === 0 ? 1 : 2;
    const prod = val * factor;
    sum += Math.floor(prod / 36) + (prod % 36);
  }
  const checkIdx = (36 - (sum % 36)) % 36;
  return code[14] === GSTIN_CHARS[checkIdx];
}
