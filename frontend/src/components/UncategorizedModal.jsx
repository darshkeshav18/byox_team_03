import React from 'react';
import { X } from 'lucide-react';
import { formatDate, formatNumber } from '../lib/budgetMath.js';

export default function UncategorizedModal({ isOpen, item, onClose, onResolveBucket }) {
  if (!isOpen || !item) return null;

  return (
    <div id="modal-uncategorized-resolver" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '400px', padding: '1.75rem' }}>
        <div className="modal-header">
          <h3>Categorize Ignored Transaction</h3>
          <button type="button" className="btn-icon" onClick={onClose}>
            <X />
          </button>
        </div>
        <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.5, marginBottom: '0.25rem' }}>
          An incoming SMS/notification was received but not categorized:
        </p>
        <div
          style={{
            background: 'var(--bg-tertiary)',
            padding: '1rem',
            borderRadius: '12px',
            border: '1px solid var(--border-color)',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.5rem',
            marginBottom: '1rem',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700 }}>
            <span id="uncat-amount">₹{formatNumber(item.amount)}</span>
            <span id="uncat-bank" style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
              {item.bank || 'SMS/Notification'}
            </span>
          </div>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }} id="uncat-note">
            {item.note || 'Unlabeled Transaction'}
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }} id="uncat-date">
            {formatDate(item.date)}
          </div>
        </div>

        <p style={{ fontSize: '0.8rem', marginBottom: '0.75rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
          Allocate to budget bucket:
        </p>
        <div
          className="modal-actions"
          style={{ display: 'flex', gap: '0.75rem', justifyContent: 'stretch', borderTop: 'none', paddingTop: 0 }}
        >
          <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={() => onResolveBucket('Needs')}>
            Need
          </button>
          <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={() => onResolveBucket('Wants')}>
            Want
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ flex: 1 }}
            onClick={() => onResolveBucket('Savings')}
          >
            Savings
          </button>
        </div>
      </div>
    </div>
  );
}
