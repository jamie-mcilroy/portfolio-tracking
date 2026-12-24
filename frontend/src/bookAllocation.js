export function bookAllocation({ positions, cash, totals }) {
  const total = totals.value + (cash ?? 0);
  if (!(total > 0)) return [];
  const rows = positions.map(({ symbol, market, value }) => ({
    label: symbol + (market === "US" ? " · US" : " · CA"), value,
  }));
  if (cash != null) rows.push({ label: "Cash balance", cash: true, value: cash });
  return rows.sort((a, b) => b.value - a.value)
    .map(row => ({ ...row, percent: row.value / total * 100 }));
}
