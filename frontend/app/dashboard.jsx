"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BarChart3, Building2, CalendarDays,
  ChartNoAxesCombined, ChevronDown, CircleDollarSign, Landmark, Layers3, LayoutDashboard,
  SlidersHorizontal, WalletCards,
} from "lucide-react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis,
} from "recharts";

const navigation = [
  ["/", "Overview", "overview", LayoutDashboard],
  ["/profit-loss", "Profit & Loss", "profit_loss", ChartNoAxesCombined],
  ["/balance-sheet", "Balance Sheet", "balance_sheet", Landmark],
  ["/liquidity-and-leverage", "Liquidity & Leverage", "liquidity", WalletCards],
  ["/working-capital", "Working Capital", "working_capital", Layers3],
  ["/compare-companies", "Compare Companies", "compare", Building2],
];

const labels = {
  revenue: "Revenue", net_income: "Net income", net_margin: "Net margin", revenue_yoy: "Revenue YoY",
  revenue_qoq: "Revenue QoQ", operating_cash_flow: "Operating cash flow", free_cash_flow: "Free cash flow",
  roe: "Return on equity", roa: "Return on assets", gross_profit: "Gross profit", ebit: "Operating income",
  ebitda: "EBITDA", opex: "Operating expenses", assets: "Total assets", liabilities: "Total liabilities",
  equity: "Shareholders’ equity", cash: "Cash & equivalents", debt: "Debt & leases",
  current_ratio: "Current ratio", quick_ratio: "Quick ratio", cash_ratio: "Cash ratio",
  debt_to_equity: "Debt to equity", debt_to_assets: "Debt to assets", interest_coverage: "Interest coverage",
  working_capital: "Working capital", operating_working_capital: "Operating working capital",
  dso: "Days sales outstanding", dio: "Days inventory outstanding", dpo: "Days payable outstanding",
  ccc: "Cash conversion cycle",
};

const percentKeys = new Set(["net_margin", "revenue_yoy", "revenue_qoq", "roe", "roa"]);
const ratioKeys = new Set(["current_ratio", "quick_ratio", "cash_ratio", "debt_to_equity", "debt_to_assets", "interest_coverage"]);
const dayKeys = new Set(["dso", "dio", "dpo", "ccc"]);
const COLORS = ["#5ee5be", "#83a9ff", "#f6b780", "#c9a7ff", "#f28caa"];
const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });

function formatMetric(key, value, abbreviated = true) {
  if (value == null) return "—";
  const n = Number(value);
  if (percentKeys.has(key)) return `${(n * 100).toFixed(1)}%`;
  if (ratioKeys.has(key)) return `${n.toFixed(2)}×`;
  if (dayKeys.has(key)) return `${n.toFixed(1)} days`;
  return abbreviated ? compact.format(n) : number.format(n);
}

function dateLabel(date) {
  if (!date) return "";
  return new Intl.DateTimeFormat("en", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(date));
}

function ChartTooltip({ active, payload, label, suffix }) {
  const points = payload?.filter(point => point.value != null);
  if (!active || !points?.length) return null;
  return <div className="chart-tooltip">
    <strong>{label ?? points[0].payload.company}</strong>
    {points.map(point => <div key={point.dataKey} className="flex justify-between gap-5">
      <span style={{ color: point.color }}>{point.name}</span>
      <span>{number.format(point.value)}{point.unit || suffix}</span>
    </div>)}
  </div>;
}

