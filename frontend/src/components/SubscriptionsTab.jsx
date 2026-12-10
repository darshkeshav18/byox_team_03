import React, { useMemo } from 'react';
import { CalendarHeart, Check, Edit3, Ghost, Plus, Receipt, Trash2 } from 'lucide-react';
import {
  computeSubscriptionsSummary,
  effectiveIncome,
  formatDate,
  formatNumber,
  ordinalSuffixOf,
} from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

function getBrandStyle(name) {
  const nl = String(name || '').toLowerCase();
  if (nl.includes('netflix')) return { cls: 'logo-netflix', code: 'N' };
  if (nl.includes('prime')) return { cls: 'logo-prime', code: 'P' };
  if (nl.includes('hotstar')) return { cls: 'logo-hotstar', code: 'H' };
  if (nl.includes('spotify')) return { cls: 'logo-spotify', code: 'S' };
  if (nl.includes('zee5')) return { cls: 'logo-zee5', code: 'Z' };
  return { cls: 'logo-custom', code: String(name || 'SB').substring(0, 2).toUpperCase() };
}

export default function SubscriptionsTab({
  profile,
  subscriptions,
  expenses,
  accounts = [],
  onOpenAddSubModal,
  onOpenEditSubModal,
  onDeleteSub,
  onEditLedgerExpense,
  onDeleteLedgerExpense,
  onLogSubActivity,
  activeTourStep,
  onDismissTourStep,
}) {
  const wantsBudget = useMemo(() => {
    const inc = effectiveIncome(profile?.income || 0, expenses, null, accounts);
    const wantsPct = profile?.budgetSplits?.wants ?? 30;
    return inc * (wantsPct / 100);
  }, [profile, expenses, accounts]);

  const summary = useMemo(
    () => computeSubscriptionsSummary(subscriptions, expenses, wantsBudget, null, accounts),
    [subscriptions, expenses, wantsBudget, accounts],
  );

  return (
    <div id="tab-subscriptions" className="tab-content active">
      <div className="subscription-stats">
        <div className="card metric-card has-tour-tooltip" style={{ borderTop: '3px solid var(--color-wants)' }}>
          <span className="metric-label">Monthly Subscription Drain</span>
          <span className="metric-value" id="sub-stat-total" style={{ color: 'var(--color-wants)' }}>
            ₹{formatNumber(summary.monthlyDrain)}/mo
          </span>
          <span className="metric-subtext" id="sub-stat-percentage">
            {summary.wantsBudgetPercent}% of Wants budget
          </span>
          <TourTooltip step={4} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
        </div>

        <div className="card metric-card" style={{ borderTop: '3px solid var(--color-warning)' }}>
          <span className="metric-label">Forgotten Subscriptions</span>
          <span className="metric-value" id="sub-stat-forgotten" style={{ color: 'var(--color-warning)' }}>
            {summary.forgottenCount}
          </span>
          <span className="metric-subtext">Unused for more than 30 days</span>
        </div>

        <div className="card metric-card" style={{ borderTop: '3px solid var(--color-accent)' }}>
          <span className="metric-label">Next Renewal Due</span>
          <span
            className="metric-value"
            id="sub-stat-renewal"
            style={{ fontSize: '1.5rem', paddingTop: '0.35rem', color: 'var(--color-accent)' }}
          >
            {summary.nextRenewal ? summary.nextRenewal.name : 'None'}
          </span>
          <span className="metric-subtext" id="sub-stat-renewal-countdown">
            {summary.nextRenewal
              ? `₹${formatNumber(summary.nextRenewal.cost)} due in ${summary.nextRenewal.daysLeft} days`
              : 'No active bills'}
          </span>
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.5rem' }}>
        <h3>Active Subscriptions</h3>
        <button type="button" className="btn btn-primary" onClick={onOpenAddSubModal}>
          <Plus style={{ width: '16px' }} /> Track Subscription
        </button>
      </div>

      {summary.subscriptions.length === 0 ? (
        <div id="subscriptions-empty-state" className="empty-state" style={{ width: '100%' }}>
          <CalendarHeart />
          <h4>No active subscriptions tracked</h4>
          <p>Add streaming, SaaS, or utilities to monitor monthly recurring drains.</p>
        </div>
      ) : (
        <div className="subscription-grid" id="subscriptions-container">
          {summary.subscriptions.map((sub) => {
            const brand = getBrandStyle(sub.name);
            return (
              <div key={`${sub.isFromExpenses ? 'exp' : 'sub'}-${sub.id || sub.name}`} className="card subscription-card">
                <div className="sub-header">
                  <div className="sub-logo-title">
                    <div className={`sub-logo ${brand.cls}`}>{brand.code}</div>
                    <div className="sub-title">
                      <h4 style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>{sub.name}</h4>
                      <span>Billing Day: {ordinalSuffixOf(sub.billingDate)}</span>
                    </div>
                  </div>
                  <div className="table-actions">
                    <button
                      type="button"
                      className="btn-table btn-table-edit"
                      onClick={() =>
                        sub.isFromExpenses ? onEditLedgerExpense(sub.id) : onOpenEditSubModal(sub)
                      }
                      aria-label="Edit subscription"
                    >
                      <Edit3 style={{ width: '16px' }} />
                    </button>
                    <button
                      type="button"
                      className="btn-table btn-table-delete"
                      onClick={() =>
                        sub.isFromExpenses ? onDeleteLedgerExpense(sub.id) : onDeleteSub(sub.id)
                      }
                      aria-label="Delete subscription"
                    >
                      <Trash2 style={{ width: '16px' }} />
                    </button>
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span className="sub-cost">
                    ₹{formatNumber(sub.cost)}
                    <span style={{ fontSize: '0.75rem', fontWeight: 'normal', color: 'var(--text-muted)' }}>/mo</span>
                  </span>
                  <div style={{ display: 'flex', gap: '0.25rem' }}>
                    {sub.isForgotten && (
                      <span className="forgotten-badge">
                        <Ghost style={{ width: '10px' }} /> Forgotten?
                      </span>
                    )}
                    {sub.isFromExpenses && (
                      <span
                        className="forgotten-badge"
                        style={{
                          background: 'rgba(99,102,241,0.12)',
                          color: 'var(--color-accent)',
                          border: '1px solid rgba(99,102,241,0.2)',
                        }}
                      >
                        <Receipt size={10} /> Ledger Auto
                      </span>
                    )}
                  </div>
                </div>

                <div className="sub-meta">
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span>Last Accessed:</span>
                    <span>{formatDate(sub.lastUsedDate)}</span>
                  </div>
                </div>

                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '0.4rem', fontSize: '0.75rem', marginTop: '0.25rem' }}
                  onClick={() => onLogSubActivity(sub.id, Boolean(sub.isFromExpenses))}
                >
                  <Check style={{ width: '12px' }} /> Mark Used Today
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
