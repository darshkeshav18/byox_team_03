import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { getStoredToken } from '../lib/api.js';
import { fetchCategoryInfo, rememberCategory, rememberableMerchant } from '../lib/categorizationApi.js';
import { DEFAULT_CATEGORIES_MAPPING } from '../lib/constants.js';

const OTHER_CATS = new Set(['Other Needs', 'Other Wants', 'Other Savings']);

export default function ExpenseModal({ isOpen, editingExpense, assetTypes, accounts = [], onClose, onSave, inline = false }) {
  const todayStr = new Date().toISOString().split('T')[0];
  const [amount, setAmount] = useState('');
  const [kind, setKind] = useState('expense');
  const [accountId, setAccountId] = useState('');
  const [bucket, setBucket] = useState('Wants');
  const [category, setCategory] = useState(DEFAULT_CATEGORIES_MAPPING.Wants[0]);
  const [customCategory, setCustomCategory] = useState('');
  const [isInvestment, setIsInvestment] = useState(true);
  const [assetType, setAssetType] = useState(assetTypes[0] || 'Mutual Funds');
  const [date, setDate] = useState(todayStr);
  const [note, setNote] = useState('');
  const [isRecurring, setIsRecurring] = useState(false);
  // "Remember for future payments": offered only when the server can identify this payment's merchant.
  const [rememberMerchant, setRememberMerchant] = useState(null);
  const [remember, setRemember] = useState(true);

  useEffect(() => {
    setRememberMerchant(null);
    setRemember(true);
    const token = getStoredToken();
    if (!isOpen || !editingExpense?.ledgerId || !token) return undefined;
    let cancelled = false;
    fetchCategoryInfo(token).then((found) => {
      if (!cancelled) setRememberMerchant(rememberableMerchant(editingExpense, found.rememberable));
    });
    return () => {
      cancelled = true;
    };
  }, [isOpen, editingExpense]);

  useEffect(() => {
    if (!isOpen) return;
    if (editingExpense) {
      const b = DEFAULT_CATEGORIES_MAPPING[editingExpense.bucket] ? editingExpense.bucket : 'Wants';
      const defaults = DEFAULT_CATEGORIES_MAPPING[b];
      const isDefault = defaults.includes(editingExpense.category);
      const otherOpt = defaults.find((o) => o.startsWith('Other')) || defaults[defaults.length - 1];
      const detectedKind =
        editingExpense.kind === 'transfer' || editingExpense.bucket === 'Transfer'
          ? 'transfer'
          : editingExpense.type === 'credit' && editingExpense.kind !== 'expense'
            ? 'income'
            : 'expense';

      setKind(detectedKind);
      setAccountId(editingExpense.id ? editingExpense.accountId || '' : accounts.find((a) => a.active !== false)?.id || '');
      setAmount(String(editingExpense.amount || ''));
      setBucket(b);
      setCategory(
        detectedKind === 'transfer'
          ? editingExpense.category || 'Credit Card Payment'
          : isDefault
            ? editingExpense.category
            : otherOpt,
      );
      setCustomCategory(detectedKind === 'transfer' || isDefault ? '' : editingExpense.category || '');
      setIsInvestment(b === 'Savings' ? Boolean(editingExpense.isInvestment) : true);
      setAssetType(
        editingExpense.assetType && assetTypes.includes(editingExpense.assetType)
          ? editingExpense.assetType
          : assetTypes[0] || 'Mutual Funds',
      );
      setDate(editingExpense.date || todayStr);
      setNote(editingExpense.note || '');
      setIsRecurring(Boolean(editingExpense.isRecurring));
    } else {
      const defaultAcct = accounts.find((a) => a.active !== false);
      setKind('expense');
      setAccountId(defaultAcct ? defaultAcct.id : '');
      setAmount('');
      setBucket('Wants');
      setCategory(DEFAULT_CATEGORIES_MAPPING.Wants[0]);
      setCustomCategory('');
      setIsInvestment(true);
      setAssetType(assetTypes[0] || 'Mutual Funds');
      setDate(todayStr);
      setNote('');
      setIsRecurring(false);
    }
  }, [isOpen, editingExpense, assetTypes, accounts, todayStr]);

  if (!isOpen) return null;

  const bucketOptions = DEFAULT_CATEGORIES_MAPPING[bucket] || DEFAULT_CATEGORIES_MAPPING.Wants;
  const isOther = OTHER_CATS.has(category);
  const canRemember = Boolean(rememberMerchant) && !(bucket === 'Savings' && isInvestment);

  const handleBucketChange = (nextBucket) => {
    setBucket(nextBucket);
    const list = DEFAULT_CATEGORIES_MAPPING[nextBucket] || [];
    setCategory(list[0] || '');
    setCustomCategory('');
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const amt = parseFloat(amount);
    if (Number.isNaN(amt) || amt <= 0) return;

    const isTransfer = kind === 'transfer';
    const isIncome = kind === 'income';
    const finalBucket = isTransfer ? 'Transfer' : isIncome ? 'Savings' : bucket;
    let finalCategory = isTransfer ? (category === 'Transfer' ? 'Transfer' : 'Credit Card Payment') : isIncome ? 'Other Income' : category;
    if (!isTransfer && !isIncome && isOther && customCategory.trim()) {
      finalCategory = customCategory.trim();
    }

    const finalIsInv = finalBucket === 'Savings' && !isIncome ? Boolean(isInvestment) : false;
    const finalAssetType = finalIsInv ? assetType : '';
    const finalType = isIncome ? 'credit' : editingExpense?.type === 'credit' && kind === 'expense' ? 'credit' : 'debit';

    const saved = onSave({
      id: editingExpense?.id || null,
      amount: amt,
      bucket: finalBucket,
      category: finalCategory,
      date,
      note,
      type: finalType,
      kind,
      accountId: accountId || null,
      isRecurring,
      isInvestment: finalIsInv,
      assetType: finalAssetType,
    });

    if (canRemember && remember && !isTransfer && !isIncome) {
      // Remember only after the transaction itself has been saved. The server checks that the category
      // is really on the row, so a failed or refused save remembers nothing.
      const token = getStoredToken();
      const choice = { ledgerId: editingExpense.ledgerId, bucket: finalBucket, category: finalCategory };
      Promise.resolve(saved).then(() => rememberCategory(token, choice));
    }
  };

  return (
    <div id="modal-expense" className={inline ? "chat-inline-form" : "modal-overlay active"}>
      <div className={inline ? "chat-card chat-card-form" : "modal-card"} style={inline ? undefined : { maxWidth: '480px' }}>
        <div className="modal-header">
          <h3 id="expense-modal-title">{editingExpense?.id ? 'Edit Transaction Details' : 'Log Transaction'}</h3>
          <button type="button" className="btn-icon" onClick={onClose}>
            <X />
          </button>
        </div>

        <form id="expense-form" className="form-panel" onSubmit={handleSubmit}>
          <div className="input-group">
            <label htmlFor="expense-amount">Amount (₹)</label>
            <div className="input-currency-wrapper">
              <span className="currency-prefix">₹</span>
              <input
                type="number"
                id="expense-amount"
                className="input-field has-prefix"
                min={1}
                step="any"
                placeholder="500"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                required
              />
            </div>
          </div>

          {accounts.length > 0 && (
            <div className="input-group">
              <label htmlFor="expense-account">Account</label>
              <select
                id="expense-account"
                className="input-field"
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
              >
                <option value="">Primary / Default</option>
                {accounts
                  .filter((a) => a.active !== false)
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.nickname}
                      {a.maskedLast4 ? ` (••${a.maskedLast4})` : ''}
                    </option>
                  ))}
              </select>
            </div>
          )}

          <div className="input-group">
            <label htmlFor="expense-kind">Transaction Kind</label>
            <select
              id="expense-kind"
              className="input-field"
              value={kind}
              onChange={(e) => {
                const k = e.target.value;
                setKind(k);
                if (k === 'transfer') {
                  setCategory('Credit Card Payment');
                }
              }}
            >
              <option value="expense">Expense (Counted in 50/30/20)</option>
              <option value="transfer">Transfer / Credit Card Bill Payment (Excluded)</option>
              <option value="income">Income Credit</option>
            </select>
          </div>

          {kind === 'transfer' ? (
            <div className="input-group">
              <label htmlFor="expense-transfer-cat">Transfer Category</label>
              <select
                id="expense-transfer-cat"
                className="input-field"
                value={category === 'Transfer' ? 'Transfer' : 'Credit Card Payment'}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="Credit Card Payment">Credit Card Payment</option>
                <option value="Transfer">Own-Account Transfer</option>
              </select>
            </div>
          ) : kind === 'expense' ? (
            <>
              <div className="input-group">
                <label htmlFor="expense-bucket">Budget Bucket</label>
                <select
                  id="expense-bucket"
                  className="input-field"
                  value={bucket}
                  onChange={(e) => handleBucketChange(e.target.value)}
                  required
                >
                  <option value="Needs">Needs (Essential Expenses)</option>
                  <option value="Wants">Wants (Lifestyle Expenses)</option>
                  <option value="Savings">Savings (Assets &amp; Future)</option>
                </select>
              </div>

              <div className="input-group">
                <label htmlFor="expense-category">Subcategory</label>
                <select
                  id="expense-category"
                  className="input-field"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    if (!OTHER_CATS.has(e.target.value)) setCustomCategory('');
                  }}
                  required
                >
                  {bucketOptions.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </>
          ) : null}

          {isOther && (
            <div className="input-group" id="custom-category-group">
              <label htmlFor="expense-custom-category">Specify Custom Category Name</label>
              <input
                type="text"
                id="expense-custom-category"
                className="input-field"
                placeholder="e.g. Dog Vet, Concert Tickets"
                value={customCategory}
                onChange={(e) => setCustomCategory(e.target.value)}
                required={!editingExpense || Boolean(editingExpense.id)}
              />
            </div>
          )}

          {bucket === 'Savings' && (
            <div
              id="investment-fields-container"
              style={{
                display: 'flex',
                background: 'var(--bg-tertiary)',
                padding: '1rem',
                borderRadius: '12px',
                border: '1px solid var(--border-color)',
                flexDirection: 'column',
                gap: '0.75rem',
              }}
            >
              <label className="checkbox-group">
                <input
                  type="checkbox"
                  id="expense-is-investment"
                  checked={isInvestment}
                  onChange={(e) => setIsInvestment(e.target.checked)}
                />
                <span>Mark as Investment Asset Holding</span>
              </label>

              {isInvestment && (
                <div className="input-group" id="asset-type-group">
                  <label htmlFor="expense-asset-type">Asset Type / Class</label>
                  <select
                    id="expense-asset-type"
                    className="input-field"
                    value={assetType}
                    onChange={(e) => setAssetType(e.target.value)}
                  >
                    {assetTypes.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          <div className="input-group">
            <label htmlFor="expense-date">Date</label>
            <input
              type="date"
              id="expense-date"
              className="input-field"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </div>

          <div className="input-group">
            <label htmlFor="expense-note">Description Note</label>
            <input
              type="text"
              id="expense-note"
              className="input-field"
              placeholder="Vendor details, specific labels..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>

          <label className="checkbox-group">
            <input
              type="checkbox"
              id="expense-recurring"
              checked={isRecurring}
              onChange={(e) => setIsRecurring(e.target.checked)}
            />
            <span>Mark as Recurring Monthly Expense</span>
          </label>

          {canRemember && (
            <label className="checkbox-group">
              <input
                type="checkbox"
                id="expense-remember-merchant"
                checked={remember}
                onChange={(e) => setRemember(e.target.checked)}
              />
              <span>Remember this category for future payments to {rememberMerchant}</span>
            </label>
          )}

          <div className="modal-actions" style={{ marginTop: '0.75rem' }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" id="expense-submit-btn">
              {editingExpense?.id ? 'Save Changes' : 'Save Entry'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
