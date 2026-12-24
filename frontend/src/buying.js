// Owner-occupied purchase, traditional down payment, monthly payments in CAD.
export const terms = ['fixed1', 'fixed3', 'fixed5', 'variable1', 'variable3', 'variable5'];
export const termLabel = key => key.slice(-1) + '-year ' + key.slice(0, -1);
const cents = value => Math.round(value * 100) / 100;
const valid = v => v !== '' && v != null && Number.isFinite(Number(v)) && Number(v) >= 0;

export function minimumDown(price) {
  const minimum = price >= 1500000 ? price * .20
    : Math.min(price, 500000) * .05 + Math.max(0, price - 500000) * .10;
  return Math.ceil(minimum * 100 - 1e-6) / 100;
}

export function mortgagePayment(loan, rate, years, variable) {
  const r = variable ? rate / 1200 : Math.expm1(Math.log1p(rate / 200) / 6);
  return r ? loan * r / -Math.expm1(-years * 12 * Math.log1p(r)) : loan / (years * 12);
}

export function purchase(price, down, terms, expenses) {
  const { years, finance, eligible, rate, variable } = terms;
  if (!valid(price) || +price <= 0 || +price > 1e10) throw Error('Enter a positive purchase price.');
  if (!valid(down) || +down > +price) throw Error('Check the down payment against the purchase price.');
  if (![expenses.tax, expenses.fee, expenses.insurance, expenses.utilities].every(valid))
    throw Error('Complete taxes, fees, insurance and utilities. Enter 0 where none apply.');
  if (!valid(years) || !Number.isInteger(+years) || years < 5 || years > 30)
    throw Error('Use 5 to 30 whole years.');
  const loan = cents(price - down);
  if (loan && (!valid(rate) || +rate > 100)) throw Error('Enter a valid rate or select another term.');
  if (+down < minimumDown(price)) throw Error('Down payment below minimum.');
  const insured = down * 100 < price * 20;
  if (insured && years > 25 && !eligible) throw Error('Confirm 30-year eligibility or choose 25 years.');
  const premiumPct = !insured ? 0 :
    (down * 100 >= price * 15 ? 2.8 : down * 100 >= price * 10 ? 3.1 : 4) + (years > 25 ? .2 : 0);
  const premium = cents(loan * premiumPct / 100);
  const principal = cents(loan + (finance ? premium : 0));
  const payment = principal ? mortgagePayment(principal, +rate, +years, variable) : 0;
  const tax = expenses.tax / 12;
  const total = payment + tax + Number(expenses.fee) + Number(expenses.insurance) + Number(expenses.utilities);
  return { principal, payment, premium, premiumPct, tax, total, upfront: +down + (finance ? 0 : premium) };
}

// Hold cash down and the property's operating costs constant. Use the forward
// model at each step so insurance thresholds and minimums apply in both modes.
export function maxPrice(budget, down, terms, expenses) {
  if (!valid(budget) || !valid(down) || +down <= 0 || !valid(terms.rate) || +terms.rate > 100) return null;
  const fits = n => {
    try { return purchase(n / 100, down, terms, expenses).total <= +budget; }
    catch { return false; }
  };
  let low = Math.round(down * 100), high = Math.min(1e12, low * 20);
  if (!fits(low)) return null;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (fits(mid)) low = mid;
    else high = mid - 1;
  }
  return low / 100;
}

export function modelHome(home, settings, rates) {
  const price = Number(home.price);
  const down = !valid(settings.down) || (settings.mode === 'percent' && !valid(home.price))
    ? null : cents(settings.mode === 'percent' ? price * settings.down / 100 : Number(settings.down));
  const costs = { ...home, insurance: settings.insurance };
  const options = {};
  for (const key of terms) {
    const loan = { ...settings, rate: rates[key], variable: key.startsWith('variable') };
    try { options[key] = purchase(home.price, down, loan, costs); }
    catch (e) { options[key] = { error: e.message }; }
  }
  const selected = options[settings.term];
  const loan = { ...settings, rate: rates[settings.term], variable: settings.term.startsWith('variable') };
  const maximum = settings.mode === 'percent' && +settings.down > 100 ? null :
    maxPrice(settings.budget, down, loan, costs);
  return { down, minimum: price > 0 ? minimumDown(price) : null, options, selected, maximum };
}

export const utilityDefaults = { Heat: 60, Electricity: 60, Water: 30 };

export function initialUtilities(listing) {
  const included = listing.condo_fee_inclusions || {};
  return Object.fromEntries(Object.entries(utilityDefaults).map(([name, cost]) => {
    const covered = name === 'Water'
      ? listing.condo_fee_includes?.some(text => /^water( and sewer)?$/i.test(text.trim()))
      : included[name.toLowerCase()];
    return [name, covered ? 0 : cost];
  }));
}
