import test from 'node:test';
import assert from 'node:assert/strict';
import { familyCsv } from './familyImport.js';

test("Book Value uploads strip personal header rows and retain the financial summary", () => {
  const body = '"Securities held in","Closing value of securities","Book value of securities","Gain/loss $"\r\nCAD,100,80,20';
  assert.equal(familyCsv('\uFEFF"Private reference"\r\n"Private name"\r\n' + body), body);
  assert.equal(familyCsv(body), body);
  assert.throws(() => familyCsv('Private reference\nAsset type,Currency held in,Symbol,Market'));
  assert.equal(familyCsv('Security,Qty.,Average Cost (CAD)'), 'Security,Qty.,Average Cost (CAD)');
});
