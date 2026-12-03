const finite = (value) => value == null || String(value).trim() === '' || !Number.isFinite(Number(value)) ? null : Number(value);
const normalized = (value) => String(value || '').trim().toUpperCase();
const sum = (values) => {
  if (values.some((value) => value === null)) return null;
  const total = values.reduce((result, value) => result + value, 0);
  return Number.isFinite(total) ? total : null;
};

export function buildDividendForecast(holdings = [], drafts = {}) {
  const groups = new Map();
  const accounts = new Map();
  let unavailableCount = 0;
  for (const holding of holdings) {
    if (normalized(holding.asset_type) === 'CASH') continue;
    const quantity = finite(holding.quantity);
    if (quantity !== null && quantity <= 0) continue;
    const dividend = finite(holding.latest_dividend);
    if (!(dividend > 0 || finite(holding.annual_forward_dividend) > 0)) {
      unavailableCount += 1;
      continue;
    }
    const symbol = normalized(holding.symbol);
    const market = normalized(holding.market);
    const currency = normalized(holding.source_price_currency || holding.currency) || 'CAD';
    const key = JSON.stringify([symbol, market, currency]);
    const accountKey = holding.account_id == null ? holding.account_name : String(holding.account_id);
    accounts.set(accountKey, { key: accountKey, name: holding.account_name });
    if (!groups.has(key)) groups.set(key, { key, symbol, market, currency, description: holding.description,
      dividend, frequency: finite(holding.payments_per_year), members: [] });
    groups.get(key).members.push({ holding, accountKey, quantity, dividend,
      frequency: finite(holding.payments_per_year), fx: finite(holding.fx_to_cad) ?? (currency === 'CAD' ? 1 : null) });
  }

  const rows = [...groups.values()].map((group) => {
    const { dividend, frequency, members } = group;
    const dataValid = dividend > 0 && Number.isInteger(frequency) && frequency > 0 && frequency <= 366
      && members.every((member) => member.dividend === dividend && member.frequency === frequency
        && member.quantity !== null && member.fx > 0);
    const proposedDividend = Object.hasOwn(drafts, group.key) ? finite(drafts[group.key]) : dividend;
    const inputValid = proposedDividend !== null && proposedDividend >= 0;
    let error = !dataValid ? 'Dividend, frequency, shares or exchange rate unavailable or inconsistent.'
      : !inputValid ? 'Enter a dividend of zero or more.' : '';
    const positions = {};
    for (const member of members) {
      if (!positions[member.accountKey]) positions[member.accountKey] = { quantity: 0, current: dataValid ? 0 : null, proposed: !error ? 0 : null };
      const position = positions[member.accountKey];
      position.quantity += member.quantity ?? 0;
      if (position.current !== null) position.current += member.quantity * dividend * frequency * member.fx;
      if (position.proposed !== null) position.proposed += member.quantity * proposedDividend * frequency * member.fx;
    }
    for (const position of Object.values(positions)) {
      if (![position.current, position.proposed].every((value) => value === null || Number.isFinite(value))) {
        if (!Number.isFinite(position.current)) position.current = null;
        if (!Number.isFinite(position.proposed)) position.proposed = null;
        error = 'Dividend calculation is too large.';
      }
      position.change = position.current === null || position.proposed === null ? null : position.proposed - position.current;
    }
    const current = sum(Object.values(positions).map((position) => position.current));
    const proposed = sum(Object.values(positions).map((position) => position.proposed));
    return { ...group, members: undefined, dataValid, proposedDividend, error, positions, current, proposed,
      change: current === null || proposed === null ? null : proposed - current };
  }).sort((a, b) => a.symbol.localeCompare(b.symbol) || a.market.localeCompare(b.market) || a.currency.localeCompare(b.currency));

  const orderedAccounts = [...accounts.values()].sort((a, b) => a.name.localeCompare(b.name));
  for (const account of orderedAccounts) {
    account.current = sum(rows.map((row) => row.positions[account.key]?.current ?? (row.positions[account.key] ? null : 0)));
    account.proposed = sum(rows.map((row) => row.positions[account.key]?.proposed ?? (row.positions[account.key] ? null : 0)));
    account.change = account.current === null || account.proposed === null ? null : account.proposed - account.current;
  }
  const current = sum(rows.map((row) => row.current));
  const proposed = sum(rows.map((row) => row.proposed));
  return { rows, accounts: orderedAccounts, unavailableCount, totals: { current, proposed,
    change: current === null || proposed === null ? null : proposed - current } };
}
