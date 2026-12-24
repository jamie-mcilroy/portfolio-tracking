import test from "node:test";
import assert from "node:assert/strict";
import { bookAllocation } from "./bookAllocation.js";

const book = {
  positions: [{symbol: "CASH", market: "CDN", value: 20}, {symbol: "ABC", market: "US", value: 60}],
  totals: {value: 80}, cash: 20,
};

test("weights use portfolio value and distinguish the CASH ETF from cash", () => {
  const rows = bookAllocation(book);
  assert.deepEqual(rows.map(r => r.percent), [60, 20, 20]);
  assert.deepEqual(rows.map(r => r.label), ["ABC · US", "CASH · CA", "Cash balance"]);
  assert.equal(book.positions[0].symbol, "CASH");
});

test("cash edits, unknown cash and empty books", () => {
  assert.equal(bookAllocation({...book, cash: 120})[0].percent, 60);
  assert.deepEqual(bookAllocation({...book, cash: null}).map(r => r.percent), [75, 25]);
  assert.deepEqual(bookAllocation({positions: [], totals: {value: 0}, cash: 0}), []);
});
