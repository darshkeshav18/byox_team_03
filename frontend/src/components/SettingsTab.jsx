import React, { useEffect, useState } from 'react';
import { normalizeSplits } from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

export default function SettingsTab({
  profile,
  preferences,
  activeTourStep,
  onDismissTourStep,
  onSaveSplits,
  onSavePreferences,
  onToggleSmsConsent,
  onToggleTooltips,
  onResetAllData,
  onShowToast,
}) {
  const [income, setIncome] = useState(String(profile?.income || 50000));
  const [splits, setSplits] = useState(profile?.budgetSplits || { needs: 50, wants: 30, savings: 20 });
  const [phone, setPhone] = useState(preferences?.notifications?.phoneNumber || '');
  const [overspendAlert, setOverspendAlert] = useState(preferences?.notifications?.overspend !== false);
  const [renewalAlert, setRenewalAlert] = useState(preferences?.notifications?.renewal !== false);

  useEffect(() => {
    if (profile) {
      setIncome(String(profile.income || 50000));
      setSplits(profile.budgetSplits || { needs: 50, wants: 30, savings: 20 });
    }
  }, [profile]);

  useEffect(() => {
    setPhone(preferences?.notifications?.phoneNumber || '');
    setOverspendAlert(preferences?.notifications?.overspend !== false);
    setRenewalAlert(preferences?.notifications?.renewal !== false);
  }, [preferences]);

  const handleSliderChange = (changedKey, rawVal) => {
    const nextVal = parseInt(rawVal, 10) || 0;
    const updated = normalizeSplits(
      changedKey === 'needs' ? nextVal : splits.needs,
      changedKey === 'wants' ? nextVal : splits.wants,
      changedKey === 'savings' ? nextVal : splits.savings,
      changedKey,
    );
    setSplits(updated);
  };

  const handleSaveSplits = () => {
    const parsedIncome = parseInt(income, 10);
    if (Number.isNaN(parsedIncome) || parsedIncome < 1000) {
      onShowToast('Net monthly income must be at least ₹1,000', 'danger');
      return;
    }
    if (splits.needs + splits.wants + splits.savings !== 100) {
      onShowToast('Splits must total 100%', 'danger');
      return;
    }
    onSaveSplits(parsedIncome, splits);
  };

  const handleNotificationChange = (nextOverspend, nextRenewal, nextPhone) => {
    onSavePreferences({
      overspend: nextOverspend,
      renewal: nextRenewal,
      goals: Boolean(preferences?.notifications?.goals ?? true),
      phoneNumber: nextPhone.trim(),
    });
  };

  return (
    <div id="tab-settings" className="tab-content active">
      <div className="settings-grid">
        <div className="card settings-group-card has-tour-tooltip">
          <TourTooltip step={9} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />

          <h3>Modify Budget Parameters</h3>

          <div className="input-group">
            <label htmlFor="settings-income">Modify Net Monthly Income (₹)</label>
            <div className="input-currency-wrapper">
              <span className="currency-prefix">₹</span>
              <input
                type="number"
                id="settings-income"
                className="input-field has-prefix"
                min={1000}
                value={income}
                onChange={(e) => setIncome(e.target.value)}
              />
            </div>
          </div>

          <div className="input-group">
            <label>Adjust Target Splits</label>
            <div className="split-slider-container">
              <div className="slider-group">
                <div className="slider-header" style={{ color: 'var(--color-needs)' }}>
                  <span>Needs Split</span>
                  <span id="label-settings-needs">{splits.needs}%</span>
                </div>
                <input
                  type="range"
                  id="slider-settings-needs"
                  className="slider-input"
                  min={0}
                  max={100}
                  value={splits.needs}
                  onChange={(e) => handleSliderChange('needs', e.target.value)}
                />
              </div>

              <div className="slider-group">
                <div className="slider-header" style={{ color: 'var(--color-wants)' }}>
                  <span>Wants Split</span>
                  <span id="label-settings-wants">{splits.wants}%</span>
                </div>
                <input
                  type="range"
                  id="slider-settings-wants"
                  className="slider-input"
                  min={0}
                  max={100}
                  value={splits.wants}
                  onChange={(e) => handleSliderChange('wants', e.target.value)}
                />
              </div>

              <div className="slider-group">
                <div className="slider-header" style={{ color: 'var(--color-savings)' }}>
                  <span>Savings Split</span>
                  <span id="label-settings-savings">{splits.savings}%</span>
                </div>
                <input
                  type="range"
                  id="slider-settings-savings"
                  className="slider-input"
                  min={0}
                  max={100}
                  value={splits.savings}
                  onChange={(e) => handleSliderChange('savings', e.target.value)}
                />
              </div>

              <div className="split-validation">
                <span>Total Split:</span>
                <span id="settings-split-total" className="split-total-badge valid">
                  {splits.needs + splits.wants + splits.savings}% (Valid)
                </span>
              </div>
            </div>
          </div>

          <button type="button" className="btn btn-primary" onClick={handleSaveSplits}>
            Save Split Allocations
          </button>
        </div>

        <div className="card settings-group-card">
          <h3>Notifications &amp; Database Controls</h3>

          <div className="input-group" style={{ paddingBottom: '1rem', borderBottom: '1px solid var(--border-color)' }}>
            <label htmlFor="settings-phone">SMS Warning Alert Mobile Number</label>
            <input
              type="tel"
              id="settings-phone"
              className="input-field"
              placeholder="e.g. 9876543210"
              maxLength={10}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              onBlur={() => handleNotificationChange(overspendAlert, renewalAlert, phone)}
            />
          </div>

          <div className="settings-option">
            <div className="settings-option-text">
              <h4>Mid-Month Overspend Alert</h4>
              <p>Nudges you if Needs or Wants exceed limits mid-month.</p>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                id="pref-alert-overspend"
                checked={overspendAlert}
                onChange={(e) => {
                  const next = e.target.checked;
                  setOverspendAlert(next);
                  handleNotificationChange(next, renewalAlert, phone);
                }}
              />
              <span className="switch-slider" />
            </label>
          </div>

          <div className="settings-option">
            <div className="settings-option-text">
              <h4>Subscription Reminders</h4>
              <p>Alerts before renewal dates (3 days prior).</p>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                id="pref-alert-renewal"
                checked={renewalAlert}
                onChange={(e) => {
                  const next = e.target.checked;
                  setRenewalAlert(next);
                  handleNotificationChange(overspendAlert, next, phone);
                }}
              />
              <span className="switch-slider" />
            </label>
          </div>

          <div className="settings-option">
            <div className="settings-option-text">
              <h4>Bank SMS Auto-read</h4>
              <p>Simulates reading incoming notifications to trigger parser.</p>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                id="settings-pref-sms"
                checked={profile?.smsConsent !== false}
                onChange={(e) => onToggleSmsConsent(e.target.checked)}
              />
              <span className="switch-slider" />
            </label>
          </div>

          <div className="settings-option">
            <div className="settings-option-text">
              <h4>Onboarding Walkthrough Tooltips</h4>
              <p>Displays helpful explanation bubbles when hovering over key components.</p>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                id="settings-pref-tooltips"
                checked={preferences?.showTooltips !== false}
                onChange={(e) => onToggleTooltips(e.target.checked)}
              />
              <span className="switch-slider" />
            </label>
          </div>

          <div className="settings-option">
            <div className="settings-option-text" style={{ color: 'var(--color-danger)' }}>
              <h4>Database Reset</h4>
              <p>Permanently delete all registered transactions, goals, and history.</p>
            </div>
            <button type="button" className="btn btn-danger" onClick={onResetAllData}>
              Clear All Data
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
