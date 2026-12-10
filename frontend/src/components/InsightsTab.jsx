import React, { useEffect, useMemo, useRef } from 'react';
import Chart from 'chart.js/auto';
import { ChefHat } from 'lucide-react';
import {
  computeMonthlySpent,
  computeMonthlySpentByCategory,
  effectiveIncome,
  formatNumber,
  getFoodDeliveryStats,
  getMoMHistory,
} from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

export default function InsightsTab({ profile, expenses, accounts = [], darkMode, activeTourStep, onDismissTourStep }) {
  const allocCanvasRef = useRef(null);
  const subcatCanvasRef = useRef(null);
  const momCanvasRef = useRef(null);
  const chartsRef = useRef({ allocation: null, subcat: null, mom: null });

  const foodStats = useMemo(() => getFoodDeliveryStats(expenses, null, accounts), [expenses, accounts]);

  const spentByCategory = useMemo(() => computeMonthlySpentByCategory(expenses, null, accounts), [expenses, accounts]);

  const topCategories = useMemo(
    () =>
      Object.keys(spentByCategory)
        .map((k) => ({ cat: k, amt: spentByCategory[k] }))
        .filter((x) => x.amt > 0)
        .sort((a, b) => b.amt - a.amt)
        .slice(0, 3),
    [spentByCategory],
  );

  useEffect(() => {
    if (!profile) return undefined;

    const theme = darkMode ? 'dark' : 'light';
    const labelColor = theme === 'dark' ? '#94a3b8' : '#475569';
    const gridColor = theme === 'dark' ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.06)';
    const needsColor = theme === 'dark' ? '#a3e635' : '#16a34a';
    const wantsColor = theme === 'dark' ? '#f43f5e' : '#db2777';
    const savingsColor = theme === 'dark' ? '#06b6d4' : '#0891b2';
    const needsColorLight = theme === 'dark' ? 'rgba(163,230,53,0.18)' : 'rgba(22,163,74,0.18)';
    const wantsColorLight = theme === 'dark' ? 'rgba(244,63,94,0.18)' : 'rgba(219,39,119,0.18)';
    const savingsColorLight = theme === 'dark' ? 'rgba(6,182,212,0.18)' : 'rgba(8,145,178,0.18)';

    Object.values(chartsRef.current).forEach((inst) => {
      if (inst) inst.destroy();
    });

    const income = effectiveIncome(profile.income || 0, expenses, null, accounts);
    const spent = computeMonthlySpent(expenses, null, accounts);
    const splits = profile.budgetSplits || { needs: 50, wants: 30, savings: 20 };

    if (allocCanvasRef.current) {
      chartsRef.current.allocation = new Chart(allocCanvasRef.current.getContext('2d'), {
        type: 'bar',
        data: {
          labels: ['Needs', 'Wants', 'Savings'],
          datasets: [
            {
              label: 'Target Limit (₹)',
              data: [
                Math.round(income * (splits.needs / 100)),
                Math.round(income * (splits.wants / 100)),
                Math.round(income * (splits.savings / 100)),
              ],
              backgroundColor: [needsColorLight, wantsColorLight, savingsColorLight],
              borderColor: [needsColor, wantsColor, savingsColor],
              borderWidth: 1.5,
              borderRadius: 4,
            },
            {
              label: 'Actual Spent (₹)',
              data: [spent.Needs, spent.Wants, spent.Savings],
              backgroundColor: [needsColor, wantsColor, savingsColor],
              borderRadius: 4,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: 'bottom', labels: { color: labelColor, font: { size: 11 } } },
          },
          scales: {
            x: { ticks: { color: labelColor }, grid: { display: false } },
            y: { ticks: { color: labelColor }, grid: { color: gridColor } },
          },
        },
      });
    }

    const subcatLabels = Object.keys(spentByCategory).filter((k) => spentByCategory[k] > 0);
    const subcatValues = subcatLabels.map((k) => spentByCategory[k]);
    if (subcatCanvasRef.current) {
      chartsRef.current.subcat = new Chart(subcatCanvasRef.current.getContext('2d'), {
        type: 'bar',
        data: {
          labels: subcatLabels.length > 0 ? subcatLabels : ['No Spend Logged'],
          datasets: [
            {
              data: subcatValues.length > 0 ? subcatValues : [0],
              backgroundColor: '#6366f1',
              borderRadius: 5,
              barThickness: 15,
            },
          ],
        },
        options: {
          indexAxis: 'y',
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { color: gridColor }, ticks: { color: labelColor } },
            y: { grid: { display: false }, ticks: { color: labelColor } },
          },
        },
      });
    }

    const momData = getMoMHistory(profile, expenses);
    if (momCanvasRef.current) {
      chartsRef.current.mom = new Chart(momCanvasRef.current.getContext('2d'), {
        type: 'bar',
        data: {
          labels: momData.labels,
          datasets: [
            { label: 'Needs', data: momData.needs, backgroundColor: needsColor },
            { label: 'Wants', data: momData.wants, backgroundColor: wantsColor },
            { label: 'Savings', data: momData.savings, backgroundColor: savingsColor },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: 'bottom', labels: { color: labelColor, font: { size: 11 } } },
          },
          scales: {
            x: { stacked: true, grid: { display: false }, ticks: { color: labelColor } },
            y: { stacked: true, grid: { color: gridColor }, ticks: { color: labelColor } },
          },
        },
      });
    }

    return () => {
      Object.values(chartsRef.current).forEach((inst) => {
        if (inst) inst.destroy();
      });
      chartsRef.current = { allocation: null, subcat: null, mom: null };
    };
  }, [profile, expenses, spentByCategory, darkMode]);

  return (
    <div id="tab-insights" className="tab-content active">
      <div
        className="card widget-food"
        style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', marginBottom: '1.25rem' }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <ChefHat />
            <h3>Food Delivery Aggregate Tracker</h3>
          </div>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', marginTop: '0.5rem' }}>
            Looking at Food Delivery spending under the Wants bucket.
          </p>

          <div className="food-details">
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontSize: '0.9rem',
                borderBottom: '1px solid var(--border-color)',
                padding: '0.4rem 0',
              }}
            >
              <span>Monthly Delivery Orders:</span>
              <strong id="food-orders-count">{foodStats.count} orders</strong>
            </div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontSize: '0.9rem',
                borderBottom: '1px solid var(--border-color)',
                padding: '0.4rem 0',
              }}
            >
              <span>Total Spent:</span>
              <strong id="food-delivery-total">₹{formatNumber(foodStats.total)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.9rem', padding: '0.4rem 0' }}>
              <span>Average Cost per Meal:</span>
              <strong id="food-avg-cost">₹{formatNumber(foodStats.avg)}</strong>
            </div>
          </div>
        </div>
      </div>

      <div>
        <h3 style={{ fontSize: '1.2rem', marginBottom: '0.5rem' }}>Top 3 Spending Categories</h3>
        <div className="highlight-cards" id="top-categories-highlights">
          {topCategories.length === 0 ? (
            <p style={{ gridColumn: 'span 3', textAlign: 'center', color: 'var(--text-muted)' }}>
              No category expenditure logged
            </p>
          ) : (
            topCategories.map((item, idx) => (
              <div key={item.cat} className={`highlight-mini-card rank-${idx + 1}`}>
                <div className="rank">Rank #{idx + 1}</div>
                <h5>{item.cat}</h5>
                <div className="val">₹{formatNumber(item.amt)}</div>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="insights-charts-grid">
        <div className="card chart-card has-tour-tooltip">
          <TourTooltip step={7} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
          <h3>Actual vs Target Allocation</h3>
          <div className="chart-container">
            <canvas ref={allocCanvasRef} id="chart-allocation" />
          </div>
        </div>

        <div className="card chart-card">
          <h3>Category Spending Details</h3>
          <div className="chart-container">
            <canvas ref={subcatCanvasRef} id="chart-subcategories" />
          </div>
        </div>
      </div>

      <div className="card chart-card" style={{ minHeight: '280px' }}>
        <h3>Month-over-Month Comparison</h3>
        <div className="chart-container">
          <canvas ref={momCanvasRef} id="chart-mom" />
        </div>
      </div>
    </div>
  );
}
