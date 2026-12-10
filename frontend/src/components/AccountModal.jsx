import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';

const KNOWN_BANKS = ['SBI', 'Axis', 'HDFC', 'Canara', 'Union Bank', 'SuperMoney', 'Primary'];

export default function AccountModal({ isOpen, editingAccount, onClose, onSave }) {
  const [nickname, setNickname] = useState('');
  const [bank, setBank] = useState('SBI');
  const [accountType, setAccountType] = useState('savings');
  const [maskedLast4, setMaskedLast4] = useState('');
  const [balance, setBalance] = useState('');
  const [creditLimit, setCreditLimit] = useState('');
  const [includeInBudget, setIncludeInBudget] = useState(true);
  const [includeInBalance, setIncludeInBalance] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    setErrorMsg('');
    if (editingAccount) {
      setNickname(editingAccount.nickname || '');
      setBank(editingAccount.bank || 'SBI');
      setAccountType(editingAccount.accountType || 'savings');
      setMaskedLast4(editingAccount.maskedLast4 || '');
      setBalance(
        editingAccount.balance !== null && editingAccount.balance !== undefined
          ? String(editingAccount.balance)
          : '',
      );
      setCreditLimit(
        editingAccount.creditLimit !== null && editingAccount.creditLimit !== undefined
          ? String(editingAccount.creditLimit)
          : '',
      );
      setIncludeInBudget(editingAccount.includeInBudget !== false);
      setIncludeInBalance(editingAccount.includeInBalance !== false);
    } else {
      setNickname('');
      setBank('SBI');
      setAccountType('savings');
      setMaskedLast4('');
      setBalance('');
      setCreditLimit('');
      setIncludeInBudget(true);
      setIncludeInBalance(true);
    }
  }, [isOpen, editingAccount]);

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const cleanLast4 = maskedLast4.trim();
    if (cleanLast4 && !/^\d{4}$/.test(cleanLast4)) {
      setErrorMsg('Masked identifier must be strictly 4 digits (e.g., 1234) — never enter full account numbers.');
      return;
    }
    const cleanNick = nickname.trim();
    if (!cleanNick) {
      setErrorMsg('Please give this account a nickname.');
      return;
    }
    const parsedBal = balance.trim() === '' ? null : Number(balance);
    if (parsedBal !== null && !Number.isFinite(parsedBal)) {
      setErrorMsg('Enter a valid numeric balance or leave blank for "Not tracked".');
      return;
    }
    const parsedLimit = creditLimit.trim() === '' ? null : Number(creditLimit);
    if (parsedLimit !== null && (!Number.isFinite(parsedLimit) || parsedLimit < 0)) {
      setErrorMsg('Credit limit must be zero or positive.');
      return;
    }

    onSave({
      id: editingAccount?.id || null,
      nickname: cleanNick,
      bank: bank.trim() || 'Primary',
      accountType,
      maskedLast4: cleanLast4 || null,
      balance: parsedBal,
      clearBalance: Boolean(editingAccount && balance.trim() === ''),
      creditLimit: accountType === 'credit_card' ? parsedLimit : null,
      includeInBudget,
      includeInBalance: accountType === 'credit_card' ? false : includeInBalance,
      needsSetup: false,
    });
  };

  return (
    <div id="modal-account" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '460px' }}>
        <div className="modal-header">
          <h3>{editingAccount ? 'Configure Account' : 'Add Account'}</h3>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
            <X />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="form-panel">
          <div className="input-group">
            <label htmlFor="acct-nickname">Account Nickname</label>
            <input
              id="acct-nickname"
              className="input-field"
              type="text"
              maxLength={64}
              placeholder="e.g., SBI Daily Spend, Axis Bill Pay, HDFC Millennia"
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              required
            />
          </div>

          <div className="voice-preview-grid">
            <div className="input-group">
              <label htmlFor="acct-bank">Bank / Provider</label>
              <input
                id="acct-bank"
                className="input-field"
                list="known-bank-options"
                maxLength={64}
                value={bank}
                onChange={(e) => setBank(e.target.value)}
                required
              />
              <datalist id="known-bank-options">
                {KNOWN_BANKS.map((b) => (
                  <option key={b} value={b} />
                ))}
              </datalist>
            </div>

            <div className="input-group">
              <label htmlFor="acct-type">Account Type</label>
              <select
                id="acct-type"
                className="input-field"
                value={accountType}
                onChange={(e) => {
                  const t = e.target.value;
                  setAccountType(t);
                  if (t === 'credit_card') setIncludeInBalance(false);
                }}
              >
                <option value="savings">Savings</option>
                <option value="current">Current</option>
                <option value="credit_card">Credit Card</option>
                <option value="wallet">Wallet / UPI</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>

          <div className="voice-preview-grid">
            <div className="input-group">
              <label htmlFor="acct-last4">Last 4 Digits Only (Optional)</label>
              <input
                id="acct-last4"
                className="input-field"
                type="text"
                inputMode="numeric"
                maxLength={4}
                placeholder="1234"
                value={maskedLast4}
                onChange={(e) => setMaskedLast4(e.target.value.replace(/\D/g, '').slice(0, 4))}
              />
            </div>

            <div className="input-group">
              <label htmlFor="acct-balance">Balance (blank = Not tracked)</label>
              <input
                id="acct-balance"
                className="input-field"
                type="number"
                step="any"
                placeholder="Not tracked"
                value={balance}
                onChange={(e) => setBalance(e.target.value)}
              />
            </div>
          </div>

          {accountType === 'credit_card' && (
            <div className="input-group">
              <label htmlFor="acct-limit">Available Credit Limit (Optional)</label>
              <input
                id="acct-limit"
                className="input-field"
                type="number"
                min={0}
                step="any"
                placeholder="e.g., 100000"
                value={creditLimit}
                onChange={(e) => setCreditLimit(e.target.value)}
              />
            </div>
          )}

          <label className="checkbox-group">
            <input
              type="checkbox"
              id="acct-include-budget"
              checked={includeInBudget}
              onChange={(e) => setIncludeInBudget(e.target.checked)}
            />
            <span>Count purchases from this account in 50/30/20 spending totals</span>
          </label>

          {accountType !== 'credit_card' && (
            <label className="checkbox-group">
              <input
                type="checkbox"
                id="acct-include-balance"
                checked={includeInBalance}
                onChange={(e) => setIncludeInBalance(e.target.checked)}
              />
              <span>Include balance in MoneyWise common Available Balance</span>
            </label>
          )}

          {errorMsg && (
            <div role="alert" style={{ color: 'var(--color-danger)', fontSize: '0.82rem' }}>
              {errorMsg}
            </div>
          )}

          <div className="modal-actions" style={{ marginTop: '0.5rem' }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" id="acct-submit-btn" className="btn btn-primary">
              {editingAccount ? 'Save Account' : 'Create Account'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
