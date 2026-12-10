import React, { useEffect, useMemo, useRef, useState } from 'react';
import Chart from 'chart.js/auto';
import { LineChart, Plus, TrendingUp } from 'lucide-react';
import { computeInvestmentSummary, formatDate, formatNumber } from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

export default function InvestmentsTab({
  profile,
  expenses,
  accounts = [],
  assetTypes,
  darkMode,
  onAddInvestment,
  onDeleteAssetHolding,
  activeTourStep,
  onDismissTourStep,
}) {
  const todayStr = new Date().toISOString().split('T')[0];
  const [name, setName] = useState('');
  const [assetType, setAssetType] = useState(assetTypes[0] || 'Mutual Funds');
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(todayStr);
  const [isRecurring, setIsRecurring] = useState(false);

  const chartCanvasRef = useRef(null);
  const chartInstanceRef = useRef(null);

  const summary = useMemo(
    () => computeInvestmentSummary(profile, expenses, null, assetTypes, accounts),
    [profile, expenses, assetTypes, accounts],
  );

  useEffect(() => {
    const canvas = chartCanvasRef.current;
    if (!canvas) return;

    if (chartInstanceRef.current) {
      chartInstanceRef.current.destroy();
      chartInstanceRef.current = null;
    }

    const theme = darkMode ? 'dark' : 'light';
    const labelColor = theme === 'dark' ? '#94a3b8' : '#475569';
    const needsColor = theme === 'dark' ? '#a3e635' : '#16a34a';
    const savingsColor = theme === 'dark' ? '#06b6d4' : '#0891b2';
    const wantsColor = theme === 'dark' ? '#f43f5e' : '#db2777';

    const labels = Object.keys(summary.allocationByType).filter((k) => summary.allocationByType[k] > 0);
    const data = labels.map((k) => summary.allocationByType[k]);

    if (labels.length === 0) {
      labels.push('No Assets Registered');
      data.push(1);
    }

    chartInstanceRef.current = new Chart(canvas.getContext('2d'), {
      type: 'doughnut',
      data: {
        labels,
        datasets: [
          {
            data,
            backgroundColor: [
              '#6366f1',
              needsColor,
              savingsColor,
              '#f97316',
              '#db2777',
              wantsColor,
              '#8b5cf6',
              '#64748b',
            ],
            borderWidth: 2,
            borderColor: theme === 'dark' ? '#05070f' : '#ffffff',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: labelColor, boxWidth: 12, font: { size: 11 } },
          },
        },
      },
    });

    return () => {
      if (chartInstanceRef.current) {
        chartInstanceRef.current.destroy();
        chartInstanceRef.current = null;
      }
    };
  }, [summary, darkMode]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmedName = name.trim();
    const amt = parseFloat(amount);
    if (!trimmedName || Number.isNaN(amt) || amt <= 0 || !date) return;

    onAddInvestment({
      name: trimmedName,
      assetType,
      amount: amt,
      date,
      isRecurring,
    });

    setName('');
    setAmount('');
    setDate(new Date().toISOString().split('T')[0]);
    setIsRecurring(false);
  };

  return (
    <div id="tab-investments" className="tab-content active">
      <div className="metrics-grid">
        <div
          className="card metric-card metric-saved"
          style={{
            background: 'linear-gradient(135deg, rgba(249, 115, 22, 0.16) 0%, rgba(139, 92, 246, 0.16) 100%)',
            borderColor: 'rgba(249, 115, 22, 0.22)',
          }}
        >
          <span className="metric-label">Total Investment Assets</span>
          <span className="metric-value" style={{ color: 'var(--color-warning)' }} id="inv-total-portfolio">
            ₹{formatNumber(summary.totalPortfolio)}
          </span>
          <span className="metric-subtext">Total active holdings valuation</span>
        </div>

        <div className="card metric-card metric-income">
          <span className="metric-label">Monthly SIP Investing Rate</span>
          <span className="metric-value" id="inv-monthly-rate">
            ₹{formatNumber(summary.monthlyRate)}/mo
          </span>
          <span className="metric-subtext" id="inv-rate-percentage">
            {summary.investedPercent}% of net income invested this month
          </span>
        </div>

        <div
          className="card metric-card metric-spent"
          style={{ background: 'var(--bg-card)', borderLeft: '4px solid var(--color-warning)' }}
        >
          <span className="metric-label">Projected Net Worth (5 Years)</span>
          <span className="metric-value" id="inv-projection-5yr" style={{ color: 'var(--text-primary)' }}>
            ₹{formatNumber(summary.projected5Yr)}
          </span>
          <span className="metric-subtext" id="inv-projection-sub">
            Estimated ₹{formatNumber(summary.principal5)} invested capital
          </span>
        </div>
      </div>

      <div className="investments-split-grid">
        <div className="card chart-card">
          <h3>Investment Allocation</h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginBottom: '0.75rem' }}>
            Holding distribution categorized by asset types.
          </p>
          <div className="chart-container">
            <canvas ref={chartCanvasRef} id="chart-investment-alloc" />
          </div>
        </div>

        <div className="card has-tour-tooltip" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <TourTooltip step={6} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--color-warning)' }}>
            <TrendingUp />
            <h3 style={{ fontSize: '1.25rem' }}>Log Investment Asset</h3>
          </div>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>
            Add stocks, mutual funds, gold, or other assets to your portfolio.
          </p>

          <form
            id="add-investment-form"
            onSubmit={handleSubmit}
            style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}
          >
            <div className="input-group">
              <label htmlFor="invest-name">Asset Name (e.g. HDFC Index Fund)</label>
              <input
                type="text"
                id="invest-name"
                className="input-field"
                placeholder="e.g. Parag Parikh Flexi Cap"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <div className="input-group" style={{ flex: 1 }}>
                <label htmlFor="invest-type">Asset Type</label>
                <select
                  id="invest-type"
                  className="input-field"
                  value={assetType}
                  onChange={(e) => setAssetType(e.target.value)}
                  required
                >
                  {assetTypes.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div className="input-group" style={{ flex: 1 }}>
                <label htmlFor="invest-amount">Amount (₹)</label>
                <input
                  type="number"
                  id="invest-amount"
                  className="input-field"
                  min={1}
                  placeholder="5000"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  required
                />
              </div>
            </div>

            <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
              <div className="input-group" style={{ flex: 1 }}>
                <label htmlFor="invest-date">Date Invested</label>
                <input
                  type="date"
                  id="invest-date"
                  className="input-field"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  required
                />
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '1.1rem', flex: 1 }}>
                <input
                  type="checkbox"
                  id="invest-recurring"
                  style={{ width: '18px', height: '18px', cursor: 'pointer' }}
                  checked={isRecurring}
                  onChange={(e) => setIsRecurring(e.target.checked)}
                />
                <label
                  htmlFor="invest-recurring"
                  style={{ fontSize: '0.85rem', cursor: 'pointer', fontWeight: 'normal', margin: 0 }}
                >
                  Is Monthly SIP
                </label>
              </div>
            </div>

            <button type="submit" className="btn btn-primary" style={{ marginTop: '0.5rem', width: '100%' }}>
              <Plus style={{ width: '16px' }} /> Log Investment Asset
            </button>
          </form>
        </div>
      </div>

      <div className="card">
        <h3>Asset Portfolio Holdings</h3>
        {summary.holdings.length === 0 ? (
          <div id="investments-empty" className="empty-state">
            <LineChart />
            <h4>No investment assets registered</h4>
            <p>Log a transaction under &quot;Savings&quot; and tick &quot;Mark as Investment Asset&quot; to track portfolio growth.</p>
          </div>
        ) : (
          <div className="table-wrapper" style={{ marginTop: '1rem' }}>
            <table id="investments-table">
              <thead>
                <tr>
                  <th>Asset Name</th>
                  <th>Asset Type</th>
                  <th>Amount Invested</th>
                  <th>Last Transaction</th>
                  <th style={{ width: '100px' }}>Actions</th>
                </tr>
              </thead>
              <tbody id="investments-table-body">
                {summary.holdings.map((h) => (
                  <tr key={`${h.type}_${h.name}`}>
                    <td data-label="Asset Name" style={{ fontWeight: 600, color: 'var(--text-primary)' }}>
                      {h.name}
                    </td>
                    <td data-label="Asset Type">
                      <span className="category-badge category-savings-badge">{h.type}</span>
                    </td>
                    <td data-label="Amount Invested" style={{ fontWeight: 700 }}>
                      ₹{formatNumber(h.amount)}
                    </td>
                    <td data-label="Last Transaction">{formatDate(h.lastDate)}</td>
                    <td data-label="Actions">
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{
                          padding: '0.3rem 0.5rem',
                          fontSize: '0.75rem',
                          color: 'var(--color-danger)',
                          borderColor: 'rgba(239,68,68,0.15)',
                        }}
                        onClick={() => onDeleteAssetHolding(h.type, h.name)}
                      >
                        Sell
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
