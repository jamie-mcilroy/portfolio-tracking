import React, { useEffect, useState } from "react";
import { dollars } from "./currency.js";

const money = value => value == null ? "—" : dollars.format(value);
const percent = value => value == null ? "—" : value.toFixed(2) + "%";
const tone = value => value > 0 ? "book-up" : value < 0 ? "book-down" : "";

export function KidsSummary({ accounts, combined, onOpen }) {
  const count = accounts.filter(a => a.totals).length;
  const fallback = accounts.some(a => a.csv_prices > 0);
  return <div className="family-book kids-summary">
    <div className="panel-heading">
      <h2>Kids’ TFSAs</h2>
      <span>{count} of {accounts.length} accounts included · CAD</span>
    </div>
    {combined && <div className="metrics">
      {[
        [combined.portfolio_value == null ? "Combined securities" : "Combined balance",
          combined.portfolio_value ?? combined.value, combined.portfolio_value == null ? "Excludes all cash" : "Includes cash"],
        ["Daily change", combined.change, percent(combined.change_pct), true],
        ["Total ROI", combined.roi, percent(combined.roi_pct), true],
        ["Annual dividends", combined.income, combined.income == null ? "Missing dividend data" :
          money(combined.income / 12) + " monthly average"],
      ].map(([label, value, detail, signed]) =>
        <div className="metric" key={label}><span>{label}</span>
          <strong className={signed ? tone(value) : ""}>{money(value)}</strong><small>{detail}</small>
        </div>)}
    </div>}
    <section className="section-panel">
      <div className="table-wrap">
        <table aria-label="Kids’ TFSA balances, performance and dividend income">
          <thead><tr>{["Account", "Balance", "Cash", "Daily change", "Total ROI", "Annual dividends", "Monthly average"]
            .map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{accounts.map(({owner, totals: t, cash, csv_prices}) =>
            <tr key={owner}>
              <td><button type="button" className="symbol-link" onClick={() => onOpen(owner)}>
                {owner[0].toUpperCase() + owner.slice(1)}</button>
                {csv_prices > 0 && <small>Uses CSV prices</small>}</td>
              {t ? <>
                <td><b>{money(t.portfolio_value ?? t.value)}</b>
                  {cash == null && <small>Securities only</small>}</td>
                <td>{money(cash)}</td>
                <td className={tone(t.change)}>{money(t.change)}{t.change_pct != null && <small className="kids-pct">({percent(t.change_pct)})</small>}</td>
                <td className={tone(t.roi)}>{money(t.roi)}{t.roi_pct != null && <small className="kids-pct">({percent(t.roi_pct)})</small>}</td>
                <td>{money(t.income)}</td>
                <td>{money(t.income == null ? null : t.income / 12)}</td>
              </> : <td colSpan={6}>No holdings imported</td>}
            </tr>)}</tbody>
        </table>
      </div>
      <p className="row-sub">Daily change compares securities with the previous close. ROI compares them with book cost.
        Dividends are estimates based on current holdings. A dash means data is unavailable.
        {fallback && " Positions without quotes use their last imported values."}</p>
    </section>
  </div>;
}

export default function Kids({ api, read, onOpen }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let stopped = false;
    let timer;
    async function refresh() {
      try {
        const response = await api("/api/kids", {cache: "no-store"});
        if (stopped) return;
        if ([401, 403].includes(response.status)) {
          setData(null);
          window.location.reload();
          return;
        }
        const result = await read(response);
        if (!stopped) {
          setData(result);
          setError("");
        }
      } catch (e) {
        if (!stopped) setError(e.message);
      }
      if (!stopped) timer = setTimeout(refresh, 60000);
    }
    refresh();
    return () => { stopped = true; clearTimeout(timer); };
  }, [api, read]);
  return <>
    {error && <p className="message error" role="alert">Could not refresh the Kids summary. {error}</p>}
    {data ? <KidsSummary {...data} onOpen={onOpen}/> : !error && <p>Loading kids’ accounts…</p>}
  </>;
}
