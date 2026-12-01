import React, { useEffect, useState } from 'react';

export default function AddIncomeModal({ isOpen, onClose, onSubmit }) {
  const [amount, setAmount] = useState('');

  useEffect(() => {
    if (isOpen) setAmount('');
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const amt = parseInt(amount, 10);
    if (Number.isNaN(amt) || amt <= 0) return;
    onSubmit(amt);
  };

  return (
    <div id="modal-add-income" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '360px', padding: '1.5rem' }}>
        <form id="add-income-form" onSubmit={handleSubmit}>
          <h3 style={{ marginBottom: '0.75rem' }}>Add Base Income</h3>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.85rem', lineHeight: 1.5, marginBottom: '1.25rem' }}>
            Enter the amount of income to add directly to your available balance.
          </p>
          <div className="input-group" style={{ marginBottom: '1.5rem' }}>
            <label htmlFor="add-income-amount">Income Amount (₹)</label>
            <input
              type="number"
              id="add-income-amount"
              className="input-field"
              min={1}
              placeholder="e.g. 10000"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
              autoFocus
            />
          </div>
          <div className="modal-actions" style={{ gap: '1rem' }}>
            <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" style={{ flex: 1 }}>
              Add Income
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
