import React, { useEffect, useState } from "react";
import { dollars } from "./currency.js";
import { modelHome, terms, termLabel, initialUtilities, utilityDefaults } from "./buying.js";

const money = n => n == null ? "—" : dollars.format(n);
const defaults = { mode: "percent", down: 20, years: 25, insurance: 125, term: "fixed5",
  finance: true, eligible: false, budget: "" };
const source = "https://www.atb.com/resources/rates/mortgage-rates/";
const cmhc = "https://www.cmhc-schl.gc.ca/professionals/project-funding-and-mortgage-financing/mortgage-loan-insurance/mortgage-loan-insurance-homeownership-programs/premium-information-for-homeowner-and-small-rental-loans";

function Numeric({ label, value, set, placeholder, step = "0.01" }) {
  return <input type="number" aria-label={label} min="0" step={step} value={value}
    placeholder={placeholder} onChange={e => set(e.target.value)}/>;
}

export function Comparison({ homes, settings, rates, edit, remove }) {
  if (!homes.length) return <div className="empty-state">Add a listing to see the monthly breakdown and compare mortgage terms.</div>;
  const items = homes.map(home => {
    const bills = Object.keys(utilityDefaults).map(k => home[k]);
    const utilities = bills.some(v => v === "" || +v < 0) ? "" : bills.reduce((sum,v) => sum + Number(v),0);
    return { ...home, utilities, ...modelHome({...home, utilities}, settings, rates) };
  });
  function row(label, render, cls = "") {
    return <tr key={label} className={cls}><th scope="row">{label}</th>
      {items.map(h => <td key={h.id}>{render(h)}</td>)}</tr>;
  }
  function input(label, key, hint) {
    return row(label, h => <Numeric label={label + " " + h.id} value={h[key]}
      set={v => edit(h.id, key, v)} placeholder={hint}/>);
  }
  const group = label => <tr className="buy-group"><th colSpan={items.length+1}>{label}</th></tr>;
  const result = (label, key) => row(label, h => money(h.selected[key]));
  return <div className="buy-scroll">
    <table aria-label="Purchase comparison" style={{minWidth: 205 + items.length * 245}}>
      <thead><tr><th scope="col">Property</th>{items.map(h => <th scope="col" key={h.id}>
        <button type="button" className="buy-remove" aria-label={"Remove " + h.id} onClick={() => remove(h.id)}>×</button>
        {h.listing.source_url ? <a href={h.listing.source_url} target="_blank" rel="noreferrer">MLS {h.id} ↗</a> : h.id}
      </th>)}</tr></thead>
      <tbody>
        {row("Listing", h => <div className="buy-listing">
          {h.listing.photo_url && <img src={h.listing.photo_url} referrerPolicy="no-referrer" alt=""/>}
          <b>{h.listing.address}</b>
          {h.listing.source_name && <small>{h.listing.source_name}</small>}
          {h.listing.square_feet && <small>{h.listing.square_feet.toLocaleString("en-CA")} sq ft</small>}
        </div>)}
        {row("Monthly cost", h => h.selected.error ? <span className="buy-error">{h.selected.error}</span> : money(h.selected.total), "buy-total")}
        {settings.budget !== "" && row("Maximum purchase price", h => h.maximum == null ? "Check budget and inputs" : money(h.maximum), "buy-total")}
        {row("Asking price", h => money(h.listing.price))}
        {row("Days on market", h => h.listing.days_on_market ?? "Not listed")}
        {items.some(h => h.listing.days_on_site != null) &&
          row("Days on listing site", h => h.listing.days_on_site ?? "—")}
        {input("Purchase price ($)", "price")}
        {row("Down payment", h => h.down == null ? "—" : <>{money(h.down)} {+h.price > 0 && <small>{(100*h.down/h.price).toFixed(2)}%</small>}</>)}
        {row("Minimum down", h => money(h.minimum))}
        {row("Mortgage insurance", h => <>{money(h.selected.premium)} {h.selected.premium > 0 &&
          <small>{h.selected.premiumPct.toFixed(2)}% · {settings.finance ? "Financed" : "Paid upfront"}</small>}</>)}
        {result("Mortgage principal", "principal")}
        {result("Cash before closing costs", "upfront")}
        {group("Property expenses")}
        {row("Property tax / year ($)", h => <>
          <Numeric label={"Annual tax " + h.id} value={h.tax} set={v => edit(h.id,"tax",v)} placeholder="Enter annual tax"/>
          {h.listing.tax_year && <small>Listing tax year {h.listing.tax_year}</small>}
        </>)}
        {row("Condo fee / month ($)", h => <>
          <Numeric label={"Condo fee " + h.id} value={h.fee} set={v => edit(h.id,"fee",v)} placeholder="0 if none"/>
          {h.listing.condo_fee_monthly == null && <small>Not listed · enter 0 if none</small>}
        </>)}
        {row("Fee includes", h => h.listing.condo_fee_includes?.join(", ") || "Not listed")}
        {Object.keys(utilityDefaults).map(name => input(name + " / month ($)", name, "0 if included"))}
        {group("Monthly costs · " + termLabel(settings.term))}
        {result("Mortgage payment", "payment")}
        {row("Property tax", h => h.tax === "" ? "—" : money(h.tax/12))}
        {row("Condo fee", h => h.fee === "" ? "—" : money(+h.fee))}
        {row("Home insurance", () => settings.insurance === "" ? "—" : money(+settings.insurance))}
        {row("Utilities", h => h.utilities === "" ? "—" : money(+h.utilities))}
        {row("Total per month", h => h.selected.error ? <span className="buy-error">{h.selected.error}</span> : money(h.selected.total), "buy-total")}
        {group("Compare terms · total per month and mortgage payment")}
        {terms.map(key => row(termLabel(key), h => h.options[key].error ? "—" :
          <>{money(h.options[key].total)}<small>{money(h.options[key].payment)} mortgage</small></>,
          settings.term === key ? "buy-selected" : ""))}
      </tbody>
    </table>
  </div>;
}