function FinancialChart({ chart, alternate, featured = false, chartId, selectedYear, onYear }) {
  const [showAlternate, setShowAlternate] = useState(false);
  const [hidden, setHidden] = useState([]);
  const { title, unit, series, rows } = showAlternate ? alternate : chart;
  const gaps = rows.map(row => ({
    period: row.period,
    missing: series.filter(([, key]) => row[key] == null).map(([label]) => label),
  })).filter(row => row.missing.length);
  const columns = [
    "Assets, liabilities and equity", "Asset composition", "Cash and debt",
    "Working capital and current balances", "Return on equity by company",
    "Revenue and net income by year", "Quarterly revenue and net income",
  ].includes(title);
  const Chart = featured ? AreaChart : columns ? BarChart : LineChart;
  const Mark = featured ? Area : columns ? Bar : Line;
  const suffix = unit.startsWith("%") ? "%" : unit === "Multiples" ? "×" : "";
  const numericRows = rows.map(row => ({
    period: row.period,
    ...Object.fromEntries(series.map(([, key]) => [key, row[key] == null ? null : Number(row[key])])),
  }));
  const visible = series.filter(([, key]) => !hidden.includes(key));
  const hasValues = numericRows.some(row => visible.some(([, key]) => row[key] != null));
  return <section className={`panel chart-panel ${featured ? "featured" : ""}`}>
    <div className="flex items-start justify-between gap-4">
      <div><h2>{title}</h2><p className="subtitle">{unit}</p></div>
      {alternate && <div className="period-switch" role="group" aria-label="Chart period">
        <button type="button" aria-pressed={!showAlternate} onClick={() => setShowAlternate(false)}>Quarterly</button>
        <button type="button" aria-pressed={showAlternate} onClick={() => setShowAlternate(true)}>Annual</button>
      </div>}
      {!alternate && (columns ? <BarChart3 className="panel-icon" size={17} /> : <Activity className="panel-icon" size={17} />)}
    </div>
    <div className="legend flex flex-wrap gap-x-4 gap-y-1.5">
      {series.map(([label, key], i) => <button key={key} type="button" aria-pressed={!hidden.includes(key)}
        onClick={() => setHidden(previous => previous.includes(key) ? previous.filter(item => item !== key) : [...previous, key])}>
        <i style={{ background: COLORS[i] }} />{label}
      </button>)}
    </div>
    <div className="chart-viewport">
      {hasValues ? <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 510, height: 250 }}>
        <Chart data={numericRows} margin={{ top: 11, right: 12, left: 0, bottom: 2 }}
          onClick={event => {
            const chartYear = String(event?.activeLabel ?? "").match(/\b(?:19|20)\d{2}\b/)?.[0];
            if (chartYear && chartYear !== selectedYear) onYear?.(chartYear);
          }}
          style={onYear ? { cursor: "pointer" } : undefined}>
          {featured && <defs>{series.map(([, key], i) => <linearGradient key={key} id={`fill-${chartId}-${key}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={COLORS[i]} stopOpacity={0.32} />
            <stop offset="100%" stopColor={COLORS[i]} stopOpacity={0.02} />
          </linearGradient>)}</defs>}
          <CartesianGrid vertical={false} stroke="#253444" strokeDasharray="4 5" />
          <XAxis dataKey="period" axisLine={false} tickLine={false} tickMargin={11} minTickGap={20} tick={{ fill: "#9bacc1", fontSize: 11 }} />
          <YAxis axisLine={false} tickLine={false} width={53} tickCount={5} tick={{ fill: "#9bacc1", fontSize: 11 }}
            tickFormatter={value => compact.format(value) + suffix} />
          <ReferenceLine y={0} stroke="#4d6277" />
          <Tooltip content={<ChartTooltip suffix={suffix} />} cursor={{ stroke: "#627993", fill: "#26384955" }} />
          {series.map(([label, key], i) => hidden.includes(key) ? null : <Mark key={key} name={label} dataKey={key}
            stroke={COLORS[i]} strokeWidth={2.4} fill={featured ? `url(#fill-${chartId}-${key})` : COLORS[i]}
            dot={columns ? undefined : { r: 2.1, fill: COLORS[i], strokeWidth: 0 }} type="linear"
            radius={columns ? [4, 4, 0, 0] : undefined} maxBarSize={30} isAnimationActive={false} />)}
        </Chart>
      </ResponsiveContainer> : <div className="empty-chart">No data for the visible series.</div>}
    </div>
    {gaps.length > 0 && <details className="coverage-note">
      <summary>Missing values in {gaps.length} {gaps.length === 1 ? "period" : "periods"}</summary>
      <ul className="gap-list">{gaps.map(({period, missing}) =>
        <li key={period}><strong>{period}</strong> · {missing.join(", ")}</li>
      )}</ul>
    </details>}
    <details className="data-details">
      <summary>View data <ChevronDown size={14} /></summary>
      <div className="overflow-x-auto"><table>
        <thead><tr><th scope="col">Period</th>{series.map(([label, key]) => <th scope="col" key={key}>{label}</th>)}</tr></thead>
        <tbody>{rows.map(row => <tr key={row.period}><th scope="row">{row.period}</th>
          {series.map(([, key]) => <td key={key}>{row[key] == null ? "—" : number.format(row[key]) + suffix}</td>)}
        </tr>)}</tbody>
      </table></div>
    </details>
  </section>;
}

function PeerScatter({ peers }) {
  const points = peers.filter(row => row.debt_to_equity != null && row.roe != null).map(row => ({
    company: row.company, debt_to_equity: Number(row.debt_to_equity), roe: Number(row.roe) * 100,
  }));
  return <section className="panel chart-panel"><h2>Leverage vs. profitability</h2>
    <p className="subtitle">Debt to equity × · Quarterly ROE %</p>
    {peers.length > points.length && <details className="coverage-note">
      <summary>Companies missing a plot input</summary>
      <ul className="gap-list">{peers.filter(row => row.debt_to_equity == null || row.roe == null).map(row =>
        <li key={row.company}>{row.company} · {[
          row.debt_to_equity == null ? "Debt to equity" : null, row.roe == null ? "ROE" : null,
        ].filter(Boolean).join(", ")}</li>
      )}</ul>
    </details>}
    <div className="chart-viewport mt-8">
      {points.length ? <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 500, height: 250 }}>
        <ScatterChart margin={{ top: 12, right: 15, bottom: 2 }}>
          <CartesianGrid stroke="#253444" strokeDasharray="4 5" />
          <XAxis type="number" dataKey="debt_to_equity" name="Debt to equity" unit="×" tick={{ fill: "#9bacc1", fontSize: 11 }} />
          <YAxis type="number" dataKey="roe" name="ROE" unit="%" tick={{ fill: "#9bacc1", fontSize: 11 }} />
          <Tooltip content={<ChartTooltip />} />
          <Scatter data={points} fill={COLORS[0]} isAnimationActive={false} />
        </ScatterChart>
      </ResponsiveContainer> : <div className="empty-chart">No companies have both metrics for this quarter.</div>}
    </div>
  </section>;
}

