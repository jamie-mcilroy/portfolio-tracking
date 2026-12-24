import test from 'node:test';
import assert from 'node:assert/strict';
import { purchase, minimumDown, mortgagePayment, maxPrice, modelHome, initialUtilities } from './buying.js';

const settings = {years:25, finance:true, eligible:false, rate:4.5, variable:false};
const expenses = {tax:3000, fee:450, insurance:125, utilities:150};

test('monthly payment and monthly operating expenses', () => {
  const example = purchase(430000,86000,settings,expenses);
  assert.equal(example.payment.toFixed(2), '1903.95');
  assert.equal(example.total.toFixed(2), '2878.95');
  assert.equal(example.premium,0);
  assert.equal(mortgagePayment(300000,0,25,false),1000);
  assert.equal(mortgagePayment(300000,6,25,true).toFixed(2),'1932.90');
  assert.equal(purchase(430000,430000,settings,expenses).total,975);
});

test('minimum down payment, premium bands and 30-year eligibility', () => {
  assert.equal(minimumDown(500000),25000);
  assert.equal(minimumDown(800000),55000);
  assert.equal(minimumDown(1500000),300000);
  assert.throws(() => purchase(800000,54999,settings,expenses));
  for (const [down,premium] of [[25000,19000],[50000,13950],[75000,11900],[100000,0]]) {
    const plan = purchase(500000,down,settings,expenses);
    assert.equal(plan.premium,premium);
    assert.equal(plan.principal,500000-down+premium);
    const upfront = purchase(500000,down,{...settings,finance:false},expenses);
    assert.equal(upfront.upfront,down+premium);
    assert.equal(upfront.principal,500000-down);
  }
  assert.throws(() => purchase(500000,25000,{...settings,years:30},expenses));
  assert.equal(purchase(500000,25000,{...settings,years:30,eligible:true},expenses).premium,19950);
});

test('reverse estimate stays within monthly budget and respects cash limits', () => {
  for (const budget of [1000, 2500, 3200, 5000]) {
    const price = maxPrice(budget,80000,settings,expenses);
    assert.ok(purchase(price,80000,settings,expenses).total <= budget);
    assert.ok(purchase(price+.01,80000,settings,expenses).total > budget);
  }
  assert.equal(maxPrice(9999,25000,settings,expenses),500000);
  assert.equal(maxPrice(500,80000,settings,expenses),null);
});

test('both input modes, missing data and lender override', () => {
  const h = {...expenses,price:430000};
  const s = {...settings,insurance:125,mode:'percent',down:20,term:'fixed5',budget:3000};
  const a = modelHome(h,s,{fixed5:4.5});
  const b = modelHome(h,{...s,mode:'cash',down:86000},{fixed5:4.5,variable3:4});
  assert.equal(a.down,86000);
  assert.deepEqual(a.selected,b.selected);
  assert.ok(a.options.variable3.error);
  assert.ok(b.options.variable3.total > 0);
  assert.ok(modelHome({...h,tax:''},s,{fixed5:4.5}).selected.error);
  assert.equal(modelHome(h,{...s,down:''},{fixed5:4.5}).maximum,null);
  assert.deepEqual(initialUtilities({condo_fee_inclusions:{heat:true},condo_fee_includes:['Water']}),
    {Heat:0,Electricity:60,Water:0});
});
