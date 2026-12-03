import assert from 'node:assert/strict';
import test from 'node:test';
import { buildDividendForecast } from './dividendForecast.js';

const holding = (overrides = {}) => ({ symbol: 'TD', market: 'CDN', currency: 'CAD', asset_type: 'Stock',
  description: 'Toronto-Dominion Bank', quantity: 100, latest_dividend: 1, payments_per_year: 4,
  annual_forward_dividend: 4, fx_to_cad: 1, account_id: 1, account_name: 'Jamie RRSP', ...overrides });
const close = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-8, `${actual} != ${expected}`);

test('quarterly increase applies to each account and reconciles to portfolio income', () => {
  const holdings = [holding(), holding({ quantity: 250, account_id: 2, account_name: 'Michelle RRSP' })];
  const before = buildDividendForecast(holdings);
  const forecast = buildDividendForecast(holdings, { [before.rows[0].key]: '1.05' });
  assert.equal(forecast.rows.length, 1);
  assert.equal(forecast.accounts.length, 2);
  close(forecast.rows[0].positions['1'].change, 20);
  close(forecast.rows[0].positions['2'].change, 50);
  close(forecast.totals.current, 1400);
  close(forecast.totals.proposed, 1470);
  close(forecast.totals.change, 70);
  close(forecast.accounts.reduce((sum, account) => sum + account.change, 0), forecast.totals.change);
  assert.equal(holdings[0].latest_dividend, 1);
});

test('multiple edits, monthly USD dividends and duplicate fractional positions use each position FX rate', () => {
  const holdings = [holding(), holding({ quantity: 0.5 }),
    holding({ symbol: 'USDSTOCK', market: 'US', currency: 'USD', quantity: 10, latest_dividend: 0.5,
      payments_per_year: 12, annual_forward_dividend: 8.4, fx_to_cad: 1.4 }),
    holding({ symbol: 'USDSTOCK', market: 'US', currency: 'USD', quantity: 20, latest_dividend: 0.5,
      payments_per_year: 12, annual_forward_dividend: 8.1, fx_to_cad: 1.35, account_id: 2, account_name: 'Michelle TFSA' })];
  const original = structuredClone(holdings);
  const before = buildDividendForecast(holdings);
  const edits = Object.fromEntries(before.rows.map((row) => [row.key, row.symbol === 'TD' ? '1.1' : '0.6']));
  const forecast = buildDividendForecast(holdings, edits);
  close(forecast.rows.find((row) => row.symbol === 'TD').positions['1'].quantity, 100.5);
  close(forecast.totals.change, 100.5 * 0.1 * 4 + (10 * 1.4 + 20 * 1.35) * 0.1 * 12);
  close(forecast.totals.change, forecast.accounts.reduce((total, account) => total + account.change, 0));
  assert.deepEqual(holdings, original);
});

test('same ticker in different markets or currencies stays separate', () => {
  const result = buildDividendForecast([holding(), holding({ market: 'US', currency: 'USD', fx_to_cad: 1.4 }),
    holding({ currency: 'USD', fx_to_cad: 1.4 })]);
  assert.equal(result.rows.length, 3);
  assert.equal(new Set(result.rows.map((row) => row.key)).size, 3);
});

test('zero models suspension, cuts are negative and resetting restores the baseline', () => {
  const holdings = [holding()];
  const key = buildDividendForecast(holdings).rows[0].key;
  assert.equal(buildDividendForecast(holdings, { [key]: '0' }).totals.change, -400);
  assert.equal(buildDividendForecast(holdings, { [key]: '0.75' }).totals.change, -100);
  assert.deepEqual(buildDividendForecast(holdings, {}).totals, { current: 400, proposed: 400, change: 0 });
});

test('invalid proposed dividends preserve current income and make proposed totals unavailable', () => {
  const holdings = [holding()];
  const key = buildDividendForecast(holdings).rows[0].key;
  for (const invalid of ['', ' ', '-0.1', 'abc', 'Infinity', '1e999', '1e308']) {
    const result = buildDividendForecast(holdings, { [key]: invalid });
    assert.ok(result.rows[0].error, invalid);
    assert.equal(result.totals.proposed, null, invalid);
    assert.equal(result.totals.change, null, invalid);
    assert.equal(result.totals.current, 400);
  }
});

test('missing data and inconsistent dividends never silently produce zero impacts', () => {
  for (const overrides of [{ quantity: null }, { payments_per_year: 0 }, { payments_per_year: 2.5 },
    { latest_dividend: null }, { currency: 'USD', fx_to_cad: null }, { fx_to_cad: 0 }]) {
    const result = buildDividendForecast([holding(overrides)]);
    assert.equal(result.rows.length, 1);
    assert.equal(result.rows[0].dataValid, false);
    assert.equal(result.totals.change, null);
  }
  const inconsistent = buildDividendForecast([holding(), holding({ latest_dividend: 1.1 })]);
  assert.equal(inconsistent.rows[0].dataValid, false);
  assert.equal(inconsistent.totals.change, null);
});

test('cash, closed positions and non-dividend holdings are excluded; empty portfolios work', () => {
  const result = buildDividendForecast([holding({ asset_type: 'Cash' }), holding({ quantity: 0 }),
    holding({ quantity: -10 }), holding({ latest_dividend: null, annual_forward_dividend: 0 })]);
  assert.equal(result.rows.length, 0);
  assert.equal(result.accounts.length, 0);
  assert.equal(result.unavailableCount, 1);
  assert.deepEqual(buildDividendForecast().totals, { current: 0, proposed: 0, change: 0 });
});

test('unheld stocks do not affect an account total and IDs preserve accounts with equal names', () => {
  const holdings = [holding(), holding({ symbol: 'OTHER', account_id: 2 })];
  const before = buildDividendForecast(holdings);
  const key = before.rows.find((row) => row.symbol === 'TD').key;
  const after = buildDividendForecast(holdings, { [key]: '2' });
  assert.equal(after.accounts.length, 2);
  assert.equal(after.accounts.find((account) => account.key === '1').change, 400);
  assert.equal(after.accounts.find((account) => account.key === '2').change, 0);
});
