import React, { useMemo } from 'react';
import { buildDividendForecast } from './dividendForecast.js';

const money = new Intl.NumberFormat('en-CA', { style: 'currency', currency: 'CAD', maximumFractionDigits: 2 });
const shares = new Intl.NumberFormat('en-CA', { maximumFractionDigits: 4 });
const perShare = new Intl.NumberFormat('en-CA', { maximumFractionDigits: 6 });
const dollars = (value) => value === null ? 'Unavailable' : money.format(value);
const changeText = (value) => value === null ? 'Unavailable' : `${value > 0 ? '+' : ''}${money.format(value)}`;
const tone = (value) => value > 0 ? 'positive' : value < 0 ? 'negative' : '';
const frequencyLabel = (value) => ({ 1: 'Annual', 2: 'Semiannual', 4: 'Quarterly', 6: 'Every 2 months', 12: 'Monthly' }[value] || `${value || '?'} payments/year`);

function IncomeCell({ position }) {
  if (!position) return <td className="numeric">—</td>;
  return <td className="numeric">
    <strong className={tone(position.change)}>{changeText(position.change)}</strong>
    <div className="row-sub">{dollars(position.current)} → {dollars(position.proposed)}</div>
    {position.quantity != null && <div className="row-sub">{shares.format(position.quantity)} shares</div>}
  </td>;
}

export default function DividendForecast({ data, drafts, onDraftsChange }) {
  const forecast = useMemo(() => buildDividendForecast(data.holdings || [], drafts), [data.holdings, drafts]);
  const edited = Object.keys(drafts).length > 0;
  return <section className="view active" aria-label="Dividend Foreast">
    <section className="section-panel dividend-forecast">
      <div className="panel-heading dividend-forecast-heading">
        <h2>Dividend Foreast</h2>
        <button type="button" disabled={!edited} onClick={() => onDraftsChange({})}>Reset assumptions</button>
      </div>
      <p>Enter a proposed dividend per share, per payment, in the stock’s currency. Account columns show the annual income change in CAD, with current → proposed income underneath.</p>
      <p className="row-sub">Uses current shares, the latest recorded dividend and historical payment frequency. Assumes the proposed rate applies to every payment for a full year, at cached exchange rates. Before tax; no DRIP or share growth. Edits are temporary and do not change saved dividend data.</p>
      <div className="dividend-forecast-totals" aria-live="polite">
        <div><span>Current annual income · CAD</span><strong>{dollars(forecast.totals.current)}</strong></div>
        <div><span>Proposed annual income · CAD</span><strong>{dollars(forecast.totals.proposed)}</strong></div>
        <div><span>Annual change · CAD</span><strong className={tone(forecast.totals.change)}>{changeText(forecast.totals.change)}</strong></div>
      </div>
      {forecast.unavailableCount > 0 && <p className="row-sub">{forecast.unavailableCount} non-cash position(s) have no recorded dividend and are excluded.</p>}
      {forecast.rows.some((row) => row.error) && <p className="message error" role="status">Resolve the highlighted rows to calculate complete proposed totals.</p>}
      {!forecast.rows.length ? <p>No dividend paying holdings with recorded dividend data are available.</p> : <div className="table-wrap" role="region" aria-label="Dividend income by stock and account" tabIndex={0}>
        <table className="dividend-forecast-table">
          <caption>Annual dividend income impact · CAD</caption>
          <thead><tr><th scope="col">Stock</th><th scope="col">Current dividend<br />per share / payment</th><th scope="col">Proposed dividend<br />per share / payment</th><th scope="col">Frequency</th>
            {forecast.accounts.map((account) => <th scope="col" className="numeric" key={account.key}>{account.name}</th>)}
            <th scope="col" className="numeric">Total annual change</th>
          </tr></thead>
          <tbody>{forecast.rows.map((row) => <tr key={row.key}>
            <th scope="row"><strong>{row.symbol}</strong><div className="row-sub">{row.market} · {row.currency}</div><div className="row-sub dividend-stock-description">{row.description}</div></th>
            <td>{row.dividend == null ? 'Unavailable' : `${perShare.format(row.dividend)} ${row.currency}`}</td>
            <td><input type="number" min="0" step="any" disabled={!row.dataValid}
              aria-label={`Proposed dividend for ${row.symbol} ${row.market} in ${row.currency}`}
              aria-invalid={!!row.error} aria-describedby={row.error ? `dividend-error-${row.key}` : undefined}
              value={Object.hasOwn(drafts, row.key) ? drafts[row.key] : row.dividend ?? ''}
              onChange={(event) => onDraftsChange({ ...drafts, [row.key]: event.target.value })} />
              {row.error && <div className="negative row-sub" id={`dividend-error-${row.key}`}>{row.error}</div>}
            </td>
            <td>{frequencyLabel(row.frequency)}<div className="row-sub">{row.frequency || '?'} / year</div></td>
            {forecast.accounts.map((account) => <IncomeCell key={account.key} position={row.positions[account.key]} />)}
            <IncomeCell position={row} />
          </tr>)}</tbody>
          <tfoot><tr><th scope="row" colSpan={4}>All stocks · annual CAD</th>
            {forecast.accounts.map((account) => <IncomeCell key={account.key} position={account} />)}
            <IncomeCell position={forecast.totals} />
          </tr></tfoot>
        </table>
      </div>}
    </section>
  </section>;
}
