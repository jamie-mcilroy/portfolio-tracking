const cents = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
export const dollars = new Intl.NumberFormat("en-CA", { style: "currency", currency: "CAD", ...cents });
export const compactDollars = new Intl.NumberFormat("en-CA", {
  style: "currency", currency: "CAD", notation: "compact", ...cents,
});
// For values followed by an explicit currency code, e.g. 12.50 USD.
export const amount = new Intl.NumberFormat("en-CA", cents);
