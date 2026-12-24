import { dollars as cad, amount } from "./currency.js";
import { familyCsv } from "./familyImport.js";
import { bookAllocation } from "./bookAllocation.js";
import React, { useEffect, useState } from "react";

const units = new Intl.NumberFormat("en-CA", {maximumFractionDigits: 8});
const money = n => n == null ? "—" : cad.format(n);
const pct = n => n == null ? "—" : n.toFixed(2) + "%";
const tone = n => n > 0 ? "book-up" : n < 0 ? "book-down" : "";

function Cash({ cash, onSave, busy }) {
  const [draft, setDraft] = useState(null);
  return <div className="metric">
    <span>Cash (CAD)</span>
    {draft === null ? <>
      <strong>{money(cash)}</strong>
      {onSave && <button type="button" className="cash-edit" onClick={() => setDraft(cash?.toFixed(2) ?? "")}>
        {cash == null ? "Add cash balance" : "Edit cash"}
      </button>}
    </> : <form onSubmit={async e => {
      e.preventDefault();
      if (await onSave(Number(draft))) setDraft(null);
    }}>
      <input aria-label="Cash balance in CAD" type="number" required min="0" max="10000000000" step="0.01"
        autoFocus disabled={busy} value={draft} onChange={e => setDraft(e.target.value)}/>
      <button disabled={busy}>Save</button>
      <button type="button" disabled={busy} onClick={() => setDraft(null)}>Cancel</button>
    </form>}
  </div>;
}

function Summary({ book, onSave, busy }) {
  const t = book.totals;
  return <div className="metrics">
    <div className="metric"><span>Portfolio value</span>
      <strong>{money(t.portfolio_value ?? (book.cash == null ? null : t.value + book.cash))}</strong>
      <small>{book.cash == null ? "Cash balance unknown" : "Market value + cash"}</small>
    </div>
    <div className="metric"><span>Market value</span><strong>{money(t.value)}</strong>
      <small>Book cost {money(t.cost)}</small>
    </div>
    <Cash cash={book.cash} onSave={onSave} busy={busy}/>
    {[
      ["Daily change", t.change, pct(t.change_pct), true],
      ["Total ROI", t.roi, pct(t.roi_pct), true],
      ["Annual dividend income", t.income, "Based on shares held"],
    ].map(([label, value, detail, signed]) =>
      <div className="metric" key={label}>
        <span>{label}</span><strong className={signed ? tone(value) : ""}>{money(value)}</strong>
        <small>{detail}</small>
      </div>)}
  </div>;
}

function Allocation({ book }) {
  const rows = bookAllocation(book);
  const limit = Math.max(10, Math.ceil((rows[0]?.percent ?? 0) / 10) * 10);
  return <section className="section-panel book-allocation">
    <h3>Portfolio allocation</h3>
    <p>{book.cash == null
      ? "Share of securities only. Cash balance is unknown."
      : "Share of portfolio value, including cash."}</p>
    {rows.length ? <>
      <div className="allocation-row allocation-scale" aria-hidden="true">
        <span>Holding</span>
        <div>{[0, 0.5, 1].map(f => <span key={f}>{limit * f}%</span>)}</div>
        <span>Weight</span><span>Value (CAD)</span>
      </div>
      {rows.map(row => <div className="allocation-row" key={row.label}>
        <span>{row.label}</span>
        <div className="allocation-track" aria-hidden="true">
          <div className={row.cash ? "allocation-cash" : ""} style={{width: (row.percent / limit * 100) + "%"}}/>
        </div>
        <strong>{pct(row.percent)}</strong><span>{money(row.value)}</span>
      </div>)}
    </> : <p>No portfolio value to allocate.</p>}
  </section>;
}

function QuoteTime({ timestamp }) {
  const [point, setPoint] = useState(null);
  const label = timestamp
    ? "Last updated " + new Date(timestamp).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "short" })
    : "CSV value · No quote available";
  function show(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    setPoint({
      left: Math.max(8, Math.min(rect.left - 8, window.innerWidth - 288)),
      top: rect.top > 64 ? rect.top - 44 : rect.bottom + 6,
    });
  }
  useEffect(() => {
    if (!point) return;
    const hide = () => setPoint(null);
    window.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => {
      window.removeEventListener("scroll", hide, true);
      window.removeEventListener("resize", hide);
    };
  }, [point]);
  return <button className="quote-time" type="button" aria-label={label}
    onMouseEnter={show} onFocus={show} onClick={show}
    onMouseLeave={() => setPoint(null)} onBlur={() => setPoint(null)}
    onKeyDown={event => { if (event.key === "Escape") setPoint(null); }}>
    <svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>
    </svg>
    {point && <span role="tooltip" style={point}>{label}</span>}
  </button>;
}

