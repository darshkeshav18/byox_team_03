import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';

export default function GoalModal({ isOpen, editingGoal, onClose, onSave, inline = false }) {
  const [name, setName] = useState('');
  const [target, setTarget] = useState('');
  const [linkedSplitPercent, setLinkedSplitPercent] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    if (editingGoal) {
      setName(editingGoal.name || '');
      setTarget(String(editingGoal.target || ''));
      setLinkedSplitPercent(String(editingGoal.linkedSplitPercent || ''));
    } else {
      setName('');
      setTarget('');
      setLinkedSplitPercent('');
    }
  }, [isOpen, editingGoal]);

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmedName = name.trim();
    const targetAmt = parseInt(target, 10);
    const splitPct = parseInt(linkedSplitPercent, 10);
    if (!trimmedName || Number.isNaN(targetAmt) || Number.isNaN(splitPct)) return;

    onSave({
      id: editingGoal?.id || null,
      name: trimmedName,
      target: targetAmt,
      linkedSplitPercent: splitPct,
    });
  };

  return (
    <div id="modal-goal" className={inline ? "chat-inline-form" : "modal-overlay active"}>
      <div className={inline ? "chat-card chat-card-form" : "modal-card"}>
        <div className="modal-header">
          <h3 id="goal-modal-title">{editingGoal?.id ? 'Edit Savings Goal' : 'Create Named Savings Goal'}</h3>
          <button type="button" className="btn-icon" onClick={onClose}>
            <X />
          </button>
        </div>

        <form id="goal-form" onSubmit={handleSubmit}>
          <div className="input-group">
            <label htmlFor="goal-name">Savings Objective / Goal Name</label>
            <input
              type="text"
              id="goal-name"
              className="input-field"
              placeholder="Emergency Fund, Trip..."
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>

          <div className="input-group" style={{ marginTop: '1rem' }}>
            <label htmlFor="goal-target">Target Savings Amount (₹)</label>
            <div className="input-currency-wrapper">
              <span className="currency-prefix">₹</span>
              <input
                type="number"
                id="goal-target"
                className="input-field has-prefix"
                min={100}
                placeholder="50,000"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="input-group" style={{ marginTop: '1rem' }}>
            <label htmlFor="goal-split-pct">Linked Savings Allocation Percentage</label>
            <input
              type="number"
              id="goal-split-pct"
              className="input-field"
              min={1}
              max={100}
              placeholder="50"
              value={linkedSplitPercent}
              onChange={(e) => setLinkedSplitPercent(e.target.value)}
              required
            />
            <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              The portion of your monthly savings bucket linked to this goal.
            </p>
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" id="goal-submit-btn">
              {editingGoal?.id ? 'Save Changes' : 'Create Goal'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