function MetricCards({ data }) {
  return <div className="metric-grid">
    {data.metrics.map((key, index) => {
      const value = data.latest[key];
      const TrendIcon = Number(value) < 0 ? ArrowDownRight : ArrowUpRight;
      const Icon = key.endsWith("yoy") || key.endsWith("qoq") ? TrendIcon : [CircleDollarSign, Activity, Layers3][index % 3];
      return <article className="panel metric" key={key} title={value == null ? "Required data unavailable for this period" : formatMetric(key, value, false)}>
        <div className="flex items-center justify-between gap-2"><span>{labels[key]}</span><Icon size={15} className="shrink-0" /></div>
        {value == null ? <strong className="metric-unavailable">Unavailable</strong> :
          <strong className={percentKeys.has(key) && Number(value) < 0 ? "text-rose-300" : ""}>{formatMetric(key, value)}</strong>}
      </article>;
    })}
  </div>;
}

function PeerTable({ data }) {
  const keys = ["revenue", "revenue_yoy", "net_margin", "roe", "roa", "debt_to_equity", "free_cash_flow"];
  return <section className="panel table-panel">
    <div className="flex flex-wrap items-start justify-between gap-2"><div>
      <h2>Company comparison</h2><p className="subtitle">Quarter ending {dateLabel(data.peerQuarter)} · Amounts in base units</p>
    </div><span className="date-chip">{data.peers.length} reporting</span></div>
    {data.peers.length === 1 && <p className="subtitle">Add a second ticker in the filters to compare companies.</p>}
    {data.missingPeers?.length > 0 && <p className="subtitle">No report for this quarter: {data.missingPeers.join(", ")}.</p>}
    <div className="overflow-x-auto mt-4"><table>
      <thead><tr><th scope="col">Ticker</th>{keys.map(key => <th scope="col" key={key}>{labels[key]}</th>)}</tr></thead>
      <tbody>{data.peers.map(row => <tr key={row.company}>
        <th scope="row"><span className="ticker-chip">{row.company}</span></th>
        {keys.map(key => <td key={key}>{row[key] == null ? "Unavailable" : formatMetric(key, row[key], false)}</td>)}
      </tr>)}</tbody>
    </table></div>
  </section>;
}

