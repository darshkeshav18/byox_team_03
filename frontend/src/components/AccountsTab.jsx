import React, { useState } from 'react';
import {
  AlertCircle,
  CreditCard,
  Edit3,
  Landmark,
  Merge,
  Plus,
  PowerOff,
  Trash2,
  Wallet,
} from 'lucide-react';
import { formatNumber } from '../lib/budgetMath.js';

const TYPE_LABELS = {
  savings: 'Savings',
  current: 'Current',
  credit_card: 'Credit Card',
  wallet: 'Wallet',
  other: 'Other',
};

export default function AccountsTab({
  accounts = [],
  onOpenAccountModal,
  onUpdateAccount,
  onMergeAccounts,
  onDeactivateAccount,
  onDeleteAccount,
  onFilterLedgerByAccount,
}) {
  const [mergeSourceByTarget, setMergeSourceByTarget] = useState({});

  const activeAccounts = accounts.filter((a) => a.active !== false);
  const inactiveAccounts = accounts.filter((a) => a.active === false);
  const pendingSetup = activeAccounts.filter((a) => a.needsSetup);

  const renderTypeIcon = (type) => {
    if (type === 'credit_card') return <CreditCard size={18} />;
    if (type === 'wallet') return <Wallet size={18} />;
    return <Landmark size={18} />;
  };

  return (
    <div id="tab-accounts" className="tab-content active">
      {pendingSetup.map((acct) => (
        <div key={acct.id} className="new-account-banner" role="region" aria-label="New account detected">
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.65rem' }}>
            <AlertCircle size={18} style={{ color: 'var(--color-accent)', flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>
                New account detected: {acct.bank}
                {acct.maskedLast4 ? ` •••• ${acct.maskedLast4}` : ''}
              </strong>
              <p style={{ margin: '0.2rem 0 0', fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                Confirm its nickname, account type (Savings or Credit Card), and whether it should count toward your
                common MoneyWise budget and balance.
              </p>
            </div>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onOpenAccountModal(acct)}
            >
              Configure Account
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => onUpdateAccount(acct.id, { needsSetup: false })}
            >
              Looks Good
            </button>
          </div>
        </div>
      ))}

      <div className="card accounts-header-card">
        <div className="accounts-header-row">
          <div>
            <h3>Connected &amp; Manual Accounts</h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.84rem', marginTop: '0.25rem' }}>
              Each bank account or credit card tracks its own balance. Credit card purchases count in 50/30/20 at
              purchase time; credit card bill payments and own-account transfers are excluded from spend totals.
            </p>
          </div>
          <button type="button" id="btn-add-account" className="btn btn-primary" onClick={() => onOpenAccountModal(null)}>
            <Plus size={16} /> Add Account
          </button>
        </div>

        {activeAccounts.length === 0 ? (
          <div className="empty-state" id="accounts-empty-state">
            <Landmark />
            <h4>No accounts configured yet</h4>
            <p>
              Add your SBI savings, Axis bill-payment account, or credit card to track per-account balances and prevent
              double counting.
            </p>
          </div>
        ) : (
          <div className="accounts-grid">
            {activeAccounts.map((acct) => {
              const otherTargets = activeAccounts.filter((o) => o.id !== acct.id);
              const selectedMergeSource = mergeSourceByTarget[acct.id] || '';
              const isCard = acct.accountType === 'credit_card';

              return (
                <div key={acct.id} className="card account-item-card" data-account-id={acct.id}>
                  <div className="account-item-head">
                    <div className="account-identity">
                      <span className="account-icon-box">{renderTypeIcon(acct.accountType)}</span>
                      <div>
                        <div className="account-title-line">
                          <strong>{acct.nickname}</strong>
                          <span className="account-type-badge">{TYPE_LABELS[acct.accountType] || acct.accountType}</span>
                        </div>
                        <span className="account-meta-sub">
                          {acct.bank}
                          {acct.maskedLast4 ? ` · •••• ${acct.maskedLast4}` : ' · No masked digits'}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn-icon"
                      onClick={() => onOpenAccountModal(acct)}
                      aria-label={`Configure ${acct.nickname}`}
                      title="Configure account"
                    >
                      <Edit3 size={15} />
                    </button>
                  </div>

                  <div className="account-balance-block">
                    {acct.balance !== null && acct.balance !== undefined ? (
                      <>
                        <span className="account-balance-label">{isCard ? 'Card Balance / Statement' : 'Available Balance'}</span>
                        <span className="account-balance-value">₹{formatNumber(acct.balance)}</span>
                        {acct.balanceAsOf && <span className="account-balance-asof">Updated {acct.balanceAsOf}</span>}
                      </>
                    ) : (
                      <>
                        <span className="account-balance-label">{isCard ? 'Card Monthly Spend' : 'Balance Status'}</span>
                        <span className="account-not-tracked">Not tracked</span>
                      </>
                    )}
                    {isCard && acct.creditLimit !== null && acct.creditLimit !== undefined && (
                      <span className="account-balance-asof">Avl Limit: ₹{formatNumber(acct.creditLimit)}</span>
                    )}
                    <div className="account-spend-line">
                      <span>This month spend: ₹{formatNumber(acct.currentMonthSpend || 0)}</span>
                      <button
                        type="button"
                        className="account-ledger-link"
                        onClick={() => onFilterLedgerByAccount(acct.id)}
                      >
                        View {acct.transactionCount || 0} txn(s)
                      </button>
                    </div>
                  </div>

                  <div className="account-toggles-box">
                    <label className="account-toggle-row">
                      <input
                        type="checkbox"
                        checked={acct.includeInBudget !== false}
                        onChange={(e) => onUpdateAccount(acct.id, { includeInBudget: e.target.checked })}
                      />
                      <span>Count purchases in 50/30/20 budget</span>
                    </label>
                    {!isCard && (
                      <label className="account-toggle-row">
                        <input
                          type="checkbox"
                          checked={acct.includeInBalance !== false}
                          onChange={(e) => onUpdateAccount(acct.id, { includeInBalance: e.target.checked })}
                        />
                        <span>Include in common Available Balance</span>
                      </label>
                    )}
                  </div>

                  <div className="account-footer-controls">
                    {otherTargets.length > 0 && (
                      <div className="account-merge-row">
                        <select
                          aria-label={`Merge duplicate into ${acct.nickname}`}
                          className="select-filter"
                          value={selectedMergeSource}
                          onChange={(e) =>
                            setMergeSourceByTarget((prev) => ({ ...prev, [acct.id]: e.target.value }))
                          }
                        >
                          <option value="">Merge duplicate into this…</option>
                          {otherTargets.map((cand) => (
                            <option key={cand.id} value={cand.id}>
                              {cand.nickname}
                              {cand.maskedLast4 ? ` (••${cand.maskedLast4})` : ''}
                            </option>
                          ))}
                        </select>
                        {selectedMergeSource && (
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() => {
                              onMergeAccounts(acct.id, selectedMergeSource);
                              setMergeSourceByTarget((prev) => ({ ...prev, [acct.id]: '' }));
                            }}
                          >
                            <Merge size={14} /> Merge
                          </button>
                        )}
                      </div>
                    )}
                    {activeAccounts.length > 1 && (
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ fontSize: '0.76rem', padding: '0.35rem 0.65rem' }}
                        onClick={() => onDeactivateAccount(acct.id)}
                      >
                        <PowerOff size={13} /> Deactivate
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-danger-outline"
                      style={{ fontSize: '0.76rem', padding: '0.35rem 0.65rem' }}
                      onClick={() => onDeleteAccount?.(acct)}
                      aria-label={`Delete ${acct.nickname}`}
                    >
                      <Trash2 size={13} /> Delete
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {inactiveAccounts.length > 0 && (
          <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid var(--border-color)' }}>
            <h4 style={{ fontSize: '0.88rem', color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
              Inactive Accounts ({inactiveAccounts.length})
            </h4>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              {inactiveAccounts.map((acct) => (
                <div key={acct.id} style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ fontSize: '0.78rem' }}
                    onClick={() => onUpdateAccount(acct.id, { active: true })}
                  >
                    Reactivate {acct.nickname}
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger-outline"
                    style={{ fontSize: '0.76rem', padding: '0.35rem 0.55rem' }}
                    onClick={() => onDeleteAccount?.(acct)}
                    aria-label={`Delete inactive ${acct.nickname}`}
                    title={`Delete ${acct.nickname}`}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
