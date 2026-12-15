import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';

const STANDARD_SUBS = ['Netflix', 'Prime Video', 'Hotstar', 'Spotify', 'Zee5'];

export default function SubscriptionModal({ isOpen, editingSub, onClose, onSave, inline = false }) {
  const todayStr = new Date().toISOString().split('T')[0];
  const [nameChoice, setNameChoice] = useState('Netflix');
  const [customName, setCustomName] = useState('');
  const [cost, setCost] = useState('');
  const [billingDate, setBillingDate] = useState('');
  const [lastUsedDate, setLastUsedDate] = useState(todayStr);

  useEffect(() => {
    if (!isOpen) return;
    if (editingSub) {
      if (STANDARD_SUBS.includes(editingSub.name)) {
        setNameChoice(editingSub.name);
        setCustomName('');
      } else {
        setNameChoice('custom');
        setCustomName(editingSub.name || '');
      }
      setCost(String(editingSub.cost || ''));
      setBillingDate(String(editingSub.billingDate || 1));
      setLastUsedDate(editingSub.lastUsedDate || todayStr);
    } else {
      setNameChoice('Netflix');
      setCustomName('');
      setCost('');
      setBillingDate('');
      setLastUsedDate(todayStr);
    }
  }, [isOpen, editingSub, todayStr]);

  if (!isOpen) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const finalName = nameChoice === 'custom' ? customName.trim() : nameChoice;
    const costNum = parseInt(cost, 10);
    const billingDay = parseInt(billingDate, 10);
    if (!finalName || Number.isNaN(costNum) || costNum <= 0 || Number.isNaN(billingDay)) return;

    onSave({
      id: editingSub?.id || null,
      name: finalName,
      cost: costNum,
      billingDate: billingDay,
      lastUsedDate,
    });
  };

  return (
    <div id="modal-subscription" className={inline ? "chat-inline-form" : "modal-overlay active"}>
      <div className={inline ? "chat-card chat-card-form" : "modal-card"}>
        <div className="modal-header">
          <h3 id="sub-modal-title">{editingSub?.id ? 'Edit Subscription Details' : 'Track Subscription Drain'}</h3>
          <button type="button" className="btn-icon" onClick={onClose}>
            <X />
          </button>
        </div>

        <form id="subscription-form" onSubmit={handleSubmit}>
          <div className="input-group">
            <label htmlFor="sub-name">Subscription Service Name</label>
            <select
              id="sub-name"
              className="input-field"
              value={nameChoice}
              onChange={(e) => {
                setNameChoice(e.target.value);
                if (e.target.value !== 'custom') setCustomName('');
              }}
              required
            >
              <option value="Netflix">Netflix</option>
              <option value="Prime Video">Amazon Prime Video</option>
              <option value="Hotstar">Disney+ Hotstar</option>
              <option value="Spotify">Spotify</option>
              <option value="Zee5">Zee5</option>
              <option value="custom">Other / Custom Service</option>
            </select>
          </div>

          {nameChoice === 'custom' && (
            <div className="input-group" id="custom-sub-name-group" style={{ marginTop: '1rem' }}>
              <label htmlFor="sub-custom-name">Custom Service Name</label>
              <input
                type="text"
                id="sub-custom-name"
                className="input-field"
                placeholder="YouTube Premium"
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
                required
              />
            </div>
          )}

          <div className="input-group" style={{ marginTop: '1rem' }}>
            <label htmlFor="sub-cost">Monthly Billing Cost (₹)</label>
            <div className="input-currency-wrapper">
              <span className="currency-prefix">₹</span>
              <input
                type="number"
                id="sub-cost"
                className="input-field has-prefix"
                min={1}
                placeholder="199"
                value={cost}
                onChange={(e) => setCost(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="input-group" style={{ marginTop: '1rem' }}>
            <label htmlFor="sub-billing-date">Monthly Billing Day (1 - 31)</label>
            <input
              type="number"
              id="sub-billing-date"
              className="input-field"
              min={1}
              max={31}
              placeholder="5"
              value={billingDate}
              onChange={(e) => setBillingDate(e.target.value)}
              required
            />
          </div>

          <div className="input-group" style={{ marginTop: '1rem' }}>
            <label htmlFor="sub-last-used">Last Day Used / Accessed</label>
            <input
              type="date"
              id="sub-last-used"
              className="input-field"
              value={lastUsedDate}
              onChange={(e) => setLastUsedDate(e.target.value)}
              required
            />
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" id="sub-submit-btn">
              {editingSub ? 'Save Changes' : 'Track Subscription'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