function CompanyPicker({ tickers, symbols }) {
  const [value, setValue] = useState(symbols.join(", "));
  const selected = value.toUpperCase().split(",").map(ticker => ticker.trim()).filter(Boolean);
  return <div className="company-picker">
    <label>Companies
      <input name="ticker" value={value} onChange={event => setValue(event.target.value)}
        placeholder="ETEL, SWDY" autoComplete="off" required />
    </label>
    <select aria-label="Add a company" value="" onChange={event => {
      if (event.target.value) setValue([...new Set([...selected, event.target.value])].join(", "));
    }}>
      <option value="">Add company</option>
      {tickers.filter(ticker => !selected.includes(ticker)).map(ticker => <option key={ticker}>{ticker}</option>)}
    </select>
  </div>;
}

function CompanyResults({ data, year, onYear }) {
  if (data.error || !data.quarters.length) {
    return <section className="panel message"><strong>{data.ticker}</strong> · {data.error || "No results for this selection."}</section>;
  }
  const charts = [...data.charts];
  const annualTrend = ["overview", "profit_loss"].includes(data.page) ? charts[0] : null;
  if (annualTrend) {
    charts[0] = {
      ...annualTrend,
      title: data.page === "overview" ? "Revenue, net income and EBITDA by quarter" : "Quarterly income statement",
      rows: (data.timeline || data.quarters).map(row => {
        const date = new Date(row.quarter);
        return { ...row, period: `Q${Math.floor(date.getUTCMonth() / 3) + 1} ${date.getUTCFullYear()}` };
      }),
    };
  }
  return <section>
    {year && <p className="subtitle">Latest reported quarter in this view ended {dateLabel(data.latest.quarter)}.</p>}
    {data.missingQuarters?.length > 0 && <details className="coverage-note">
      <summary>{data.missingQuarters.length} {data.missingQuarters.length === 1 ? "quarter has" : "quarters have"} no statement data</summary>
      <p>{data.missingQuarters.map(dateLabel).join(", ")}</p>
    </details>}
    <MetricCards data={data} />
    {data.page === "working_capital" && <p className="method">
      Cycle cards cover {data.cyclePeriod}. Days payable uses cost of revenue as a proxy.
      {["dso", "dio", "dpo", "ccc"].some(key => data.latest[key] == null) &&
        " A dash means a required input is missing or the denominator is zero."}
    </p>}
    <div className="chart-grid">
      {charts.map((chart, index) => <FinancialChart key={`${data.ticker}-${chart.title}-${year}`} chart={chart}
        chartId={`${data.ticker}-${index}`} alternate={index === 0 ? annualTrend : null}
        featured={index === 0 && Boolean(annualTrend)} selectedYear={year} onYear={onYear} />)}
    </div>
  </section>;
}

