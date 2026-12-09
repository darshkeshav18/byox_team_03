import React, { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Download, Edit3, FileSpreadsheet, Plus, ReceiptText, Repeat, Trash2, TrendingUp } from 'lucide-react';
import { formatDate, formatNumber, getCurrentMonthTransactions } from '../lib/budgetMath.js';
import { DEFAULT_CATEGORIES_MAPPING } from '../lib/constants.js';
import { getStoredToken } from '../lib/api.js';
import {
  buildVerifiedCsv,
  CATEGORY_REMEMBERED_EVENT,
  categoryInfoRequestKey,
  fetchCategoryInfo,
  isAutoCategorized,
  rememberCategory,
  rememberableMerchant,
  suggestionForRow,
  verificationStatusForRow,
} from '../lib/categorizationApi.js';
import DemoCapturePanel from './DemoCapturePanel.jsx';
import StatementVerifyModal from './StatementVerifyModal.jsx';
import TourTooltip from './TourTooltip.jsx';

export default function ExpensesTab({
  expenses,
  onOpenExpenseModal,
  onDeleteExpense,
  onApplySuggestedCategory,
  demoEnabled = false,
  verificationMap = {},
  onRefreshLedger,
  onResetDemo,
  onApplyVerification,
  onShowToast,
  activeTourStep,
  onDismissTourStep,
}) {
  const [filterType, setFilterType] = useState('all');
  const [filterBucket, setFilterBucket] = useState('all');
  const [filterCategory, setFilterCategory] = useState('all');
  const [suggestions, setSuggestions] = useState({});
  const [autoCategorized, setAutoCategorized] = useState({});
  const [rememberable, setRememberable] = useState({});
  // "Remember for future payments" is ticked by default; this holds the rows where the user unticked it.
  const [doNotRemember, setDoNotRemember] = useState({});
  const [rememberedTick, setRememberedTick] = useState(0);
  const [confirmingId, setConfirmingId] = useState(null);
  const [verifyModalOpen, setVerifyModalOpen] = useState(false);

  const hasToken = typeof localStorage !== 'undefined' && Boolean(getStoredToken());
  const verifiedCount = useMemo(
    () => expenses.filter((exp) => Boolean(verificationStatusForRow(exp, verificationMap))).length,
    [expenses, verificationMap],
  );

  const handleDownloadVerifiedCsv = () => {
    const csv = buildVerifiedCsv(expenses, verificationMap);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'moneywise-verified-statement.csv';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  // A remembered category can change the suggestions of other rows, so fetch again after one is saved.
  useEffect(() => {
    const onRemembered = () => setRememberedTick((n) => n + 1);
    window.addEventListener(CATEGORY_REMEMBERED_EVENT, onRemembered);
    return () => window.removeEventListener(CATEGORY_REMEMBERED_EVENT, onRemembered);
  }, []);

  // Ask the server for rule-based suggestions and "Auto" tags whenever the saved rows change.
  // Guests have no token, so Guest Mode makes no request.
  const suggestionKey = useMemo(() => categoryInfoRequestKey(expenses), [expenses]);
  useEffect(() => {
    const token = getStoredToken();
    if (!suggestionKey || !token) {
      setSuggestions({});
      setAutoCategorized({});
      setRememberable({});
      return undefined;
    }
    let cancelled = false;
    fetchCategoryInfo(token).then((found) => {
      if (cancelled) return;
      setSuggestions(found.suggestions);
      setAutoCategorized(found.autoCategorized);
      setRememberable(found.rememberable);
    });
    return () => {
      cancelled = true;
    };
  }, [suggestionKey, rememberedTick]);

  const handleConfirmSuggestion = async (exp, suggestion) => {
    if (!onApplySuggestedCategory || confirmingId) return;
    const remember = Boolean(rememberableMerchant(exp, rememberable)) && !doNotRemember[exp.id];
    setConfirmingId(exp.id);
    try {
      await onApplySuggestedCategory(exp.id, suggestion.bucket, suggestion.category);
      if (remember) {
        // The server only remembers a category that is really saved on the row, so a failed save remembers nothing.
        await rememberCategory(getStoredToken(), {
          ledgerId: exp.ledgerId,
          bucket: suggestion.bucket,
          category: suggestion.category,
        });
      }
    } finally {
      setConfirmingId(null);
    }
  };

  const categoryOptions = useMemo(() => {
    if (filterBucket === 'all') {
      return [
        ...DEFAULT_CATEGORIES_MAPPING.Needs,
        ...DEFAULT_CATEGORIES_MAPPING.Wants,
        ...DEFAULT_CATEGORIES_MAPPING.Savings,
      ];
    }
    return DEFAULT_CATEGORIES_MAPPING[filterBucket] || [];
  }, [filterBucket]);

  const filteredList = useMemo(() => {
    let list = getCurrentMonthTransactions(expenses);

    if (filterType === 'expense') {
      list = list.filter((x) => x.type !== 'credit');
    } else if (filterType === 'income') {
      list = list.filter((x) => x.type === 'credit');
    }

    if (filterType !== 'income') {
      if (filterBucket !== 'all') {
        if (filterBucket === 'Savings') {
          list = list.filter((x) => x.bucket === 'Savings' && x.type !== 'credit');
        } else {
          list = list.filter((x) => x.bucket === filterBucket);
        }
      }

      if (filterCategory !== 'all') {
        list = list.filter((x) => {
          const defaults = DEFAULT_CATEGORIES_MAPPING[x.bucket] || [];
          if (
            filterCategory === 'Other Needs' ||
            filterCategory === 'Other Wants' ||
            filterCategory === 'Other Savings'
          ) {
            return !defaults.includes(x.category) || x.category === filterCategory;
          }
          return x.category === filterCategory;
        });
      }
    }

    return [...list].sort((a, b) => new Date(b.date) - new Date(a.date));
  }, [expenses, filterType, filterBucket, filterCategory]);

  return (
    <div id="tab-expenses" className="tab-content active">
      {demoEnabled && (
        <DemoCapturePanel
          demoEnabled={demoEnabled}
          onAfterCapture={onRefreshLedger}
          onAfterReset={onResetDemo}
          onOpenVerifyModal={() => setVerifyModalOpen(true)}
          onShowToast={onShowToast}
        />
      )}

      <div className="card ledger-panel" style={{ minHeight: '550px' }}>
        <div className="ledger-header has-tour-tooltip">
          <div>
            <h3>Ledger Database</h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', marginTop: '0.25rem' }}>
              Manage transaction items, edit records, and map category labels.
            </p>
          </div>
          <TourTooltip step={3} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />

          <div className="ledger-controls">
            <button type="button" className="btn btn-primary" onClick={() => onOpenExpenseModal(null)}>
              <Plus style={{ width: '16px' }} /> Log Transaction
            </button>

            {hasToken && onApplyVerification && (
              <button
                type="button"
                id="btn-verify-statement-csv"
                className="btn btn-secondary"
                onClick={() => setVerifyModalOpen(true)}
              >
                <FileSpreadsheet style={{ width: '15px' }} /> Verify CSV
              </button>
            )}

            {hasToken && verifiedCount > 0 && (
              <button
                type="button"
                id="btn-download-verified-csv"
                className="btn btn-secondary"
                onClick={handleDownloadVerifiedCsv}
              >
                <Download style={{ width: '15px' }} /> Download Verified CSV ({verifiedCount})
              </button>
            )}

            <select
              id="filter-transaction-type"
              className="select-filter"
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
            >
              <option value="all">All Txn Types</option>
              <option value="expense">Expenses Only</option>
              <option value="income">Income Only</option>
            </select>

            {filterType !== 'income' && (
              <>
                <select
                  id="filter-bucket"
                  className="select-filter"
                  value={filterBucket}
                  onChange={(e) => {
                    setFilterBucket(e.target.value);
                    setFilterCategory('all');
                  }}
                >
                  <option value="all">All Buckets</option>
                  <option value="Needs">Needs</option>
                  <option value="Wants">Wants</option>
                  <option value="Savings">Savings</option>
                </select>

                <select
                  id="filter-subcategory"
                  className="select-filter"
                  value={filterCategory}
                  onChange={(e) => setFilterCategory(e.target.value)}
                >
                  <option value="all">All Categories</option>
                  {categoryOptions.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </>
            )}
          </div>
        </div>

        {filteredList.length === 0 ? (
          <div id="expenses-empty-state" className="empty-state">
            <ReceiptText />
            <h4>No personal expenses logged yet</h4>
            <p>Click &quot;Log Transaction&quot; above to start tracking your spend.</p>
          </div>
        ) : (
          <div className="table-wrapper" style={{ marginTop: '0.5rem' }}>
            <table id="expenses-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Bucket</th>
                  <th>Category</th>
                  <th>Note</th>
                  <th>Amount</th>
                  <th style={{ width: '100px', textAlign: 'center' }}>Actions</th>
                </tr>
              </thead>
              <tbody id="expenses-table-body">
                {filteredList.map((exp) => {
                  const isCredit = exp.type === 'credit';
                  const bucketLower = (exp.bucket || 'wants').toLowerCase();
                  const bClass = isCredit ? 'category-needs-badge' : `category-${bucketLower}-badge`;
                  const amtSign = isCredit ? '+' : '-';
                  const amtColor = isCredit ? 'var(--color-needs)' : 'var(--text-primary)';
                  const bucketLabel = isCredit ? 'Income' : exp.bucket;
                  const suggestion = suggestionForRow(exp, suggestions);

                  return (
                    <tr key={exp.id || `${exp.date}-${exp.amount}-${exp.note}`}>
                      <td data-label="Date">{formatDate(exp.date)}</td>
                      <td data-label="Bucket">
                        <span className={`category-badge ${bClass}`}>{bucketLabel}</span>
                      </td>
                      <td data-label="Category">
                        {exp.category}{' '}
                        {isAutoCategorized(exp, autoCategorized) && (
                          <span className="auto-category-tag" title="MoneyWise chose this category. Edit the transaction to change it.">
                            Auto
                          </span>
                        )}
                        {verificationStatusForRow(exp, verificationMap) && (
                          <span
                            className={`verify-status-tag verify-${verificationStatusForRow(exp, verificationMap).toLowerCase()}`}
                            title="Verified against uploaded bank statement CSV"
                          >
                            <CheckCircle2 size={10} aria-hidden="true" />{' '}
                            {verificationStatusForRow(exp, verificationMap)}
                          </span>
                        )}
                        {exp.isRecurring && (
                          <span className="recurring-indicator" title="Recurring">
                            <Repeat style={{ width: '10px' }} />
                          </span>
                        )}
                        {exp.isInvestment && (
                          <span
                            className="recurring-indicator"
                            style={{ color: 'var(--color-investments)' }}
                            title="Investment Asset"
                          >
                            <TrendingUp style={{ width: '10px' }} />
                          </span>
                        )}
                        {suggestion && (
                          <div className="suggested-category" title={suggestion.reason}>
                            <span className="suggested-category-label">
                              Suggested: {suggestion.category}
                              {typeof suggestion.confidence === 'number'
                                ? ` (${Math.round(suggestion.confidence * 100)}%)`
                                : ''}
                            </span>
                            {suggestion.reason && (
                              <span className="suggested-reason-text">{suggestion.reason}</span>
                            )}
                            {onApplySuggestedCategory && (
                              <button
                                type="button"
                                className="suggested-category-btn suggested-category-confirm"
                                disabled={confirmingId !== null}
                                onClick={() => handleConfirmSuggestion(exp, suggestion)}
                              >
                                {confirmingId === exp.id ? 'Saving…' : 'Confirm'}
                              </button>
                            )}
                            <button
                              type="button"
                              className="suggested-category-btn"
                              disabled={confirmingId !== null}
                              onClick={() => onOpenExpenseModal(exp)}
                            >
                              Change
                            </button>
                            {onApplySuggestedCategory && rememberableMerchant(exp, rememberable) && (
                              <label
                                className="remember-merchant"
                                title={`Use this category automatically for future payments to ${rememberableMerchant(exp, rememberable)}`}
                              >
                                <input
                                  type="checkbox"
                                  checked={!doNotRemember[exp.id]}
                                  disabled={confirmingId !== null}
                                  onChange={(e) => setDoNotRemember((prev) => ({ ...prev, [exp.id]: !e.target.checked }))}
                                />
                                <span>Remember for future payments</span>
                              </label>
                            )}
                          </div>
                        )}
                      </td>
                      <td
                        data-label="Note"
                        style={{
                          color: 'var(--text-secondary)',
                          maxWidth: '200px',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {exp.note || '-'}
                      </td>
                      <td data-label="Amount" style={{ fontWeight: 700, color: amtColor }}>
                        {amtSign}₹{formatNumber(exp.amount)}
                      </td>
                      <td data-label="Actions">
                        <div className="table-actions">
                          <button
                            type="button"
                            className="btn-table btn-table-edit"
                            onClick={() => onOpenExpenseModal(exp)}
                            aria-label="Edit transaction"
                          >
                            <Edit3 />
                          </button>
                          <button
                            type="button"
                            className="btn-table btn-table-delete"
                            onClick={() => onDeleteExpense(exp.id)}
                            aria-label="Delete transaction"
                          >
                            <Trash2 />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <StatementVerifyModal
        isOpen={verifyModalOpen}
        onClose={() => setVerifyModalOpen(false)}
        demoEnabled={demoEnabled}
        onApplied={onApplyVerification}
        onShowToast={onShowToast}
      />
    </div>
  );
}
