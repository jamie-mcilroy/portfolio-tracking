const finite = (value) => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value));

// Income is a forward annual run rate at each investment anniversary.
export function projectYieldOnCost({ investment, years, price, dividend, frequency, growth, drip = false, priceGrowth = 0 }) {
  if (!finite(investment) || Number(investment) <= 0) throw new Error('Enter an investment amount greater than zero.');
  if (!Number.isInteger(years) || years < 1 || years > 50) throw new Error('Enter a whole number of years from 1 to 50.');
  if (!finite(price) || Number(price) <= 0 || !finite(dividend) || Number(dividend) <= 0
    || !Number.isInteger(frequency) || frequency < 1 || frequency > 366)
    throw new Error('Current price, dividend and payment frequency are required for this forecast.');
  if (!finite(growth) || Number(growth) <= -100) throw new Error('Enter dividend growth greater than −100%.');
  if (drip && (!finite(priceGrowth) || Number(priceGrowth) <= -100 || Number(priceGrowth) > 100))
    throw new Error('Enter share-price growth greater than −100% and at most 100%.');
  const principal = Number(investment);
  const annualDividend = Number(dividend) * frequency;
  let shares = principal / Number(price);
  const rows = [];
  for (let year = 0; year <= years; year += 1) {
    if (drip && year > 0) {
      for (let payment = 1; payment <= frequency; payment += 1) {
        const elapsed = year - 1 + payment / frequency;
        const paymentPrice = Number(price) * (1 + Number(priceGrowth) / 100) ** elapsed;
        const paymentDividend = Number(dividend) * (1 + Number(growth) / 100) ** elapsed;
        shares += shares * paymentDividend / paymentPrice;
      }
    }
    const dividendPerYear = annualDividend * (1 + Number(growth) / 100) ** year;
    const income = shares * dividendPerYear;
    const yieldOnCost = income / principal * 100;
    if (![shares, dividendPerYear, income, yieldOnCost].every(Number.isFinite))
      throw new Error('These assumptions exceed the forecast range. Reduce the growth rate or number of years.');
    rows.push({ year, shares, annualDividend: dividendPerYear, income, yieldOnCost });
  }
  return rows;
}
