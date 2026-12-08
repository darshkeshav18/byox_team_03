import React from 'react';
import { Clock, X } from 'lucide-react';

/**
 * Statement import is not built yet, so this window says so honestly.
 * It reads no file, imports nothing and never marks the bank as linked.
 */
export default function StatementUploadModal({ isOpen, onClose }) {
  if (!isOpen) return null;

  return (
    <div id="modal-statement-upload" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '400px' }}>
        <div className="modal-header">
          <h3>Bank Statement Import</h3>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
            <X />
          </button>
        </div>

        <div style={{ textAlign: 'center', padding: '1rem 0' }}>
          <Clock style={{ width: '36px', height: '36px', color: 'var(--color-accent)', marginBottom: '0.5rem' }} />
          <h4 style={{ fontSize: '0.95rem' }}>Statement import is coming soon.</h4>
          <p style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', lineHeight: 1.5, marginTop: '0.5rem' }}>
            Nothing has been imported. For now, you can add transactions by hand in the Transactions tab.
          </p>
        </div>

        <div className="modal-actions">
          <button type="button" className="btn btn-primary" style={{ flex: 1 }} onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
