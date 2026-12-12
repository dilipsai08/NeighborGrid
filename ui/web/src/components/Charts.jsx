export function TradedEnergyChart({ intervals }) {
  const peak = Math.max(1.0, ...intervals.map((r) => r.traded_kwh || 0));
  const yMax = Math.ceil(peak * 1.15 * 10) / 10;

  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col gap-4">
      <header className="flex items-center justify-between gap-2">
        <div>
          <h3 className="font-body font-semibold text-base text-light-on-surface">
            Traded Energy per Interval
          </h3>
          <p className="text-xs text-light-on-surface-variant">
            kWh cleared per 15-min interval (t = 0..95)
          </p>
        </div>
        <span className="font-mono text-[11px] text-light-on-surface-variant tabular-nums">
          Peak {peak.toFixed(2)} kWh
        </span>
      </header>
      <div className="w-full overflow-hidden">
        <svg viewBox="0 0 600 180" className="w-full h-auto block" role="img" aria-label="Traded energy per interval">
          <line x1="36" y1="20" x2="588" y2="20" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="36" y1="65" x2="588" y2="65" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="36" y1="110" x2="588" y2="110" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="36" y1="155" x2="588" y2="155" stroke="#C4C7C7" strokeWidth="1" />
          <text x="30" y="24" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">
            {yMax.toFixed(1)}
          </text>
          <text x="30" y="69" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">
            {(yMax * 0.66).toFixed(1)}
          </text>
          <text x="30" y="114" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">
            {(yMax * 0.33).toFixed(1)}
          </text>
          <text x="30" y="158" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">
            0.0
          </text>
          <text x="36" y="172" textAnchor="start" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=0 (00:00)</text>
          <text x="174" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=24 (06:00)</text>
          <text x="312" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=48 (12:00)</text>
          <text x="450" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=72 (18:00)</text>
          <text x="588" y="172" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=95</text>
          {intervals.map((rep) => {
            const h = Math.min(135, ((rep.traded_kwh || 0) / yMax) * 135);
            const x = 36 + rep.t * (552 / 96);
            const y = 155 - h;
            return (
              <rect
                key={rep.t}
                x={x.toFixed(1)}
                y={y.toFixed(1)}
                width="4.2"
                height={h.toFixed(1)}
                fill={rep.outcome === 'rejected' ? '#BA1A1A' : '#1C1B1B'}
              >
                <title>{`t=${rep.t}: ${(rep.traded_kwh || 0).toFixed(3)} kWh (${rep.outcome})`}</title>
              </rect>
            );
          })}
        </svg>
      </div>
    </article>
  );
}