export default function Buying({ request, parseResponse, onAuthError }) {
  const [homes, setHomes] = useState([]);
  const [mls, setMls] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [settings, setSettings] = useState(defaults);
  const [feed, setFeed] = useState(null);
  const [custom, setCustom] = useState({});
  const change = (key, value) => setSettings(old => ({...old, [key]:value}));
  const rates = Object.fromEntries(terms.map(key => [key, custom[key] ?? feed?.rates?.[key]?.rate ?? ""]));
  useEffect(() => {
    let cancelled = false;
    async function getRates() {
      try {
        const response = await request("/api/buying/rates");
        if (cancelled) return;
        if (response.status === 401) return onAuthError();
        const data = await parseResponse(response);
        if (!cancelled) setFeed(data);
      } catch { if (!cancelled) setFeed({}); }
    }
    getRates();
    return () => { cancelled = true; };
  }, [request, parseResponse]);

  function add(listing) {
    const id = listing.mls || "Manual " + (1 + Math.max(0,...homes.map(h => Number(h.id.split(" ")[1]) || 0)));
    setHomes(old => [...old, { id, listing, price: listing.price ?? "", tax: listing.property_tax_annual ?? "",
      fee: listing.condo_fee_monthly ?? "", ...initialUtilities(listing) }]);
    setError("");
  }
  async function lookup(e) {
    e.preventDefault();
    const code = mls.trim().toUpperCase();
    if (homes.some(h => h.id === code)) return setError("That property is already in the comparison.");
    setBusy(true);
    setError("");
    try {
      const response = await request("/api/buying/listing", { method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({mls:code}), cache:"no-store" });
      if (response.status === 401) return onAuthError();
      const data = await parseResponse(response);
      add(data.listing);
      setMls("");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  function switchMode(mode) {
    const price = Number(homes[0]?.price);
    const down = settings.down === "" || !price ? "" : mode === "cash"
      ? (price * settings.down / 100).toFixed(2) : +(100 * settings.down / price).toFixed(6);
    setSettings({...settings, mode, down});
  }
  return <section className="buying" aria-label="Buying a place">
    <section className="section-panel">
      <div className="panel-heading"><h2>Buying a place</h2><span>{homes.length} {homes.length === 1 ? "property" : "properties"} · CAD</span></div>
      <form className="rental-condo-lookup" onSubmit={lookup}>
        <label htmlFor="buy-mls">MLS number</label>
        <input id="buy-mls" value={mls} onChange={e => setMls(e.target.value.toUpperCase())}
          required maxLength="8" pattern="[A-Za-z]?[0-9]{7}" placeholder="1042264 or A2338340" disabled={busy}/>
        <button disabled={busy}>{busy ? "Looking up…" : "Add property"}</button>
        <button className="rental-clear" type="button" disabled={busy} onClick={() => add({})}>Enter manually</button>
      </form>
      {error && <p className="message error" role="alert">{error}</p>}
      <p className="row-sub">Use the MLS number from REALTOR.ca. Calgary listings come from CalgaryListings.com and Vancouver Island listings from JamieOdgers.com. Comparisons are temporary and clear when you leave this tab.</p>
    </section>
    <section className="section-panel">
      <h3>Purchase assumptions</h3>
      <div className="buy-fields">
        <label>Down payment
          <div className="buy-down"><select aria-label="Down payment unit" value={settings.mode} onChange={e => switchMode(e.target.value)}>
            <option value="percent">%</option><option value="cash">$</option></select>
            <Numeric label="Down payment" value={settings.down} set={v => change("down",v)}/></div>
        </label>
        <label>Amortization (years)<Numeric label="Amortization" value={settings.years} step="1" set={v => change("years",v)}/></label>
        <label>Home insurance / month ($)<Numeric label="Home insurance" value={settings.insurance} set={v => change("insurance",v)}/></label>
        <label>Monthly budget ($)<Numeric label="Monthly budget" value={settings.budget} placeholder="Optional" set={v => change("budget",v)}/></label>
      </div>
      <div className="buy-checks">
        <label><input type="checkbox" checked={settings.finance} onChange={e => change("finance",e.target.checked)}/> Finance mortgage insurance</label>
        {settings.years > 25 && <label><input type="checkbox" checked={settings.eligible} onChange={e => change("eligible",e.target.checked)}/> Eligible for longer insured amortization (first-time buyer or new build)</label>}
      </div>
      <p className="row-sub">The $125.00 home insurance estimate is editable. Settings apply to every property. Switching $ and % uses the first purchase price. A budget estimates the highest price with the same cash down and expenses, before closing costs. Lender approval depends on your application.</p>
      <h3>Mortgage rates</h3>
      <p className="row-sub"><a href={source} target="_blank" rel="noreferrer">ATB client rates ↗</a> · {feed === null ? "Loading…" :
        feed.fetched ? "Checked " + new Date(feed.fetched).toLocaleString("en-CA") : "Unavailable · enter lender quotes below"}.
        Select a term and edit any rate. Blank rates require a quote.</p>
      <div className="buy-rates">
        {terms.map(key => <div key={key} className={settings.term === key ? "chosen" : ""}>
          <label><input name="buy-term" type="radio" checked={settings.term === key} onChange={() => change("term",key)}/>{termLabel(key)}</label>
          <Numeric label={termLabel(key) + " rate (%)"} value={rates[key]} placeholder="Quote %" step="0.001"
            set={v => setCustom(old => ({...old,[key]:v}))}/>
          <small>{custom[key] != null ? "Your rate" : feed?.rates?.[key]?.type || "Manual"} · %</small>
        </div>)}
      </div>
      <button className="quiet-button" type="button" onClick={() => setCustom({})}>Reset rate overrides</button>
      <p className="row-sub">Fixed rates compound semi-annually. Variable payments use the entered rate compounded monthly and can change. Check lender adjustments for amortizations over 25 years.
        {" "}<a href={cmhc} target="_blank" rel="noreferrer">CMHC premiums ↗</a> assume a traditional down payment and an owner-occupied home.</p>
    </section>
    <section className="section-panel">
      <h3>Monthly cost comparison</h3>
      <p className="row-sub">Edit the offer price and expenses in each column. Monthly estimates start at $60.00 for heat, $60.00 for electricity and $30.00 for water. Listed inclusions start at $0.00. Check the fee details and adjust as needed.</p>
      <Comparison homes={homes} settings={settings} rates={rates}
        edit={(id,key,value) => setHomes(old => old.map(h => h.id === id ? {...h,[key]:value} : h))}
        remove={id => setHomes(old => old.filter(h => h.id !== id))}/>
    </section>
  </section>;
}
