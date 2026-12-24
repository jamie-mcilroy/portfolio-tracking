import test from "node:test";
import assert from "node:assert/strict";
import { amount, compactDollars, dollars } from "./currency.js";

test("dollar values, per-share costs and chart labels display cents", () => {
  assert.equal(dollars.format(0), "$0.00");
  assert.equal(dollars.format(1238.4), "$1,238.40");
  assert.equal(dollars.format(-12.345), "-$12.35");
  assert.equal(amount.format(586.0792), "586.08");
  assert.equal(amount.format(5.6582), "5.66");
  assert.equal(compactDollars.format(1500000), "$1.50M");
});
