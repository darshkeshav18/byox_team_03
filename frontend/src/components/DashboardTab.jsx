import React, { useRef, useState } from 'react';
import {
  Activity,
  AlertCircle,
  ArrowDownLeft,
  ArrowUpRight,
  Bug,
  Eye,
  EyeOff,
  Info,
  Landmark,
  Mic,
  PieChart,
  PiggyBank,
  Plus,
  Receipt,
} from 'lucide-react';
import {
  computeDashboardSummary,
  formatDate,
  formatNumber,
  getCurrentMonthExpenses,
} from '../lib/budgetMath.js';
import { computeFinancialHealthScore } from '../lib/healthScore.js';
import TourTooltip from './TourTooltip.jsx';

export default function DashboardTab({
  profile,
  expenses,
  accounts = [],
  subscriptions = [],
  selectedAccountId = 'all',
  onSelectAccount,
  onConfigureAccount,
  onDismissNewAccount,
  onNavigateAccounts,
  hideBalance,
  onToggleBalanceVisibility,
  onRefresh,
  onQuickAction,
  onViewAllTransactions,
  onOpenBugReport,
  activeTourStep,
  onDismissTourStep,
}) {
  const containerRef = useRef(null);
  const touchStartY = useRef(0);
  const [ptrState, setPtrState] = useState('idle'); // idle | release | syncing

  if (!profile) return null;

  const activeAccounts = accounts.filter((a) => a && a.active !== false);
  const pendingSetup = activeAccounts.filter((a) => a.needsSetup);
  const selectedAccount =
    selectedAccountId && selectedAccountId !== 'all'
      ? activeAccounts.find((a) => a.id === selectedAccountId) || null
      : null;

  const visibleExpenses = selectedAccount
    ? expenses.filter((x) => x.accountId === selectedAccount.id)
    : expenses;
  const summary = computeDashboardSummary(profile, visibleExpenses, null, accounts);
  const health = computeFinancialHealthScore(profile, expenses, subscriptions, new Date(), accounts);
  const recentTxns = [...getCurrentMonthExpenses(visibleExpenses, null, accounts)]
    .sort((a, b) => new Date(b.date) - new Date(a.date))
    .slice(0, 5);

  const handleTouchStart = (e) => {
    if (containerRef.current && containerRef.current.scrollTop === 0) {
      touchStartY.current = e.touches[0].pageY;
    } else {
      touchStartY.current = 0;
    }
  };

  const handleTouchMove = (e) => {
    if (!touchStartY.current) return;
    const dist = e.touches[0].pageY - touchStartY.current;
    if (dist > 50) setPtrState('release');
  };

  const handleTouchEnd = () => {
    if (ptrState === 'release') {
      setPtrState('syncing');
      if (onRefresh) onRefresh();
      setTimeout(() => {
        setPtrState('idle');
        touchStartY.current = 0;
      }, 1000);
    } else {
      setPtrState('idle');
      touchStartY.current = 0;
    }
  };

  const bucketDescriptions = {
    Needs: 'Essentials, Rent, EMIs, Groceries',
    Wants: 'Dining, Swiggy, Shopping, OTT',
    Savings: 'SIP, Investments, Goals',
  };

  return (
    <div
      id="tab-dashboard"
      ref={containerRef}
      className="tab-content active"
      onTouchStart={handleTouchStart}
      onTouchMove={handleTouchMove}
      onTouchEnd={handleTouchEnd}
    >
      <div
        id="pull-to-refresh-indicator"
        className={`pull-to-refresh-container ${ptrState !== 'idle' ? 'active' : ''}`}
      >
        <div className="pull-to-refresh-spinner" />
        <span>{ptrState === 'syncing' ? 'Syncing...' : 'Pull to refresh...'}</span>
      </div>

      {/* New Account Prompt Banner */}
      {pendingSetup.length > 0 && (
        <div className="new-account-banner" role="region" aria-label="New account detected">
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <AlertCircle size={18} style={{ color: 'var(--color-accent)', flexShrink: 0 }} />
            <span style={{ fontSize: '0.86rem' }}>
              <strong>
                New account detected: {pendingSetup[0].bank}
                {pendingSetup[0].maskedLast4 ? ` •••• ${pendingSetup[0].maskedLast4}` : ''}
              </strong>{' '}
              — Name it, confirm type, and choose whether it counts in your budget.
            </span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button
              type="button"
              className="btn btn-primary"
              style={{ fontSize: '0.78rem', padding: '0.35rem 0.7rem' }}
              onClick={() => onConfigureAccount?.(pendingSetup[0])}
            >
              Configure
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ fontSize: '0.78rem', padding: '0.35rem 0.7rem' }}
              onClick={() => onDismissNewAccount?.(pendingSetup[0].id)}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Account Scope Switcher */}
      {activeAccounts.length > 0 && (
        <div className="account-switcher-bar">
          <div className="account-switcher-left">
            <Landmark size={15} style={{ color: 'var(--color-accent)' }} />
            <label htmlFor="dash-account-switcher">Account Scope</label>
            <select
              id="dash-account-switcher"
              className="select-filter"
              value={selectedAccount ? selectedAccount.id : 'all'}
              onChange={(e) => onSelectAccount?.(e.target.value)}
            >
              <option value="all">All Budget Accounts ({activeAccounts.filter((a) => a.includeInBudget !== false).length})</option>
              {activeAccounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.nickname}
                  {a.maskedLast4 ? ` (••${a.maskedLast4})` : ''}
                  {a.includeInBudget === false ? ' [Excluded]' : ''}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ fontSize: '0.78rem', padding: '0.35rem 0.75rem' }}
            onClick={onNavigateAccounts}
          >
            Manage Accounts ({activeAccounts.length})
          </button>
        </div>
      )}

      {/* Balance & Summary Metrics */}
      <div className="dashboard-top-grid">
        <div className="card grand-balance-card has-tour-tooltip">
          <div className="balance-card-header">
            <span>
              {selectedAccount
                ? `${selectedAccount.nickname} Balance`
                : 'Available Balance'}
            </span>
            <span
              id="balance-toggle-eye"
              onClick={onToggleBalanceVisibility}
              style={{ opacity: 0.85, cursor: 'pointer', display: 'inline-flex' }}
              role="button"
              tabIndex={0}
              aria-label="Toggle balance visibility"
            >
              {hideBalance ? <EyeOff style={{ width: '16px' }} /> : <Eye style={{ width: '16px' }} />}
            </span>
          </div>
          <h1 className="balance-amount" id="dash-remaining-balance">
            {hideBalance
              ? '••••••'
              : selectedAccount
                ? selectedAccount.balance !== null && selectedAccount.balance !== undefined
                  ? `₹${formatNumber(selectedAccount.balance)}`
                  : 'Not tracked'
                : `₹${formatNumber(summary.availableBalance)}`}
          </h1>
          <p className="account-number">
            {selectedAccount
              ? `${selectedAccount.bank}${selectedAccount.maskedLast4 ? ` · •••• ${selectedAccount.maskedLast4}` : ''} · Budget left ₹${formatNumber(summary.remaining)}`
              : summary.balanceSource === 'accounts'
                ? `Across ${summary.trackedAccountCount} included bank account(s) · Budget left ₹${formatNumber(summary.remaining)}`
                : 'Monthly Budget Pool (no tracked bank balances yet)'}
          </p>
          <div className="balance-actions">
            <button
              type="button"
              className="btn balance-btn"
              style={{ flex: 1 }}
              onClick={() => onQuickAction('income')}
            >
              <Plus style={{ width: '14px' }} /> Add Money
            </button>
            <button
              type="button"
              id="btn-dash-health-pill"
              className="btn health-score-pill-btn"
              onClick={() => onQuickAction('insights')}
              title={`Financial Health Score: ${health.score}/100 · Weakest area: ${health.weakestFactor}`}
            >
              <Activity size={14} />
              <span>Health {health.score}/100 ({health.grade})</span>
            </button>
          </div>
          <TourTooltip step={1} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
        </div>

        <div className="metrics-side-grid" style={{ gridTemplateRows: 'repeat(3, 1fr)', height: '100%' }}>
          <div className="card metric-card metric-income" style={{ borderLeft: '4px solid var(--color-needs)' }}>
            <span className="metric-label">Monthly Income</span>
            <span className="metric-value" id="dash-monthly-income" style={{ color: 'var(--color-needs)' }}>
              ₹{formatNumber(summary.effectiveIncome)}
            </span>
            <span className="metric-subtext" id="dash-base-income">
              Base: ₹{formatNumber(summary.baseIncome)}
            </span>
          </div>
          <div className="card metric-card metric-income">
            <span className="metric-label">Total Saved</span>
            <span className="metric-value" id="dash-total-saved">
              ₹{formatNumber(summary.totalSaved)}
            </span>
            <span className="metric-subtext" id="dash-saved-percent">
              {summary.savedPercent}% of income saved
            </span>
          </div>
          <div className="card metric-card metric-spent">
            <span className="metric-label">Total Spent</span>
            <span className="metric-value" id="dash-total-spent">
              ₹{formatNumber(summary.totalSpent)}
            </span>
            <span className="metric-subtext" id="dash-spent-percent">
              {summary.spentPercent}% of income spent
            </span>
          </div>
        </div>
      </div>

      {/* Quick Actions Grid */}
      <div className="quick-actions-section">
        <h3>Quick Actions</h3>
        <div className="quick-actions-grid">
          <div className="quick-action-card" onClick={() => onQuickAction('expense')}>
            <div
              className="quick-action-icon"
              style={{ background: 'rgba(99, 102, 241, 0.1)', color: 'var(--color-accent)' }}
            >
              <Plus />
            </div>
            <span>Log Spend</span>
          </div>
          <div className="quick-action-card" id="btn-dash-voice-add" onClick={() => onQuickAction('voice')}>
            <div
              className="quick-action-icon"
              style={{ background: 'rgba(99, 102, 241, 0.14)', color: 'var(--color-accent)' }}
            >
              <Mic />
            </div>
            <span>Voice Add</span>
          </div>
          <div className="quick-action-card" onClick={() => onQuickAction('subscription')}>
            <div
              className="quick-action-icon"
              style={{ background: 'rgba(244, 63, 94, 0.1)', color: 'var(--color-wants)' }}
            >
              <Receipt />
            </div>
            <span>Add Bill</span>
          </div>
          <div className="quick-action-card" onClick={() => onQuickAction('goal')}>
            <div
              className="quick-action-icon"
              style={{ background: 'rgba(6, 182, 212, 0.1)', color: 'var(--color-savings)' }}
            >
              <PiggyBank />
            </div>
            <span>Add Goal</span>
          </div>
          <div className="quick-action-card" onClick={() => onQuickAction('insights')}>
            <div
              className="quick-action-icon"
              style={{ background: 'rgba(249, 115, 22, 0.1)', color: 'var(--color-investments)' }}
            >
              <PieChart />
            </div>
            <span>Analytics</span>
          </div>
        </div>
      </div>

      {/* Allocation Progress Section */}
      <h2 style={{ fontSize: '1.4rem', marginTop: '0.5rem' }}>Allocation Progress</h2>
      <div className="buckets-grid">
        {['Needs', 'Wants', 'Savings'].map((b) => {
          const info = summary.buckets[b];
          const lower = b.toLowerCase();
          const overdrawn = info.remaining < 0;
          const barClass =
            info.spent >= info.targetLimit && info.targetLimit > 0
              ? 'progress-bar danger'
              : info.spent >= info.targetLimit * 0.8 && info.targetLimit > 0
              ? 'progress-bar warning'
              : 'progress-bar';

          return (
            <div key={b} className={`card bucket-card bucket-${lower}${b === 'Needs' ? ' has-tour-tooltip' : ''}`}>
              <div className="bucket-header">
                <div className="bucket-title-group">
                  <h3>{b}</h3>
                  <span>{bucketDescriptions[b]}</span>
                </div>
                <span className="bucket-percentage-pill" id={`badge-${lower}-pct`}>
                  {info.splitPercent}% (₹{formatNumber(info.targetLimit)})
                </span>
              </div>
              <div className="bucket-progress-wrapper">
                <div className="progress-track">
                  <div
                    id={`progress-bar-${lower}`}
                    className={barClass}
                    style={{ width: `${info.percentUsed}%` }}
                  />
                </div>
                <div className="bucket-details">
                  <span className="bucket-spent" id={`spent-${lower}`}>
                    ₹{formatNumber(info.spent)} spent
                  </span>
                  <span
                    className={`bucket-remaining ${overdrawn ? 'exhausted' : ''}`}
                    id={`remaining-${lower}`}
                  >
                    {overdrawn
                      ? `₹${formatNumber(Math.abs(info.remaining))} overdrawn`
                      : `₹${formatNumber(info.remaining)} left`}
                  </span>
                </div>
              </div>
              <div className="daily-recomm-text" id={`recomm-${lower}`}>
                <Info />
                {b === 'Savings' ? (
                  <span>Linked targets compound balance.</span>
                ) : (
                  <span>
                    Recommended allowance: <strong>₹{formatNumber(info.dailyAllowance)}/day</strong> for{' '}
                    {info.remainingDays} days.
                  </span>
                )}
              </div>
              {b === 'Needs' && (
                <TourTooltip step={2} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
              )}
            </div>
          );
        })}
      </div>

      {/* Recent Transactions List */}
      <div className="dashboard-advisor-grid">
        <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              borderBottom: '1px solid var(--border-color)',
              paddingBottom: '0.75rem',
            }}
          >
            <h3>Recent Transactions</h3>
            <button
              type="button"
              className="btn-secondary"
              style={{ padding: '0.4rem 0.8rem', fontSize: '0.8rem' }}
              onClick={onViewAllTransactions}
            >
              View All
            </button>
          </div>
          <div className="recent-transactions-list" id="dash-recent-list">
            {recentTxns.length === 0 ? (
              <div
                style={{
                  textAlign: 'center',
                  padding: '2rem',
                  color: 'var(--text-secondary)',
                  fontSize: '0.875rem',
                }}
              >
                No recent transactions logged
              </div>
            ) : (
              recentTxns.map((exp) => {
                const isCreditStyle = exp.bucket === 'Savings';
                return (
                  <div key={exp.id || `${exp.date}-${exp.amount}-${exp.note}`} className="txn-list-item">
                    <div className="txn-left">
                      <div className={`txn-icon-badge ${isCreditStyle ? 'txn-icon-credit' : 'txn-icon-debit'}`}>
                        {isCreditStyle ? <ArrowDownLeft size={16} /> : <ArrowUpRight size={16} />}
                      </div>
                      <div className="txn-details">
                        <h4>{exp.note || exp.category}</h4>
                        <span>
                          {formatDate(exp.date)} • {exp.category}
                        </span>
                      </div>
                    </div>
                    <div className="txn-right">
                      <span className={`txn-amount ${isCreditStyle ? 'txn-amount-credit' : 'txn-amount-debit'}`}>
                        {isCreditStyle ? '+' : '-'}₹{formatNumber(exp.amount)}
                      </span>
                      <span className="txn-bucket-label">
                        {exp.accountLabel ? `${exp.accountLabel} · ${exp.bucket}` : exp.bucket}
                      </span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {onOpenBugReport && (
        <div className="dashboard-footer-bar">
          <span>Notice an issue or calculation mismatch?</span>
          <button
            type="button"
            id="btn-dash-bug-report"
            className="btn btn-secondary"
            style={{ padding: '0.38rem 0.75rem', fontSize: '0.78rem' }}
            onClick={onOpenBugReport}
          >
            <Bug size={14} /> Report a Bug
          </button>
        </div>
      )}
    </div>
  );
}
