import { useEffect, useState } from 'react';
import { api } from './api.js';
import { BaselineBarChart, LoadingChart, TradedEnergyChart, VoltageChart } from './components/Charts.jsx';
import HeroFooter from './components/HeroFooter.jsx';

const TABS = [
  { id: 'sim', label: 'Simulation Replay' },
  { id: 'eval', label: 'Baseline Comparison' },
  { id: 'rag', label: 'Policy Agentic RAG' },
  { id: 'pref', label: 'Owner Preferences' },
];

const WEATHER_OPTIONS = [
  { id: 'sunny', icon: 'wb_sunny' },
  { id: 'cloudy', icon: 'cloud' },
  { id: 'high_solar', icon: 'flare' },
];

const STARTER_QUESTIONS = [
  'What is the surplus export rate and wheeling fee under NeighborGrid?',
  'How is the daily P2P trade cap calculated?',
  'Why are Telangana P2P fees labelled as assumptions?',
];

export default function App() {
  const [activeTab, setActiveTab] = useState('sim');
  const [weather, setWeather] = useState('sunny');
  const [useLlm, setUseLlm] = useState(false);

  const [health, setHealth] = useState(null);
  const [config, setConfig] = useState(null);
  const [apiError, setApiError] = useState('');

  const [simLoading, setSimLoading] = useState(false);
  const [simData, setSimData] = useState(null);
  const [simError, setSimError] = useState('');

  const [evalLoading, setEvalLoading] = useState(false);
  const [evalData, setEvalData] = useState(null);
  const [evalError, setEvalError] = useState('');

  const [question, setQuestion] = useState(STARTER_QUESTIONS[0]);
  const [ragLoading, setRagLoading] = useState(false);
  const [ragData, setRagData] = useState(null);
  const [ragError, setRagError] = useState('');

  const [prefText, setPrefText] = useState('Buy only below INR 6.20 and never sell below INR 3.40');
  const [defaultMaxBuy, setDefaultMaxBuy] = useState(7.5);
  const [defaultMinSell, setDefaultMinSell] = useState(2.57);
  const [prefLoading, setPrefLoading] = useState(false);
  const [prefData, setPrefData] = useState(null);
  const [prefError, setPrefError] = useState('');

  useEffect(() => {
    Promise.all([api.health(), api.config()])
      .then(([h, c]) => {
        setHealth(h);
        setConfig(c);
        setApiError('');
      })
      .catch((err) => setApiError(err.message));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setSimLoading(true);
    setSimError('');
    api
      .simulate(weather)
      .then((data) => {
        if (!cancelled) setSimData(data);
      })
      .catch((err) => {
        if (!cancelled) setSimError(err.message);
      })
      .finally(() => {
        if (!cancelled) setSimLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [weather]);

  async function handleRunSimulation() {
    setSimLoading(true);
    setSimError('');
    try {
      const data = await api.simulate(weather);
      setSimData(data);
    } catch (err) {
      setSimError(err.message);
    } finally {
      setSimLoading(false);
    }
  }

  async function handleRunEvaluation() {
    setEvalLoading(true);
    setEvalError('');
    try {
      const data = await api.evaluate(weather);
      setEvalData(data);
    } catch (err) {
      setEvalError(err.message);
    } finally {
      setEvalLoading(false);
    }
  }

  async function handleAskPolicy(qText) {
    const q = (qText ?? question).trim();
    if (!q) return;
    setQuestion(q);
    setRagLoading(true);
    setRagError('');
    try {
      const data = await api.askPolicy(q, useLlm);
      setRagData(data);
    } catch (err) {
      setRagError(err.message);
    } finally {
      setRagLoading(false);
    }
  }

  async function handleParsePreferences() {
    if (!prefText.trim()) return;
    setPrefLoading(true);
    setPrefError('');
    try {
      const data = await api.parsePreferences({
        text: prefText,
        default_max_buy_inr_per_kwh: Number(defaultMaxBuy),
        default_min_sell_inr_per_kwh: Number(defaultMinSell),
        use_llm: useLlm,
      });
      setPrefData(data);
    } catch (err) {
      setPrefError(err.message);
    } finally {
      setPrefLoading(false);
    }
  }

  const disclaimer =
    health?.legal_disclaimer ||
    'Telangana does not currently have a P2P energy trading framework. Wheeling, platform fees, and trade caps model DERC/UPERC/KERC pilot assumptions.';

  const statusText = apiError
    ? 'API: Unreachable'
    : health
      ? `API: Healthy · LangGraph: ${health.langgraph_installed ? 'Installed' : 'Fallback'}`
      : 'API: Checking…';

  return (
    <div className="min-h-screen flex flex-col bg-light-surface text-light-on-surface">
      {/* Global Header */}
      <header className="sticky top-0 z-30 bg-light-surface-container-lowest border-b border-light-outline-variant">
        <div className="max-w-[1360px] mx-auto px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-2">
              <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true" className="shrink-0">
                <rect x="1" y="1" width="26" height="26" rx="2" stroke="#000000" strokeWidth="1.5" />
                <line x1="8" y1="8" x2="20" y2="8" stroke="#000000" strokeWidth="1.5" />
                <line x1="8" y1="20" x2="20" y2="20" stroke="#000000" strokeWidth="1.5" />
                <line x1="8" y1="8" x2="8" y2="20" stroke="#000000" strokeWidth="1.5" />
                <line x1="20" y1="8" x2="20" y2="20" stroke="#000000" strokeWidth="1.5" />
                <line x1="8" y1="20" x2="20" y2="8" stroke="#000000" strokeWidth="1.25" />
                <circle cx="8" cy="8" r="2.25" fill="#000000" />
                <circle cx="20" cy="8" r="2.25" fill="#000000" />
                <circle cx="8" cy="20" r="2.25" fill="#000000" />
                <circle cx="20" cy="20" r="2.25" fill="#FFFFFF" stroke="#000000" strokeWidth="1.5" />
              </svg>
              <div className="flex items-baseline gap-2">
                <h1 className="font-headline font-semibold text-xl tracking-tight">NeighborGrid</h1>
                <span className="font-mono text-[11px] text-light-on-surface-variant hidden sm:inline">
                  P2P SOLAR · AC FLOW
                </span>
              </div>
            </div>

            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-light-surface-container-low border border-light-outline-variant rounded-sm">
              <span
                className={`w-2 h-2 rounded-full ${apiError ? 'bg-light-error' : 'bg-light-primary'}`}
                aria-hidden="true"
              />
              <span className="font-mono text-[11px] tabular-nums">{statusText}</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-6">
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wide text-light-on-surface-variant">
                Weather
              </span>
              <div className="inline-flex items-center p-1 bg-light-surface-container rounded border border-light-outline-variant gap-1">
                {WEATHER_OPTIONS.map((opt) => {
                  const selected = weather === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setWeather(opt.id)}
                      className={`inline-flex items-center gap-1 px-2 py-1 rounded-sm font-mono text-[11px] transition-colors ${
                        selected
                          ? 'bg-light-primary text-light-on-primary'
                          : 'text-light-on-surface-variant hover:text-light-on-surface'
                      }`}
                    >
                      <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                        {opt.icon}
                      </span>
                      {opt.id}
                    </button>
                  );
                })}
              </div>
            </div>

            <label className="inline-flex items-center gap-2 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="sr-only peer"
              />
              <span className="relative w-9 h-5 bg-light-surface-container-highest border border-light-outline rounded-full transition-colors peer-checked:bg-light-primary peer-checked:border-light-primary after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:w-3.5 after:h-3.5 after:bg-light-on-surface peer-checked:after:bg-light-on-primary after:rounded-full after:transition-transform peer-checked:after:translate-x-4" />
              <span className="text-[11px] font-semibold text-light-on-surface">Use Live Gemini LLM</span>
            </label>
          </div>
        </div>

        {/* 4-View Navigation */}
        <nav className="max-w-[1360px] mx-auto px-6 border-t border-light-outline-variant bg-light-surface-container-lowest">
          <div className="flex items-center gap-8 overflow-x-auto">
            {TABS.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`py-2.5 border-b-2 text-[13px] font-semibold whitespace-nowrap transition-colors ${
                    active
                      ? 'border-light-primary text-light-on-surface'
                      : 'border-transparent text-light-on-surface-variant hover:text-light-on-surface'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </nav>
      </header>

      {/* Legal Disclaimer Strip */}
      <div className="bg-light-surface-container-low border-b border-light-outline-variant">
        <div className="max-w-[1360px] mx-auto px-6 py-2 flex items-center gap-2">
          <span className="material-symbols-outlined text-[16px] text-light-on-surface-variant shrink-0" aria-hidden="true">
            info
          </span>
          <p className="text-xs text-light-on-surface-variant">
            <strong className="font-semibold text-light-on-surface">Regulatory Note:</strong> {disclaimer}
          </p>
        </div>
      </div>

      {/* Main Content */}
      <main className="flex-1 max-w-[1360px] w-full mx-auto px-6 py-8 flex flex-col gap-8">
        {apiError && (
          <div className="border border-light-error bg-light-error-container text-light-on-error-container rounded-md px-4 py-3 text-xs">
            <strong>Backend unreachable:</strong> Start FastAPI with{' '}
            <code className="font-mono">uvicorn api.main:app --reload</code> ({apiError}).
          </div>
        )}

        {/* VIEW 1: SIMULATION REPLAY */}
        {activeTab === 'sim' && (
          <>
            <section className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-light-outline-variant">
              <div>
                <h2 className="font-headline font-semibold text-[28px] leading-tight">Simulation Replay</h2>
                <p className="text-sm text-light-on-surface-variant mt-1">
                  96 intervals (15-min steps, <span className="font-mono">t = 0..95</span>) across{' '}
                  {config ? config.household_count : 10} homes · weather:{' '}
                  <span className="font-mono">{weather}</span>
                </p>
              </div>
              <button
                type="button"
                onClick={handleRunSimulation}
                disabled={simLoading}
                className="inline-flex items-center gap-2 px-4 py-2 bg-light-primary text-light-on-primary rounded border border-light-primary text-[13px] font-semibold hover:bg-light-primary-container disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  {simLoading ? 'progress_activity' : 'play_arrow'}
                </span>
                {simLoading ? 'Running…' : 'Run 96-Interval Simulation'}
              </button>
            </section>

            {simError && (
              <p className="text-xs text-light-error border border-light-error rounded px-3 py-2">{simError}</p>
            )}

            {!simData && !simLoading && (
              <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-8 text-center">
                <p className="text-sm text-light-on-surface-variant">
                  Click <strong>Run 96-Interval Simulation</strong> to execute a seeded day through the double auction and{' '}
                  <span className="font-mono">pandapower</span> AC load-flow guard.
                </p>
              </section>
            )}

            {simData && (
              <>
                <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-sm grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-light-outline-variant">
                  <article className="p-6 flex flex-col gap-2">
                    <div className="flex justify-between text-[11px] text-light-on-surface-variant">
                      <span className="font-semibold uppercase">Traded Energy</span>
                      <span className="font-mono">kWh</span>
                    </div>
                    <p className="font-display font-bold text-[40px] leading-none tabular-nums">
                      {simData.ledger_summary.total_quantity_kwh.toFixed(2)}
                    </p>
                    <p className="text-xs text-light-on-surface-variant tabular-nums">
                      {simData.ledger_summary.trade_count} settled trades
                    </p>
                  </article>
                  <article className="p-6 flex flex-col gap-2">
                    <div className="flex justify-between text-[11px] text-light-on-surface-variant">
                      <span className="font-semibold uppercase">Weighted Avg Price</span>
                      <span className="font-mono">INR/kWh</span>
                    </div>
                    <p className="font-display font-bold text-[40px] leading-none tabular-nums">
                      {simData.ledger_summary.weighted_avg_price_inr_per_kwh.toFixed(2)}
                    </p>
                    <p className="text-xs text-light-on-surface-variant tabular-nums">
                      Fees: ₹{simData.ledger_summary.total_fees_inr.toFixed(2)}
                    </p>
                  </article>
                  <article className="p-6 flex flex-col gap-2">
                    <div className="flex justify-between text-[11px] text-light-on-surface-variant">
                      <span className="font-semibold uppercase">Peak Feeder Voltage</span>
                      <span className="font-mono">pu</span>
                    </div>
                    <p className="font-display font-bold text-[40px] leading-none tabular-nums">
                      {simData.max_voltage_pu.toFixed(4)}
                    </p>
                    <p className="text-xs text-light-on-surface-variant tabular-nums">
                      Limits: 0.950 – 1.050 pu
                    </p>
                  </article>
                  <article className="p-6 flex flex-col gap-2">
                    <div className="flex justify-between text-[11px] text-light-on-surface-variant">
                      <span className="font-semibold uppercase">Violation Intervals</span>
                      <span className="font-mono">0..95</span>
                    </div>
                    <p
                      className={`font-display font-bold text-[40px] leading-none tabular-nums ${
                        simData.violation_intervals > 0 ? 'text-light-error' : ''
                      }`}
                    >
                      {simData.violation_intervals}
                    </p>
                    <p className="text-xs text-light-on-surface-variant">AC load-flow check</p>
                  </article>
                </section>

                <section className="grid grid-cols-1 lg:grid-cols-2 gap-md">
                  <TradedEnergyChart intervals={simData.intervals} />
                  <VoltageChart intervals={simData.intervals} />
                  <LoadingChart intervals={simData.intervals} peakLoading={simData.max_loading_percent} />
                </section>

                <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col gap-4">
                  <header className="flex justify-between items-center">
                    <h3 className="font-semibold text-base">Interval Outcome Breakdown</h3>
                    <span className="font-mono text-[11px] text-light-on-surface-variant tabular-nums">
                      Total: {simData.intervals_total} intervals
                    </span>
                  </header>
                  <div className="w-full h-3 bg-light-surface-container rounded-sm overflow-hidden flex border border-light-outline-variant">
                    <div
                      className="bg-light-primary h-full"
                      style={{ width: `${(simData.intervals_settled / 96) * 100}%` }}
                    />
                    <div
                      className="bg-light-secondary h-full"
                      style={{ width: `${(simData.intervals_recleared / 96) * 100}%` }}
                    />
                    <div
                      className="bg-light-error h-full"
                      style={{ width: `${(simData.intervals_rejected / 96) * 100}%` }}
                    />
                    <div
                      className="bg-light-surface-container-highest h-full"
                      style={{ width: `${(simData.intervals_no_deal / 96) * 100}%` }}
                    />
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                    {[
                      { label: 'Settled', value: simData.intervals_settled, cls: 'bg-light-primary' },
                      { label: 'Re-cleared', value: simData.intervals_recleared, cls: 'bg-light-secondary' },
                      { label: 'Rejected', value: simData.intervals_rejected, cls: 'bg-light-error' },
                      {
                        label: 'No-deal',
                        value: simData.intervals_no_deal,
                        cls: 'bg-light-surface-container-highest border border-light-outline-variant',
                      },
                    ].map((item) => (
                      <div key={item.label} className="p-2.5 border border-light-outline-variant rounded-sm">
                        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase text-light-on-surface-variant">
                          <span className={`w-2.5 h-2.5 rounded-sm ${item.cls}`} />
                          {item.label}
                        </div>
                        <p className="font-headline font-semibold text-xl mt-1 tabular-nums">{item.value}</p>
                      </div>
                    ))}
                  </div>
                </section>
              </>
            )}

            {config?.households && (
              <section className="flex flex-col gap-3">
                <div className="flex justify-between items-center">
                  <h3 className="font-semibold text-base">Community Households (H01–H10)</h3>
                  <span className="font-mono text-[11px] text-light-on-surface-variant tabular-nums">
                    Seed {config.seed} · {config.replay_date}
                  </span>
                </div>
                <div className="w-full overflow-x-auto bg-light-surface-container-lowest border border-light-outline-variant rounded-md">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-light-outline-variant bg-light-surface-container-low text-[11px] font-semibold uppercase text-light-on-surface-variant">
                        <th className="px-4 py-2.5">ID</th>
                        <th className="px-4 py-2.5">Bus ID</th>
                        <th className="px-4 py-2.5 text-right">Monthly Slab (kWh)</th>
                        <th className="px-4 py-2.5 text-right">PV (kW)</th>
                        <th className="px-4 py-2.5 text-right">Battery (kWh)</th>
                        <th className="px-4 py-2.5">Meter Type</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant text-[13px]">
                      {config.households.map((h) => (
                        <tr key={h.id} className="hover:bg-light-surface-container-low">
                          <td className="px-4 py-2 font-mono">{h.id}</td>
                          <td className="px-4 py-2 font-mono text-light-on-surface-variant">{h.bus}</td>
                          <td className="px-4 py-2 font-mono text-right tabular-nums">{h.monthly_units_kwh}</td>
                          <td className="px-4 py-2 font-mono text-right tabular-nums">{h.pv_capacity_kw.toFixed(1)}</td>
                          <td className="px-4 py-2 font-mono text-right tabular-nums">
                            {h.battery_capacity_kwh.toFixed(1)}
                          </td>
                          <td className="px-4 py-2">{h.meter_type}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}

        {/* VIEW 2: BASELINE COMPARISON */}
        {activeTab === 'eval' && (
          <>
            <section className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-light-outline-variant">
              <div>
                <h2 className="font-headline font-semibold text-[28px] leading-tight">Baseline Comparison</h2>
                <p className="text-sm text-light-on-surface-variant mt-1">
                  Economic &amp; physical comparison across 4 regimes for <span className="font-mono">{weather}</span>
                </p>
              </div>
              <button
                type="button"
                onClick={handleRunEvaluation}
                disabled={evalLoading}
                className="inline-flex items-center gap-2 px-4 py-2 bg-light-primary text-light-on-primary rounded border border-light-primary text-[13px] font-semibold hover:bg-light-primary-container disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  {evalLoading ? 'progress_activity' : 'analytics'}
                </span>
                {evalLoading ? 'Evaluating…' : 'Compare Against Baselines'}
              </button>
            </section>

            {evalError && (
              <p className="text-xs text-light-error border border-light-error rounded px-3 py-2">{evalError}</p>
            )}

            {!evalData && !evalLoading && (
              <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-8 text-center text-sm text-light-on-surface-variant">
                Click <strong>Compare Against Baselines</strong> to evaluate net metering, gross metering, unguarded P2P, and guarded P2P.
              </section>
            )}

            {evalData && (
              <>
                <section className="grid grid-cols-1 lg:grid-cols-[1.618fr_1fr] gap-md items-stretch">
                  <BaselineBarChart baselines={evalData.baselines} />
                  {(() => {
                    const guarded = evalData.baselines.find((b) => b.name === 'p2p_guarded');
                    if (!guarded) return null;
                    return (
                      <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-lg flex flex-col justify-between gap-lg">
                        <header className="flex items-center justify-between gap-sm border-b border-light-outline-variant pb-sm">
                          <h3 className="font-semibold text-title-md text-light-on-surface">Guarded P2P Advantage</h3>
                          <span className="font-mono text-mono-sm text-light-on-surface-variant">p2p_guarded</span>
                        </header>
                        <div className="flex flex-col gap-md">
                          <div>
                            <span className="text-label-sm uppercase text-light-on-surface-variant">Savings vs. Net Metering</span>
                            <p className="font-display font-bold text-display-lg-mobile md:text-display-lg text-light-on-surface tabular-nums">
                              {guarded.savings_vs_net_inr >= 0 ? '+' : ''}
                              {guarded.savings_vs_net_inr.toFixed(2)}
                            </p>
                            <span className="font-mono text-mono-sm text-light-on-surface-variant">
                              INR saved across 10 homes
                            </span>
                          </div>
                          <div className="grid grid-cols-2 gap-md pt-md border-t border-light-outline-variant">
                            <div>
                              <span className="text-label-sm uppercase text-light-on-surface-variant">Violations Prevented</span>
                              <p className="font-headline font-semibold text-headline-lg tabular-nums">
                                {guarded.violations_prevented}
                              </p>
                            </div>
                            <div>
                              <span className="text-label-sm uppercase text-light-on-surface-variant">Gini Fairness</span>
                              <p className="font-headline font-semibold text-headline-lg tabular-nums">
                                {guarded.gini_savings.toFixed(3)}
                              </p>
                            </div>
                          </div>
                        </div>
                        <p className="text-body-sm text-light-on-surface-variant">
                          AC-guarded clearing verifies bus voltages and loading limits before writing to the SQLite ledger.
                        </p>
                      </article>
                    );
                  })()}
                </section>

                <div className="w-full overflow-x-auto bg-light-surface-container-lowest border border-light-outline-variant rounded-md">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-light-outline-variant bg-light-surface-container-low text-label-sm uppercase text-light-on-surface-variant">
                        <th className="px-md py-sm">Case</th>
                        <th className="px-md py-sm text-right">Bill (INR)</th>
                        <th className="px-md py-sm text-right">Savings vs NM</th>
                        <th className="px-md py-sm text-right">Traded kWh</th>
                        <th className="px-md py-sm text-right">Fees (INR)</th>
                        <th className="px-md py-sm text-right">Self-Con %</th>
                        <th className="px-md py-sm text-right">Gini</th>
                        <th className="px-md py-sm text-right">Violations</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant text-body-sm">
                      {evalData.baselines.map((row) => {
                        const highlight = row.name === 'p2p_guarded';
                        return (
                          <tr
                            key={row.name}
                            className={highlight ? 'bg-light-surface-container-low font-semibold' : 'hover:bg-light-surface-container-low'}
                          >
                            <td className="px-md py-sm font-mono">{row.name}</td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.community_bill_inr.toFixed(2)}
                            </td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.savings_vs_net_inr >= 0 ? '+' : ''}
                              {row.savings_vs_net_inr.toFixed(2)}
                            </td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.traded_kwh.toFixed(3)}
                            </td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.fees_inr.toFixed(2)}
                            </td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.self_consumption_pct.toFixed(1)}%
                            </td>
                            <td className="px-md py-sm font-mono text-right tabular-nums">
                              {row.gini_savings.toFixed(3)}
                            </td>
                            <td
                              className={`px-md py-sm font-mono text-right tabular-nums ${
                                row.violations_observed > 0 ? 'text-light-error' : ''
                              }`}
                            >
                              {row.violations_observed}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}

        {/* VIEW 3: POLICY AGENTIC RAG */}
        {activeTab === 'rag' && (
          <>
            <section className="pb-4 border-b border-light-outline-variant">
              <h2 className="font-headline font-semibold text-[28px] leading-tight">Policy Agentic RAG</h2>
              <p className="text-sm text-light-on-surface-variant mt-1">
                Self-correcting retrieval with deterministic YAML figure validation against <span className="font-mono">config/*.yaml</span>.
              </p>
            </section>

            <section className="grid grid-cols-1 lg:grid-cols-[1.618fr_1fr] gap-lg items-start">
              <div className="flex flex-col gap-lg">
                <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-lg flex flex-col gap-md">
                  <label className="text-label-sm uppercase text-light-on-surface-variant">Policy Question</label>
                  <div className="flex flex-col sm:flex-row gap-sm">
                    <input
                      type="text"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Ask a tariff or P2P regulation question…"
                      className="flex-1 px-md py-sm text-body-md bg-light-surface border border-light-outline-variant rounded-sm focus:outline-none focus:border-light-primary"
                    />
                    <button
                      type="button"
                      onClick={() => handleAskPolicy()}
                      disabled={ragLoading}
                      className="inline-flex items-center justify-center gap-sm px-md py-sm bg-light-primary text-light-on-primary rounded border border-light-primary text-label-lg hover:bg-light-primary-container disabled:opacity-50 whitespace-nowrap"
                    >
                      <span className="material-symbols-outlined text-[18px]" aria-hidden="true">search</span>
                      {ragLoading ? 'Retrieving…' : 'Ask Policy Agent'}
                    </button>
                  </div>
                </section>

                {ragError && (
                  <p className="text-body-sm text-light-error border border-light-error rounded px-md py-sm">{ragError}</p>
                )}

                {ragData && (
                  <section className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-lg flex flex-col gap-md">
                    <div className="flex flex-wrap items-center gap-sm text-mono-sm font-mono">
                      <span className="px-sm py-xs border border-light-outline-variant bg-light-surface-container-low rounded-sm">
                        provider: {ragData.provider}
                      </span>
                      <span className="px-sm py-xs border border-light-outline-variant bg-light-surface-container-low rounded-sm">
                        attempts: {ragData.attempts} · rewrites: {ragData.used_rewrites.length}
                      </span>
                      <span
                        className={`px-sm py-xs rounded-sm font-semibold ${
                          ragData.validation.ok
                            ? 'bg-light-primary text-light-on-primary'
                            : 'bg-light-error text-white'
                        }`}
                      >
                        {ragData.validation.ok
                          ? `YAML: ok (${ragData.validation.matched_figures.length} matched)`
                          : `UNVERIFIED (${ragData.validation.unverified_figures.join(', ')})`}
                      </span>
                    </div>

                    <pre className="whitespace-pre-wrap font-body text-body-md text-light-on-surface">
                      {ragData.answer}
                    </pre>

                    <div className="flex flex-wrap gap-sm pt-sm border-t border-light-outline-variant">
                      {ragData.citations.map((cit) => (
                        <span
                          key={cit}
                          className="font-mono text-mono-sm px-sm py-xs border border-light-outline-variant rounded-sm bg-light-surface-container-low"
                        >
                          {cit}
                        </span>
                      ))}
                    </div>

                    <details className="border border-light-outline-variant rounded-sm bg-light-surface-container-low p-md">
                      <summary className="cursor-pointer font-mono text-mono-sm font-semibold">
                        Execution Trace (LangGraph · {ragData.trace.length} steps)
                      </summary>
                      <div className="mt-sm flex flex-col gap-xs font-mono text-mono-sm text-light-on-surface-variant">
                        {ragData.trace.map((step, i) => (
                          <div key={i}>{step}</div>
                        ))}
                      </div>
                    </details>
                  </section>
                )}
              </div>

              <aside className="flex flex-col gap-md">
                <div>
                  <h3 className="font-semibold text-title-md text-light-on-surface">Starter Questions</h3>
                  <p className="text-body-sm text-light-on-surface-variant">Select a prompt to run against the policy store</p>
                </div>
                <div className="flex flex-col gap-sm">
                  {STARTER_QUESTIONS.map((q, idx) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => handleAskPolicy(q)}
                      className="text-left bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-md flex flex-col gap-xs hover:border-light-primary hover:bg-light-surface-container-low transition-colors"
                    >
                      <span className="font-mono text-mono-sm text-light-on-surface-variant">
                        {String(idx + 1).padStart(2, '0')} · {idx === 0 ? 'TARIFFS & FEES' : idx === 1 ? 'TRADE CAPS' : 'REGULATORY'}
                      </span>
                      <span className="text-body-md text-light-on-surface">{q}</span>
                    </button>
                  ))}
                </div>
              </aside>
            </section>
          </>
        )}

        {/* VIEW 4: OWNER PREFERENCES */}
        {activeTab === 'pref' && (
          <>
            <section className="pb-4 border-b border-light-outline-variant">
              <h2 className="font-headline font-semibold text-[28px] leading-tight">Owner Preferences</h2>
              <p className="text-sm text-light-on-surface-variant mt-1">
                Convert natural-language household trading rules into structured <span className="font-mono">HouseholdConstraints</span>.
              </p>
            </section>

            <section className="grid grid-cols-1 lg:grid-cols-[1.618fr_1fr] gap-lg items-start">
              <div className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col gap-4">
                <label className="flex flex-col gap-1.5">
                  <span className="text-xs font-semibold uppercase text-light-on-surface-variant">
                    Natural-language instruction
                  </span>
                  <textarea
                    rows={3}
                    value={prefText}
                    onChange={(e) => setPrefText(e.target.value)}
                    className="px-3 py-2 text-sm border border-light-outline rounded-sm focus:outline-none focus:border-light-primary"
                  />
                </label>

                <div className="grid grid-cols-2 gap-3">
                  <label className="flex flex-col gap-1 text-xs">
                    <span className="text-light-on-surface-variant font-mono">default_max_buy</span>
                    <input
                      type="number"
                      step="0.1"
                      value={defaultMaxBuy}
                      onChange={(e) => setDefaultMaxBuy(e.target.value)}
                      className="px-2 py-1.5 font-mono border border-light-outline-variant rounded-sm"
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-xs">
                    <span className="text-light-on-surface-variant font-mono">default_min_sell</span>
                    <input
                      type="number"
                      step="0.1"
                      value={defaultMinSell}
                      onChange={(e) => setDefaultMinSell(e.target.value)}
                      className="px-2 py-1.5 font-mono border border-light-outline-variant rounded-sm"
                    />
                  </label>
                </div>

                <button
                  type="button"
                  onClick={handleParsePreferences}
                  disabled={prefLoading}
                  className="self-start inline-flex items-center gap-2 px-4 py-2 bg-light-primary text-light-on-primary rounded border border-light-primary text-[13px] font-semibold hover:bg-light-primary-container disabled:opacity-50"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">tune</span>
                  {prefLoading ? 'Parsing…' : 'Parse Constraints'}
                </button>
                {prefError && <p className="text-xs text-light-error">{prefError}</p>}
              </div>

              <div className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col justify-between gap-4">
                <h3 className="font-semibold text-base">Parsed Constraints Output</h3>
                {prefData ? (
                  <>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="p-4 border border-light-outline-variant rounded-sm">
                        <span className="font-mono text-[11px] uppercase text-light-on-surface-variant">
                          Max Buy (INR/kWh)
                        </span>
                        <p className="font-display font-bold text-3xl mt-1 tabular-nums">
                          {prefData.max_buy_inr_per_kwh.toFixed(2)}
                        </p>
                      </div>
                      <div className="p-4 border border-light-outline-variant rounded-sm">
                        <span className="font-mono text-[11px] uppercase text-light-on-surface-variant">
                          Min Sell (INR/kWh)
                        </span>
                        <p className="font-display font-bold text-3xl mt-1 tabular-nums">
                          {prefData.min_sell_inr_per_kwh.toFixed(2)}
                        </p>
                      </div>
                    </div>
                    <pre className="p-3 bg-light-surface-container-low border border-light-outline-variant rounded-sm font-mono text-xs overflow-x-auto">
                      {JSON.stringify(
                        {
                          max_buy_inr_per_kwh: prefData.max_buy_inr_per_kwh,
                          min_sell_inr_per_kwh: prefData.min_sell_inr_per_kwh,
                        },
                        null,
                        2
                      )}
                    </pre>
                  </>
                ) : (
                  <p className="text-sm text-light-on-surface-variant">
                    Submit an instruction to extract structured numeric trading limits.
                  </p>
                )}
              </div>
            </section>
          </>
        )}
      </main>

      <HeroFooter />
    </div>
  );
}
