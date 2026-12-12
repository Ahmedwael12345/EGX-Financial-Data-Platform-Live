import { notFound } from "next/navigation";
import Dashboard from "../dashboard";

const routes = {
  "": "overview", "profit-loss": "profit_loss", "balance-sheet": "balance_sheet",
  "liquidity-and-leverage": "liquidity", "working-capital": "working_capital",
  "compare-companies": "compare",
};

async function fetchAnalytics(page, filters) {
  const query = new URLSearchParams({ page });
  for (const key of ["ticker", "start", "end"]) {
    if (typeof filters[key] === "string" && filters[key]) query.set(key, filters[key]);
  }
  const host = process.env.ANALYTICS_API_URL || "http://127.0.0.1:8000";
  const response = await fetch(`${host}/api/analytics?${query}`, { cache: "no-store" });
  return response.json();
}

export default async function AnalyticsPage({ params, searchParams }) {
  const { page: segments = [] } = await params;
  const page = routes[segments.join("/")];
  if (!page) notFound();

  const filters = await searchParams;
  const typedTicker = typeof filters.ticker === "string" ? filters.ticker : "";
  const symbols = [...new Set(typedTicker.toUpperCase().split(",").map(value => value.trim()).filter(Boolean))];
  const year = typeof filters.year === "string" && /^[1-9]\d{3}$/.test(filters.year) ? filters.year : "";
  let baseStart = typeof filters.start === "string" ? filters.start : "";
  let baseEnd = typeof filters.end === "string" ? filters.end : "";
  let data;
  const requestedCompany = typeof filters.company === "string" ? filters.company.toUpperCase() : "";
  let activeCompany = "";
  try {
    let defaults;
    if (!symbols.length && !typedTicker && (!baseStart && !baseEnd || year)) {
      defaults = await fetchAnalytics(page, {});
      baseStart ||= defaults.start;
      baseEnd ||= defaults.end;
      symbols.push(...defaults.ticker.split(",").map(value => value.trim()).filter(Boolean));
    }
    const period = {
      start: year ? `${year}-01-01` : baseStart,
      end: year ? `${year}-12-31` : baseEnd,
    };
    activeCompany = symbols.includes(requestedCompany) ? requestedCompany : symbols[0] || "";
    const ticker = page === "compare" ? symbols.join(",") : activeCompany;
    data = defaults && !year ? defaults : await fetchAnalytics(page, { ...period, ticker: ticker || typedTicker });
  } catch {
    data = {
      page, ticker: typedTicker, start: baseStart, end: baseEnd, availableYears: [],
      error: "Financial data is temporarily unavailable.", tickers: [], metrics: [],
      latest: {}, quarters: [], charts: [], peers: [],
    };
  }
  return <Dashboard data={data} activeCompany={activeCompany} symbols={symbols} year={year}
    baseStart={baseStart || data.start} baseEnd={baseEnd || data.end} />;
}
