import React, { useState } from 'react';
import { Bug, Send, X } from 'lucide-react';
import { getStoredToken, submitBugReport } from '../lib/api.js';

export default function BugReportModal({ isOpen, onClose, pagePath = '/', onShowToast }) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState('medium');
  const [submitting, setSubmitting] = useState(false);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (title.trim().length < 3 || description.trim().length < 5) {
      onShowToast?.('Please write a short title and description (at least 5 characters).', 'warning');
      return;
    }
    setSubmitting(true);
    try {
      await submitBugReport(getStoredToken(), {
        title: title.trim(),
        description: description.trim(),
        severity,
        pagePath,
      });
      setTitle('');
      setDescription('');
      setSeverity('medium');
      onShowToast?.('Bug report submitted. Thank you for the feedback!', 'success');
      onClose();
    } catch (err) {
      onShowToast?.(err.message || 'Could not submit bug report right now.', 'danger');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div id="modal-bug-report" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '460px' }}>
        <div className="modal-header">
          <h3>
            <Bug size={17} style={{ verticalAlign: 'text-bottom', marginRight: '0.4rem' }} />
            Report a Bug or Issue
          </h3>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
            <X />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="input-group">
            <label htmlFor="bug-title">Summary</label>
            <input
              id="bug-title"
              type="text"
              className="input-field"
              minLength={3}
              maxLength={140}
              required
              placeholder="e.g. Chart label overlaps on narrow phone"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>

          <div className="input-group">
            <label htmlFor="bug-severity">Severity</label>
            <select id="bug-severity" className="input-field" value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="low">Low — Minor visual issue</option>
              <option value="medium">Medium — Feature works with friction</option>
              <option value="high">High — Blocks a core workflow</option>
            </select>
          </div>

          <div className="input-group">
            <label htmlFor="bug-description">What happened &amp; steps to reproduce</label>
            <textarea
              id="bug-description"
              className="input-field"
              rows={4}
              minLength={5}
              maxLength={2000}
              required
              placeholder="Describe what you expected vs what occurred..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={onClose}>
              Cancel
            </button>
            <button type="submit" id="btn-submit-bug" className="btn btn-primary" style={{ flex: 1.4 }} disabled={submitting}>
              <Send size={15} /> {submitting ? 'Sending…' : 'Submit Report'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
