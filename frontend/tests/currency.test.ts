import assert from "node:assert/strict";
import test from "node:test";
import {
  bpsToPercentInput,
  buildUpiDeepLink,
  formatPaise,
  isValidUpiId,
  MAX_AMOUNT_PAISE,
  paiseToRupeesInput,
  percentToBps,
  rupeesToPaise,
} from "../src/utils/currency.ts";

test("rupeesToPaise parses valid inputs and rejects overflow/malformed strings", () => {
  assert.equal(rupeesToPaise("100"), 10000);
  assert.equal(rupeesToPaise("12.5"), 1250);
  assert.equal(rupeesToPaise("0.01"), 1);
  assert.equal(rupeesToPaise(" 45.99 "), 4599);

  assert.equal(rupeesToPaise(""), null);
  assert.equal(rupeesToPaise("-10"), null);
  assert.equal(rupeesToPaise("10.123"), null);
  assert.equal(rupeesToPaise("abc"), null);
  assert.equal(rupeesToPaise("1000000000001"), null); // > MAX_AMOUNT_PAISE (10^12 rupees)
  assert.equal(rupeesToPaise(String(MAX_AMOUNT_PAISE / 100)), MAX_AMOUNT_PAISE);
});

test("paiseToRupeesInput and formatPaise format currency deterministically", () => {
  assert.equal(paiseToRupeesInput(10005), "100.05");
  assert.equal(formatPaise(0), "₹0.00");
  assert.equal(formatPaise(125000, true), "+₹1,250.00");
  assert.equal(formatPaise(-5050, true), "-₹50.50");
});

test("percentToBps and bpsToPercentInput enforce 0..10000 bps", () => {
  assert.equal(percentToBps("33.34"), 3334);
  assert.equal(percentToBps("100"), 10000);
  assert.equal(percentToBps("100.01"), null);
  assert.equal(percentToBps("12.345"), null);
  assert.equal(bpsToPercentInput(3333), "33.33");
});

test("isValidUpiId validates VPA strings and buildUpiDeepLink encodes params cleanly", () => {
  assert.equal(isValidUpiId("jaswanth@okaxis"), true);
  assert.equal(isValidUpiId("alice.2026@upi"), true);
  assert.equal(isValidUpiId("invalid-upi"), false);
  assert.equal(isValidUpiId("bad spaces@upi"), false);
  assert.equal(isValidUpiId("@bank"), false);

  const link = buildUpiDeepLink({
    payeeUpiId: " jaswanth@okaxis ",
    payeeName: "Jaswanth Sai",
    amountPaise: 12550,
    note: "HostelSplit: Mess",
  });
  assert.ok(link.startsWith("upi://pay?"));
  assert.ok(link.includes("pa=jaswanth%40okaxis"));
  assert.ok(link.includes("am=125.50"));
  assert.ok(link.includes("cu=INR"));
});