export default function Dashboard({ data, activeCompany, symbols, year, baseStart, baseEnd }) {
  const router = useRouter();
  const current = navigation.find(([, , key]) => key === data.page);
  const PageIcon = current[3];
  const isComparison = data.page === "compare";
  const linked = Boolean(data.start && data.end && symbols.length);
  const filterUrl = (path, selectedYear = year, company = activeCompany) => {
    if (!linked) return path;
    const query = new URLSearchParams({ ticker: symbols.join(","), start: baseStart, end: baseEnd });
    if (selectedYear) query.set("year", selectedYear);
    if (symbols.length > 1 && company) query.set("company", company);
    return `${path}?${query}`;
  };
  const selectYear = value => router.push(filterUrl(current[0], value), { scroll: false });
  function applyFilters(event) {
    event.preventDefault();
    const query = new URLSearchParams(new FormData(event.currentTarget));
    const chosen = query.get("ticker").split(",").map(value => value.trim().toUpperCase());
    if (chosen.length > 1 && chosen.includes(activeCompany)) query.set("company", activeCompany);
    router.push(`${current[0]}?${query}`, { scroll: false });
  }
  return <div className="workspace">
    <aside className="sidebar">
      <Link href={filterUrl("/")} scroll={false} className="brand"><span><ChartNoAxesCombined size={22} strokeWidth={2.5} /></span>
        <div>EGX<span className="brand-label"> Analytics</span></div></Link>
      <nav aria-label="Analytics pages" className="side-nav">
        {navigation.map(([path, label, key, Icon]) =>
          <Link key={key} href={filterUrl(path)} scroll={false} aria-current={data.page === key ? "page" : undefined}>
            <Icon size={17} /><span>{label}</span>
          </Link>
        )}
      </nav>
      <div className="sidebar-foot"><Landmark size={16} /> Egyptian Exchange</div>
    </aside>
    <main className="main-content">
      <header className="masthead">
        <div className="flex items-center gap-2"><PageIcon size={16} /> Financial analytics</div>
        {data.latest.quarter && <div className="flex items-center gap-2"><CalendarDays size={15} /> Quarter ended {dateLabel(data.latest.quarter)}</div>}
      </header>
      <div className="content">
        <div className="intro">
          <div>
            <h1>{current[1]}</h1>
            <p>{linked ? <><strong>{isComparison ? symbols.join(", ") : activeCompany}</strong><span className="mx-2 text-slate-500">/</span>{year || <>{dateLabel(data.start)} – {dateLabel(data.end)}</>}</>
              : isComparison ? "Compare companies over a common reporting quarter." : "Explore quarterly financial performance."}</p>
          </div>
          {data.quarters.length > 0 && <span className="date-chip hidden sm:inline-flex">
            <span className="status-dot" /> {data.quarters.length} reported {data.quarters.length === 1 ? "quarter" : "quarters"}
          </span>}
        </div>
        <form className="panel filters" action={current[0]} method="get" onSubmit={applyFilters}
          key={`${symbols.join(",")}-${baseStart}-${baseEnd}-${year}`}>
          <div className="filter-heading"><SlidersHorizontal size={17} /> Filters</div>
          <CompanyPicker tickers={data.tickers} symbols={symbols.length ? symbols : [data.ticker]} />
          {year ? <>
            <input type="hidden" name="start" value={baseStart} />
            <input type="hidden" name="end" value={baseEnd} />
            <input type="hidden" name="year" value={year} />
            <div className="period-status"><CalendarDays size={16} /> Reporting year <strong>{year}</strong></div>
          </> : <>
            <label>From<input type="date" name="start" defaultValue={baseStart} required /></label>
            <label>Through<input type="date" name="end" defaultValue={baseEnd} required /></label>
          </>}
          <button type="submit">Apply filters <ArrowRight size={15} /></button>
        </form>
        <div className="analysis-filters">
          {linked && data.availableYears?.length > 0 && <div>
            <span className="filter-label">Reporting year</span>
            <nav className="year-filters" aria-label="Reporting year">
              <Link href={filterUrl(current[0], "")} scroll={false} aria-current={!year ? "true" : undefined}>Date range</Link>
              {[...data.availableYears].reverse().map(value =>
                <Link key={value} href={filterUrl(current[0], String(value))} scroll={false}
                  aria-current={year === String(value) ? "true" : undefined}>{value}</Link>
              )}
            </nav>
          </div>}
          {!isComparison && linked && symbols.length > 1 && <div className="company-switcher">
            <span className="filter-label">Company analysis</span>
            <nav className="year-filters" aria-label="Company analysis">
              {symbols.map(company =>
                <Link key={company} href={filterUrl(current[0], year, company)} scroll={false}
                  aria-current={activeCompany === company ? "true" : undefined}>{company}</Link>
              )}
            </nav>
          </div>}
        </div>
        {data.error ? <div className="panel message" role="alert">{data.error}</div> : isComparison ?
          data.peers.length ? <>
            <PeerTable data={data} />
            <div className="chart-grid">
              {data.charts.map((chart, index) => <FinancialChart key={chart.title} chart={chart} chartId={index} />)}
              <PeerScatter peers={data.peers} />
            </div>
          </> : <div className="panel message">No results for this selection.</div>
        : <CompanyResults data={data} year={year} onYear={selectYear} />}
      </div>
    </main>
  </div>;
}
