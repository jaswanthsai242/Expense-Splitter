/**
 * String-based integer paise & basis-point helpers (zero floating-point arithmetic).
 */

export const MAX_AMOUNT_PAISE = 100_000_000_000_000;
const UPI_VPA_REGEX = /^[a-zA-Z0-9._-]{2,256}@[a-zA-Z0-9.-]{2,64}$/;

export function isValidUpiId(raw: string): boolean {
  const trimmed = raw.trim();
  return trimmed.length <= 120 && UPI_VPA_REGEX.test(trimmed);
}

export function rupeesToPaise(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(trimmed);
  if (!match) return null;

  const whole = Number(match[1]);
  const frac = Number((match[2] ?? "").padEnd(2, "0"));
  const paise = whole * 100 + frac;

  if (!Number.isSafeInteger(paise) || paise > MAX_AMOUNT_PAISE) return null;
  return paise;
}

export function paiseToRupeesInput(paise: number): string {
  const abs = Math.abs(paise);
  const whole = Math.trunc(abs / 100);
  const rem = abs % 100;
  return `${whole}.${String(rem).padStart(2, "0")}`;
}

export function formatPaise(paise: number, showSign = false): string {
  const abs = Math.abs(paise);
  const whole = Math.trunc(abs / 100);
  const rem = abs % 100;
  const formattedWhole = whole.toLocaleString("en-IN");
  const sign = paise < 0 ? "-" : showSign && paise > 0 ? "+" : "";
  return `${sign}₹${formattedWhole}.${String(rem).padStart(2, "0")}`;
}

export function percentToBps(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(trimmed);
  if (!match) return null;

  const whole = Number(match[1]);
  const frac = Number((match[2] ?? "").padEnd(2, "0"));
  const bps = whole * 100 + frac;

  if (!Number.isSafeInteger(bps) || bps < 0 || bps > 10_000) return null;
  return bps;
}

export function bpsToPercentInput(bps: number): string {
  const whole = Math.trunc(bps / 100);
  const rem = bps % 100;
  return `${whole}.${String(rem).padStart(2, "0")}`;
}

export function buildUpiDeepLink(params: {
  payeeUpiId: string;
  payeeName: string;
  amountPaise: number;
  note: string;
}): string {
  const query = new URLSearchParams({
    pa: params.payeeUpiId.trim(),
    pn: params.payeeName,
    am: paiseToRupeesInput(params.amountPaise),
    cu: "INR",
    tn: params.note,
  });
  return `upi://pay?${query.toString()}`;
}
