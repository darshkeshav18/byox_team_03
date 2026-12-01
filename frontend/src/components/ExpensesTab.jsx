import React, { useMemo, useState } from 'react';
import { Edit3, Plus, ReceiptText, Repeat, Trash2, TrendingUp } from 'lucide-react';
import { formatDate, formatNumber, getCurrentMonthTransactions } from '../lib/budgetMath.js';
import { DEFAULT_CATEGORIES_MAPPING } from '../lib/constants.js';
import TourTooltip from './TourTooltip.jsx';

export default function ExpensesTab({
  expenses,
  onOpenExpenseModal,
  onDeleteExpense,
  activeTourStep,
  onDismissTourStep,
}) {
  const [filterType, setFilterType] = useState('all');
  const [filterBucket, setFilterBucket] = useState('all');
  const [filterCategory, setFilterCategory] = useState('all');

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

                  return (
                    <tr key={exp.id || `${exp.date}-${exp.amount}-${exp.note}`}>
                      <td data-label="Date">{formatDate(exp.date)}</td>
                      <td data-label="Bucket">
                        <span className={`category-badge ${bClass}`}>{bucketLabel}</span>
                      </td>
                      <td data-label="Category">
                        {exp.category}{' '}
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
    </div>
  );
}
