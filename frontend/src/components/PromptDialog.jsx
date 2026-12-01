import React, { useEffect, useState } from 'react';

export default function PromptDialog({ dialog, onResolve }) {
  const [value, setValue] = useState('');

  useEffect(() => {
    if (dialog) setValue('');
  }, [dialog]);

  if (!dialog) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const parsed = parseInt(value, 10);
    onResolve(Number.isNaN(parsed) ? null : parsed);
  };

  return (
    <div id="modal-prompt-dialog" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '380px', padding: '1.5rem' }}>
        <form onSubmit={handleSubmit}>
          <h3 id="prompt-title" style={{ marginBottom: '0.75rem' }}>
            {dialog.title || 'Enter Value'}
          </h3>
          <div className="input-group" style={{ marginBottom: '1.5rem' }}>
            <label id="prompt-label" htmlFor="prompt-input">
              {dialog.label || 'Amount (₹)'}
            </label>
            <input
              type="number"
              id="prompt-input"
              className="input-field"
              min={1}
              value={value}
              onChange={(e) => setValue(e.target.value)}
              required
              autoFocus
            />
          </div>
          <div className="modal-actions" style={{ gap: '1rem' }}>
            <button
              type="button"
              className="btn btn-secondary"
              style={{ flex: 1 }}
              onClick={() => onResolve(null)}
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" style={{ flex: 1 }}>
              Submit
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
