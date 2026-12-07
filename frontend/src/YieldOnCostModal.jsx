import React, { useEffect, useRef, useState } from 'react';
import { projectYieldOnCost } from './yieldOnCost.js';

export default function YieldOnCostModal({ stock, onClose }) {
  const dialog = useRef(null);
  const stats = stock.stats || {};
  const currency = stock.currency || 'CAD';
  const [investment, setInvestment] = useState('10000');
  const [years, setYears] = useState('10');
  const [growth, setGrowth] = useState(stats.five_year_dividend_growth_pct == null ? '' : Number(stats.five_year_dividend_growth_pct).toFixed(2));
  const [drip, setDrip] = useState(false);
  const [priceGrowth, setPriceGrowth] = useState('0');
  useEffect(() => {
    const element = dialog.current;
    element.showModal();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { element.close(); document.body.style.overflow = previousOverflow; };
  }, []);
  const money = (value) => new Intl.NumberFormat('en-CA', { style: 'currency', currency, maximumFractionDigits: 2 }).format(value);
  const percent = (value) => value == null ? 'n/a' : `${Number(value).toFixed(2)}%`;
  let rows = [];
  let error = '';
  try {
    rows = projectYieldOnCost({ investment, years: Number(years), price: stats.current_price,
      dividend: stats.latest_dividend, frequency: stats.payments_per_year, growth, drip, priceGrowth });
  } catch (failure) { error = failure.message; }
  return (
    <dialog ref={dialog} className="yield-forecast-dialog" aria-labelledby="yield-forecast-title"
      onCancel={onClose} onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="modal-panel yield-forecast-panel">
        <div className="modal-heading">
          <div><h2 id="yield-forecast-title">{stock.yahoo_symbol} yield on cost</h2>
            <p>Forecast dividend income on your original investment · {currency}</p></div>
          <button type="button" className="quiet-button" onClick={onClose}>Close</button>
        </div>
        <div className="yield-forecast-baseline">
          <span>Current price <strong>{stats.current_price == null ? 'n/a' : money(stats.current_price)}</strong></span>
          <span>Forward yield <strong>{percent(stats.forward_yield_pct)}</strong></span>
          <span>Dividend / payment <strong>{stats.latest_dividend == null ? 'n/a' : money(stats.latest_dividend)}</strong> ({stats.payments_per_year || 0}/year)</span>
          <span>Historical growth <strong>{percent(stats.five_year_dividend_growth_pct)}</strong></span>
        </div>
        <div className="modal-form yield-forecast-inputs">
          <label><span>Investment amount ({currency})</span><input autoFocus type="number" min="0.01" step="any" value={investment} onChange={(event) => setInvestment(event.target.value)} /></label>
          <label><span>Forecast years</span><input type="number" min="1" max="50" step="1" value={years} onChange={(event) => setYears(event.target.value)} /></label>
          <label><span>Annual dividend growth (%)</span><input type="number" step="0.01" value={growth} onChange={(event) => setGrowth(event.target.value)} onBlur={() => { if (growth !== '' && Number.isFinite(Number(growth))) setGrowth(Number(growth).toFixed(2)); }} /></label>
          <label className="checkbox-row modal-checkbox"><input type="checkbox" checked={drip} onChange={(event) => setDrip(event.target.checked)} />Reinvest dividends (DRIP)</label>
          {drip && <label><span>Annual share-price growth (%)</span><input type="number" min="-99.99" max="100" step="any" value={priceGrowth} onChange={(event) => setPriceGrowth(event.target.value)} /></label>}
        </div>
        {stats.five_year_dividend_growth_pct == null && <p className="row-sub">Historical growth is unavailable. Enter a dividend growth assumption to forecast.</p>}
        {error ? <p className="message error" role="status">{error}</p> : <>
          <p className="yield-forecast-result">After {years} years: <strong>{money(rows.at(-1).income)}/year</strong> · <strong>{percent(rows.at(-1).yieldOnCost)} yield on cost</strong></p>
          <div className="table-wrap yield-forecast-table" tabIndex="0" aria-label="Yearly yield on cost forecast">
            <table><thead><tr><th>Year</th><th className="numeric">Shares</th><th className="numeric">Annual dividend / share</th><th className="numeric">Annual income</th><th className="numeric">Yield on cost</th></tr></thead>
              <tbody>{rows.map((row) => <tr key={row.year}><td>{row.year === 0 ? 'Today' : row.year}</td><td className="numeric">{row.shares.toLocaleString('en-CA', { maximumFractionDigits: 4 })}</td><td className="numeric">{money(row.annualDividend)}</td><td className="numeric">{money(row.income)}</td><td className="numeric">{percent(row.yieldOnCost)}</td></tr>)}</tbody>
            </table>
          </div>
        </>}
      </section>
    </dialog>
  );
}