export function VoltageChart({ intervals }) {
  const points = intervals
    .map((rep) => {
      const pu = rep.grid_check?.max_voltage_pu ?? 1.0;
      const clamped = Math.max(0.94, Math.min(1.06, pu));
      const x = 36 + rep.t * (552 / 95);
      const y = 85 - ((clamped - 1.0) / 0.05) * 53;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col gap-4">
      <header className="flex items-center justify-between gap-2">
        <div>
          <h3 className="font-body font-semibold text-base text-light-on-surface">
            Peak Feeder Voltage (pu)
          </h3>
          <p className="text-xs text-light-on-surface-variant">
            Max bus voltage with 0.95 / 1.05 pu safe band
          </p>
        </div>
        <span className="font-mono text-[11px] text-light-on-surface-variant tabular-nums">
          Limit ±0.05 pu
        </span>
      </header>
      <div className="w-full overflow-hidden">
        <svg viewBox="0 0 600 180" className="w-full h-auto block" role="img" aria-label="Peak feeder voltage in pu">
          <rect x="36" y="32" width="552" height="106" fill="#F7F3F2" />
          <line x1="36" y1="32" x2="588" y2="32" stroke="#1C1B1B" strokeWidth="1" strokeDasharray="4 3" />
          <line x1="36" y1="85" x2="588" y2="85" stroke="#C4C7C7" strokeWidth="1" />
          <line x1="36" y1="138" x2="588" y2="138" stroke="#1C1B1B" strokeWidth="1" strokeDasharray="4 3" />
          <text x="30" y="36" textAnchor="end" fill="#1C1B1B" fontFamily="Red Hat Mono, monospace" fontSize="10">1.05</text>
          <text x="30" y="89" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">1.00</text>
          <text x="30" y="142" textAnchor="end" fill="#1C1B1B" fontFamily="Red Hat Mono, monospace" fontSize="10">0.95</text>
          <text x="36" y="172" textAnchor="start" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=0</text>
          <text x="174" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=24</text>
          <text x="312" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=48</text>
          <text x="450" y="172" textAnchor="middle" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=72</text>
          <text x="588" y="172" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">t=95</text>
          <polyline fill="none" stroke="#000000" strokeWidth="1.75" points={points} />
        </svg>
      </div>
    </article>
  );
}

export function LoadingChart({ intervals, peakLoading }) {
  const pts = intervals.map((rep) => {
    const pct = Math.min(100, Math.max(0, rep.grid_check?.max_loading_percent ?? 0));
    const x = 40 + rep.t * (1144 / 95);
    const y = 116 - (pct / 100) * 96;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const line = pts.join(' ');
  const area = `40,116 ${line} 1184,116`;

  return (
    <article className="lg:col-span-2 bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-6 flex flex-col gap-4">
      <header className="flex items-center justify-between gap-2">
        <div>
          <h3 className="font-body font-semibold text-base text-light-on-surface">
            Max Line &amp; Transformer Loading (%)
          </h3>
          <p className="text-xs text-light-on-surface-variant">
            Branch &amp; transformer peak loading across 96 intervals
          </p>
        </div>
        <span className="font-mono text-[11px] text-light-on-surface-variant tabular-nums">
          Peak {peakLoading.toFixed(2)}%
        </span>
      </header>
      <div className="w-full overflow-hidden">
        <svg viewBox="0 0 1200 140" className="w-full h-auto block" role="img" aria-label="Max feeder loading percentage">
          <line x1="40" y1="20" x2="1184" y2="20" stroke="#1C1B1B" strokeWidth="1" strokeDasharray="4 3" />
          <line x1="40" y1="68" x2="1184" y2="68" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="40" y1="116" x2="1184" y2="116" stroke="#C4C7C7" strokeWidth="1" />
          <text x="34" y="24" textAnchor="end" fill="#1C1B1B" fontFamily="Red Hat Mono, monospace" fontSize="10">100%</text>
          <text x="34" y="72" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">50%</text>
          <text x="34" y="120" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="10">0%</text>
          <polygon fill="#E5E2E1" points={area} />
          <polyline fill="none" stroke="#000000" strokeWidth="1.5" points={line} />
        </svg>
      </div>
    </article>
  );
}

export function BaselineBarChart({ baselines }) {
  const maxVal = Math.max(
    100,
    ...baselines.flatMap((b) => [Math.abs(b.community_bill_inr || 0), Math.max(0, b.savings_vs_net_inr || 0)])
  );
  const yMax = Math.ceil(maxVal / 200) * 200;
  const groupWidth = 606 / Math.max(1, baselines.length);

  return (
    <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-md p-lg flex flex-col gap-md">
      <header className="flex items-center justify-between gap-sm">
        <div>
          <h3 className="font-body font-semibold text-title-md text-light-on-surface">
            Community Bill vs. Savings (INR)
          </h3>
          <p className="text-body-sm text-light-on-surface-variant">
            Total community bill (solid) and savings vs. net metering (outlined)
          </p>
        </div>
        <span className="font-mono text-mono-sm text-light-on-surface-variant tabular-nums">
          INR / day
        </span>
      </header>
      <div className="w-full overflow-hidden">
        <svg viewBox="0 0 680 240" className="w-full h-auto block" role="img" aria-label="Grouped bar chart comparing Community Bill and Savings vs Net Metering">
          <line x1="54" y1="24" x2="660" y2="24" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="54" y1="80" x2="660" y2="80" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="54" y1="136" x2="660" y2="136" stroke="#E5E2E1" strokeWidth="1" strokeDasharray="3 3" />
          <line x1="54" y1="192" x2="660" y2="192" stroke="#1C1B1B" strokeWidth="1" />
          <text x="46" y="28" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="11">{yMax}</text>
          <text x="46" y="84" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="11">{Math.round(yMax * 0.66)}</text>
          <text x="46" y="140" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="11">{Math.round(yMax * 0.33)}</text>
          <text x="46" y="196" textAnchor="end" fill="#444748" fontFamily="Red Hat Mono, monospace" fontSize="11">0</text>
          {baselines.map((r, idx) => {
            const gx = 74 + idx * groupWidth;
            const billH = Math.max(2, (Math.max(0, r.community_bill_inr) / yMax) * 168);
            const savH = Math.max(2, (Math.max(0, r.savings_vs_net_inr) / yMax) * 168);
            return (
              <g key={r.name}>
                <rect x={gx} y={192 - billH} width="38" height={billH} fill="#000000">
                  <title>{`${r.name} bill: INR ${r.community_bill_inr.toFixed(2)}`}</title>
                </rect>
                <rect x={gx + 44} y={192 - savH} width="38" height={savH} fill="#FFFFFF" stroke="#000000" strokeWidth="1.5">
                  <title>{`${r.name} savings vs NM: INR ${r.savings_vs_net_inr.toFixed(2)}`}</title>
                </rect>
                <text x={gx + 41} y="214" textAnchor="middle" fill="#1C1B1B" fontFamily="Red Hat Mono, monospace" fontSize="11">
                  {r.name}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </article>
  );
}
