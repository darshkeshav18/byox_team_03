import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Briefcase,
  FileUp,
  GraduationCap,
  Keyboard,
  Laptop,
  MoreHorizontal,
  ShieldCheck,
  Store,
} from 'lucide-react';
import { normalizeSplits } from '../lib/budgetMath.js';
import AccountAggregatorModal from './AccountAggregatorModal.jsx';
import StatementUploadModal from './StatementUploadModal.jsx';

const PROFESSIONS = [
  { type: 'Salaried', icon: Briefcase },
  { type: 'Freelancer', icon: Laptop },
  { type: 'Business Owner', icon: Store },
  { type: 'Student', icon: GraduationCap },
  { type: 'Others', icon: MoreHorizontal },
];

export default function OnboardingScreen({ onComplete, onLogout, onShowToast }) {
  const [step, setStep] = useState(1);
  const [profession, setProfession] = useState('Salaried');
  const [customProfession, setCustomProfession] = useState('');
  const [income, setIncome] = useState('');
  const [splits, setSplits] = useState({ needs: 50, wants: 30, savings: 20 });
  const [smsConsent, setSmsConsent] = useState(true);
  const [aaOpen, setAaOpen] = useState(false);
  const [statementOpen, setStatementOpen] = useState(false);

  const handleSliderChange = (key, rawVal) => {
    const val = parseInt(rawVal, 10) || 0;
    const next = normalizeSplits(
      key === 'needs' ? val : splits.needs,
      key === 'wants' ? val : splits.wants,
      key === 'savings' ? val : splits.savings,
      key,
    );
    setSplits(next);
  };

  const handleStep1Submit = (e) => {
    e.preventDefault();
    if (splits.needs + splits.wants + splits.savings !== 100) {
      onShowToast('Allocations must total 100%', 'danger');
      return;
    }
    setStep(2);
  };

  const finishOnboarding = (bankingConnected) => {
    const parsedIncome = parseInt(income, 10) || 50000;
    const finalProfession =
      profession === 'Others' ? customProfession.trim() || 'Custom' : profession;

    onComplete({
      profession: finalProfession,
      income: parsedIncome,
      budgetSplits: splits,
      bankingConnected,
      smsConsent,
    });
  };

  return (
    <div id="onboarding-overlay">
      <div className="onboarding-card">
        <div className="onboard-steps-indicator">
          <div className={`step-dot ${step >= 1 ? 'active' : ''}`} id="dot-step-1" title="Account Setup">
            1
          </div>
          <div className="step-line" />
          <div className={`step-dot ${step >= 2 ? 'active' : ''}`} id="dot-step-2" title="Banking Linker">
            2
          </div>
        </div>

        <div className="onboarding-title-group" style={{ position: 'relative' }}>
          <a
            href="#"
            onClick={(e) => {
              e.preventDefault();
              onLogout();
            }}
            className="auth-link"
            style={{
              position: 'absolute',
              left: 0,
              top: '50%',
              transform: 'translateY(-50%)',
              fontSize: '0.8rem',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.25rem',
              fontWeight: 600,
            }}
          >
            <ArrowLeft size={14} /> Sign Out
          </a>
          <h2 id="onboard-title" style={{ margin: '0 auto', textAlign: 'center' }}>
            {step === 2 ? 'Link Bank Statement' : 'Configure Profile'}
          </h2>
          <p id="onboard-desc" style={{ marginTop: '0.5rem', textAlign: 'center' }}>
            {step === 2
              ? 'Connect transaction data automatically or continue manually'
              : 'Customize your profession and budget splits'}
          </p>
        </div>

        {step === 1 ? (
          <div id="onboard-step-1" className="onboard-step-pane active">
            <form id="onboard-profile-form" onSubmit={handleStep1Submit}>
              <div className="input-group">
                <label>Choose Your Profession Profile</label>
                <div className="user-types-grid">
                  {PROFESSIONS.map(({ type, icon: Icon }) => (
                    <div
                      key={type}
                      className={`user-type-btn ${profession === type ? 'selected' : ''}`}
                      data-type={type}
                      onClick={() => setProfession(type)}
                    >
                      <Icon />
                      <span>{type}</span>
                    </div>
                  ))}
                </div>
              </div>

              {profession === 'Others' && (
                <div className="input-group" id="onboard-custom-prof-container" style={{ marginTop: '1rem' }}>
                  <label htmlFor="onboard-custom-profession">Please Specify Your Profession</label>
                  <input
                    type="text"
                    id="onboard-custom-profession"
                    className="input-field"
                    placeholder="e.g. Homemaker, Retired, Consultant"
                    value={customProfession}
                    onChange={(e) => setCustomProfession(e.target.value)}
                    required
                  />
                </div>
              )}

              <div className="input-group" style={{ marginTop: '1.25rem' }}>
                <label htmlFor="onboard-income">Monthly Take-Home Income (₹)</label>
                <div className="input-currency-wrapper">
                  <span className="currency-prefix">₹</span>
                  <input
                    type="number"
                    id="onboard-income"
                    className="input-field has-prefix"
                    placeholder="50,000"
                    min={1000}
                    value={income}
                    onChange={(e) => setIncome(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="input-group" style={{ marginTop: '1.25rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <label>Budget Allocation Splits</label>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '0.25rem 0.5rem', fontSize: '0.7rem' }}
                    onClick={() => setSplits({ needs: 50, wants: 30, savings: 20 })}
                  >
                    Reset to 50/30/20
                  </button>
                </div>

                <div className="split-slider-container">
                  <div className="slider-group">
                    <div className="slider-header" style={{ color: 'var(--color-needs)' }}>
                      <span className="split-title">
                        <span className="split-dot split-needs-dot" /> Needs (Essential)
                      </span>
                      <span id="label-needs">{splits.needs}%</span>
                    </div>
                    <input
                      type="range"
                      id="slider-needs"
                      className="slider-input"
                      min={0}
                      max={100}
                      value={splits.needs}
                      onChange={(e) => handleSliderChange('needs', e.target.value)}
                    />
                  </div>

                  <div className="slider-group">
                    <div className="slider-header" style={{ color: 'var(--color-wants)' }}>
                      <span className="split-title">
                        <span className="split-dot split-wants-dot" /> Wants (Lifestyle)
                      </span>
                      <span id="label-wants">{splits.wants}%</span>
                    </div>
                    <input
                      type="range"
                      id="slider-wants"
                      className="slider-input"
                      min={0}
                      max={100}
                      value={splits.wants}
                      onChange={(e) => handleSliderChange('wants', e.target.value)}
                    />
                  </div>

                  <div className="slider-group">
                    <div className="slider-header" style={{ color: 'var(--color-savings)' }}>
                      <span className="split-title">
                        <span className="split-dot split-savings-dot" /> Savings (Wealth)
                      </span>
                      <span id="label-savings">{splits.savings}%</span>
                    </div>
                    <input
                      type="range"
                      id="slider-savings"
                      className="slider-input"
                      min={0}
                      max={100}
                      value={splits.savings}
                      onChange={(e) => handleSliderChange('savings', e.target.value)}
                    />
                  </div>

                  <div className="split-validation">
                    <span>Total Allocation:</span>
                    <span id="split-total-badge" className="split-total-badge valid">
                      100% (Valid)
                    </span>
                  </div>
                </div>
              </div>

              <div
                style={{
                  marginTop: '1.25rem',
                  background: 'var(--bg-tertiary)',
                  padding: '1rem',
                  borderRadius: '12px',
                  border: '1px solid var(--border-color)',
                }}
              >
                <label className="checkbox-group">
                  <input
                    type="checkbox"
                    id="onboard-perm-sms"
                    checked={smsConsent}
                    onChange={(e) => setSmsConsent(e.target.checked)}
                  />
                  <span>Auto-detect SMS receipts to categorize transactions</span>
                </label>
              </div>

              <button
                type="submit"
                id="onboard-submit-1"
                className="btn btn-primary"
                style={{ width: '100%', marginTop: '1.5rem' }}
              >
                Continue to Integration <ArrowRight style={{ width: '16px' }} />
              </button>
            </form>
          </div>
        ) : (
          <div id="onboard-step-2" className="onboard-step-pane active">
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <label style={{ textAlign: 'center', display: 'block', fontWeight: 600 }}>
                Link Bank Statement Balance
              </label>

              <div className="card bank-link-card" onClick={() => setAaOpen(true)}>
                <div className="bank-link-icon">
                  <ShieldCheck size={24} style={{ color: 'var(--color-success)' }} />
                </div>
                <div className="bank-link-desc">
                  <h4>Secure Account Aggregator (Recommended)</h4>
                  <p>Consent-driven linkage with HDFC, ICICI, SBI. Instant balance updates.</p>
                </div>
                <div className="bank-link-badge success">Auto</div>
              </div>

              <div className="card bank-link-card" onClick={() => setStatementOpen(true)}>
                <div className="bank-link-icon">
                  <FileUp size={24} style={{ color: 'var(--color-accent)' }} />
                </div>
                <div className="bank-link-desc">
                  <h4>Upload Bank Statement File</h4>
                  <p>Statement import is coming soon. Nothing can be imported yet.</p>
                </div>
                <div className="bank-link-badge">Coming soon</div>
              </div>

              <div className="card bank-link-card" onClick={() => finishOnboarding(false)}>
                <div className="bank-link-icon">
                  <Keyboard size={24} style={{ color: 'var(--text-secondary)' }} />
                </div>
                <div className="bank-link-desc">
                  <h4>Bypass Linking (Manual Entry)</h4>
                  <p>Log all deposits and expenses manually at your own convenience.</p>
                </div>
                <div className="bank-link-badge">Skip</div>
              </div>
            </div>

            <div style={{ display: 'flex', gap: '1rem', marginTop: '2rem' }}>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ flex: 1 }}
                onClick={() => setStep(1)}
              >
                <ArrowLeft style={{ width: '16px' }} /> Back
              </button>
            </div>
          </div>
        )}
      </div>

      <AccountAggregatorModal
        isOpen={aaOpen}
        onClose={() => setAaOpen(false)}
        onShowToast={onShowToast}
        onVerified={() => {
          setAaOpen(false);
          finishOnboarding(true);
        }}
      />

      <StatementUploadModal
        isOpen={statementOpen}
        onClose={() => setStatementOpen(false)}
        onShowToast={onShowToast}
        onParsed={() => {
          setStatementOpen(false);
          finishOnboarding(true);
        }}
      />
    </div>
  );
}
