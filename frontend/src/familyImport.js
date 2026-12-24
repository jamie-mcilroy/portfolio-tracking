// Strip the identifying preamble before creating the upload. The Book Value
// summary and position table are the only sections needed by the importer.
export function familyCsv(text) {
  const csv = text.replace(/^\uFEFF/, "");
  const summary = /^"?Securities held in"?,"?Closing value of securities"?,"?Book value of securities"?,/m.exec(csv);
  if (summary) return csv.slice(summary.index);
  if (/^"?Asset type"?,"?Currency held in"?,"?Symbol"?,/m.test(csv)) {
    throw new Error("Missing Book Value summary. Choose a complete export.");
  }
  return csv;
}