function Positions({ book, preview }) {
  const columns = ["Symbol", "Company", "Shares", "Average cost", "Book cost", ...(preview ? [] :
    ["Market value", "Day $", "Day %", "ROI $", "ROI %", "Annual dividends"])];
  return <section className="section-panel">
    <h3>{preview ? "Review holdings" : "Holdings"}</h3>
    <div className="table-wrap"><table>
      <thead><tr>{columns.map(c => <th key={c} className={c === "Company" ? "security-name" : undefined}>{c}</th>)}</tr></thead>
      <tbody>{book.positions.map(h => <tr key={h.symbol + h.market}>
        <td><b>{h.symbol}</b> · {h.market === "US" ? "US" : "CA"}
          {!preview && <QuoteTime timestamp={h.as_of}/>}
        </td>
        <td className="security-name">{h.description || "—"}</td>
        <td>{units.format(h.quantity)}</td><td>{amount.format(h.average)} {h.cost_currency}</td>
        <td>{money(h.cost)}</td>
        {!preview && <>
          <td>{money(h.value)}</td>
          <td className={tone(h.change)}>{money(h.change)}</td><td className={tone(h.change)}>{pct(h.change_pct)}</td>
          <td className={tone(h.roi)}>{money(h.roi)}</td><td className={tone(h.roi)}>{pct(h.roi_pct)}</td>
          <td>{money(h.income)}</td>
        </>}
      </tr>)}</tbody>
    </table></div>
    {preview && <p>Cash (CAD) · {money(book.cash)} · Portfolio value at CSV prices · {money(book.cash == null ? null :
      book.cash + book.positions.reduce((total, h) => total + h.imported_value, 0))}</p>}
    <p>Values in CAD unless specified.
      {book.positions.some(h => h.cost_currency === "USD") && "USD costs use the CSV exchange rate of " + book.fx + " CAD per USD."}</p>
    {!preview && <p>Daily change uses the previous close. ROI uses book cost. A dash means data is unavailable.
      {!book.positions.every(h => h.as_of) && " Positions awaiting quotes use CSV values."}</p>}
  </section>;
}

export default function FamilyBook({ owner, api, read }) {
  const name = owner[0].toUpperCase() + owner.slice(1);
  const path = "/api/family/" + owner;
  const [live, setLive] = useState();
  const [day, setDay] = useState("");
  const [snapshot, setSnapshot] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  useEffect(() => {
    if (preview || busy) return;
    let stopped = false;
    let timer;
    async function load() {
      try {
        const result = await api(path + (day ? "?day=" + day : "")).then(read);
        if (stopped) return;
        if (day) setSnapshot(result);
        else setLive(result);
        setRefreshError("");
      } catch (e) {
        if (!stopped) setRefreshError(e.message);
      } finally {
        if (!stopped && !day) timer = setTimeout(load, 60000);
      }
    }
    load();
    return () => { stopped = true; clearTimeout(timer); };
  }, [path, api, read, day, preview, busy]);

  async function upload(file, save) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      const cleaned = new Blob([familyCsv(await file.text())], {type: "text/csv"});
      body.append("file", cleaned, "holdings.csv");
      const result = await api(path + "?save=" + save, {method: "POST", body}).then(read);
      if (save) {
        setLive(result);
        setPreview(null);
      } else setPreview({file: cleaned, book: result});
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function saveCash(cash) {
    setBusy(true);
    setError("");
    try {
      const result = await api(path + "/cash", {
        method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({cash})
      }).then(read);
      setLive(result);
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  const book = day ? snapshot : live;
  return <div className="family-book">
    <section className="section-panel">
      <div className="book-controls">
        <h2>{name}’s TFSA</h2>
        {!preview && live && <label>Daily book <select disabled={busy} value={day}
          onChange={e => { setSnapshot(null); setDay(e.target.value); setError(""); }}>
          <option value="">Current holdings</option>
          {live.dates.map(d => <option key={d}>{d}</option>)}
        </select></label>}
      </div>
      {refreshError && <p role="alert">{refreshError}</p>}
      {error && <p role="alert">{error}</p>}
      {preview ? <>
        <p>Saving replaces {name}’s current holdings. Previously saved daily books stay unchanged.</p>
        <div className="book-controls">
          <button disabled={busy} onClick={() => upload(preview.file, true)}>Save {name}’s holdings</button>
          <button disabled={busy} onClick={() => {setPreview(null); setError("");}}>Cancel</button>
        </div>
      </> : !day && <details open={live === null}>
        <summary>Import holdings</summary>
        <p>Choose a CAD Book Value, BMO Holdings or redacted Portfolio Details CSV. Book Value personal headers are removed before upload.</p>
        <input aria-label={name + " holdings CSV"} disabled={busy || live === undefined} type="file" accept=".csv"
          onChange={e => {upload(e.target.files[0], false); e.target.value = "";}}/>
      </details>}
    </section>
    {preview ? <Positions book={preview.book} preview/> : book && <>
      <Summary key={day} book={book} busy={busy} onSave={day ? null : saveCash}/>
      <Positions book={book}/>
      <Allocation book={book}/>
    </>}
  </div>;
}
