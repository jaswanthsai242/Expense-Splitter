/**
 * Pure UI helpers for smart expense category emojis, deterministic avatars, and date grouping.
 */

const CATEGORY_RULES: { keywords: string[]; emoji: string; label: string }[] = [
  { keywords: ["chai", "tea", "coffee", "tapri", "nescafe", "latte"], emoji: "☕", label: "Chai & Coffee" },
  { keywords: ["maggi", "noodle", "snack", "samosa", "burger", "pizza", "biryani", "momos", "food", "dinner", "lunch", "breakfast", "mess", "canteen", "eat"], emoji: "🍽️", label: "Food & Mess" },
  { keywords: ["auto", "rickshaw", "cab", "uber", "ola", "bus", "train", "petrol", "fuel", "trip", "travel", "ticket"], emoji: "🛺", label: "Travel & Rides" },
  { keywords: ["grocery", "groceries", "blinkit", "zepto", "instamart", "milk", "fruit", "mart", "water", "bottle"], emoji: "🛒", label: "Groceries" },
  { keywords: ["wifi", "internet", "rent", "room", "electricity", "bill", "recharge", "laundry"], emoji: "🏠", label: "Hostel & Bills" },
  { keywords: ["movie", "cinema", "game", "party", "cake", "treat", "celebration"], emoji: "🎉", label: "Hangout" },
  { keywords: ["print", "stationery", "book", "pen", "lab", "photocopy", "xerox"], emoji: "📚", label: "Academics" },
];

export function getExpenseCategory(title: string): { emoji: string; label: string } {
  const lower = title.toLowerCase();
  for (const rule of CATEGORY_RULES) {
    if (rule.keywords.some((kw) => lower.includes(kw))) {
      return { emoji: rule.emoji, label: rule.label };
    }
  }
  return { emoji: "🧾", label: "Expense" };
}

const AVATAR_PALETTES = [
  "bg-emerald-100 text-emerald-800 border-emerald-200",
  "bg-indigo-100 text-indigo-800 border-indigo-200",
  "bg-amber-100 text-amber-800 border-amber-200",
  "bg-rose-100 text-rose-800 border-rose-200",
  "bg-cyan-100 text-cyan-800 border-cyan-200",
  "bg-violet-100 text-violet-800 border-violet-200",
];

export function getAvatarInfo(name: string, idSeed?: string): { initials: string; colorClass: string } {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const initials =
    parts.length >= 2
      ? `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
      : (parts[0]?.slice(0, 2) ?? "?").toUpperCase();

  const seed = idSeed || name;
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  const colorClass = AVATAR_PALETTES[hash % AVATAR_PALETTES.length];
  return { initials, colorClass };
}

export function getMonthHeader(isoDate: string): string {
  return new Date(isoDate)
    .toLocaleDateString("en-IN", { month: "long", year: "numeric" })
    .toUpperCase();
}

export function getShortDateParts(isoDate: string): { month: string; day: string } {
  const d = new Date(isoDate);
  return {
    month: d.toLocaleDateString("en-IN", { month: "short" }).toUpperCase(),
    day: String(d.getDate()).padStart(2, "0"),
  };
}
