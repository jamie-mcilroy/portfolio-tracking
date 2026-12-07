import assert from 'node:assert/strict';
import test from 'node:test';
import { projectYieldOnCost } from './yieldOnCost.js';

const base = { investment: 10000, years: 10, price: 100, dividend: 1, frequency: 4, growth: 5 };
const close = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-8, `${actual} != ${expected}`);

test('no DRIP: current yield and anniversary income compound dividend growth with fixed shares', () => {
  const rows = projectYieldOnCost(base);
  assert.equal(rows.length, 11);
  assert.equal(rows[0].income, 400);
  assert.equal(rows[0].yieldOnCost, 4);
  close(rows[10].income, 400 * 1.05 ** 10);
  close(rows[10].yieldOnCost, 4 * 1.05 ** 10);
  assert.ok(rows.every((row) => row.shares === 100));
});

test('quarterly DRIP compounds at each payment and keeps the original investment denominator', () => {
  const last = projectYieldOnCost({ ...base, growth: 0, drip: true }).at(-1);
  close(last.shares, 100 * 1.01 ** 40);
  close(last.income, last.shares * 4);
  close(last.yieldOnCost, last.income / 10000 * 100);
});

test('monthly DRIP includes subsequent payments on fractional shares', () => {
  const last = projectYieldOnCost({ ...base, investment: 10050, dividend: 0.5, frequency: 12, growth: 0, drip: true, years: 1 }).at(-1);
  close(last.shares, 100.5 * 1.005 ** 12);
});

test('DRIP uses growing dividends and payment-time share prices', () => {
  const last = projectYieldOnCost({ ...base, years: 1, frequency: 2, growth: 21, drip: true, priceGrowth: 44 }).at(-1);
  const shares = 100 * (1 + 1.1 / 120) * (1 + 1.21 / 144);
  close(last.shares, shares);
  close(last.income, shares * 2 * 1.21);
  const flatPrice = projectYieldOnCost({ ...base, drip: true }).at(-1);
  const risingPrice = projectYieldOnCost({ ...base, drip: true, priceGrowth: 10 }).at(-1);
  assert.ok(flatPrice.shares > risingPrice.shares);
});

test('negative and zero growth, investment scaling, and no DRIP price independence', () => {
  close(projectYieldOnCost({ ...base, growth: -10 }).at(-1).income, 400 * 0.9 ** 10);
  assert.equal(projectYieldOnCost({ ...base, growth: 0 }).at(-1).income, 400);
  const doubled = projectYieldOnCost({ ...base, investment: 20000 }).at(-1);
  close(doubled.income, 2 * projectYieldOnCost(base).at(-1).income);
  close(doubled.yieldOnCost, projectYieldOnCost(base).at(-1).yieldOnCost);
  assert.deepEqual(projectYieldOnCost({ ...base, priceGrowth: 50 }), projectYieldOnCost(base));
});

test('invalid inputs and missing data cannot silently produce a forecast', () => {
  for (const invalid of [{ investment: '' }, { investment: -1 }, { years: 0 }, { years: 51 }, { years: 1.5 },
    { price: null }, { price: 0 }, { dividend: null }, { dividend: 0 }, { frequency: 0 }, { frequency: 2.5 },
    { growth: null }, { growth: '' }, { growth: -100 }, { growth: Infinity },
    { drip: true, priceGrowth: '' }, { drip: true, priceGrowth: -100 }, { drip: true, priceGrowth: 101 },
    { growth: 1e308 }]) {
    assert.throws(() => projectYieldOnCost({ ...base, ...invalid }));
  }
});
