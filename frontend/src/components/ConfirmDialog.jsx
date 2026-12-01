import React from 'react';

export default function ConfirmDialog({ dialog, onResolve }) {
  if (!dialog) return null;

  return (
    <div id="modal-confirm-dialog" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '380px', textAlign: 'center', padding: '1.75rem' }}>
        <h3 id="confirm-title" style={{ marginBottom: '0.75rem' }}>
          {dialog.title || 'Confirm Action'}
        </h3>
        <p
          id="confirm-message"
          style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', lineHeight: 1.5, marginBottom: '1.5rem' }}
        >
          {dialog.message || 'Are you sure?'}
        </p>
        <div className="modal-actions" style={{ justifyContent: 'center', gap: '1rem' }}>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ flex: 1 }}
            onClick={() => onResolve(false)}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-danger"
            id="confirm-delete-btn"
            style={{ flex: 1 }}
            onClick={() => onResolve(true)}
          >
            {dialog.confirmLabel || 'Delete'}
          </button>
        </div>
      </div>
    </div>
  );
}
