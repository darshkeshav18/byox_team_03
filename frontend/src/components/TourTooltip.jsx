import React, { useEffect, useRef } from 'react';

export const TOUR_STEPS_META = {
  1: {
    tab: 'dashboard',
    header: 'Remaining Balance',
    body: 'Your live budget balance after income split. Updates every time you log an expense.',
  },
  2: {
    tab: 'dashboard',
    header: '50/30/20 Allocation',
    body: 'MoneyWise splits your income automatically. Needs covers rent, EMI & groceries — 50% by default. Drag to adjust.',
  },
  3: {
    tab: 'expenses',
    header: 'Quick Expense Entry',
    body: 'Log any expense in 3 taps. Pick your budget bucket, add a note, and MoneyWise updates your balance instantly.',
  },
  4: {
    tab: 'subscriptions',
    header: 'Track Subscription Drain',
    body: 'Monitor your streaming services, bills, and monthly recurring drains under your Wants budget.',
  },
  5: {
    tab: 'goals',
    header: 'Named Savings Goals',
    body: 'Create dedicated targets (like Emergency Funds) linked directly to your 20% Savings split.',
  },
  6: {
    tab: 'investments',
    header: 'Asset Portfolio & SIPs',
    body: 'Track mutual funds, stocks, gold, and monthly SIP holdings with automated 12% CAGR 5-year projections.',
  },
  7: {
    tab: 'insights',
    header: 'Spend Analytics',
    body: 'Compare your actual spending proportions with your targets in real time using interactive Chart.js graphs.',
  },
  8: {
    tab: 'report',
    header: 'Strategic Compliance Audits',
    body: 'Generate monthly PDF reports and compliance scoring out of 100 based on your split allocations.',
  },
  9: {
    tab: 'settings',
    header: 'Modify Budget & System',
    body: 'Adjust income splits using lock-step balance sliders, change alerts, or manage system preferences.',
  },
};

export default function TourTooltip({ step, activeTourStep, tourDismissed, onDismiss }) {
  const cardRef = useRef(null);
  const meta = TOUR_STEPS_META[step];
  const isActive = activeTourStep === step && !tourDismissed;

  useEffect(() => {
    if (isActive && cardRef.current && typeof cardRef.current.scrollIntoView === 'function') {
      cardRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [isActive]);

  if (!meta) return null;

  return (
    <div
      ref={cardRef}
      id={`tour-step-${step}`}
      className={`tour-tooltip-card tooltip-bottom${isActive ? ' active-step' : ''}`}
    >
      <div className="tooltip-arrow" />
      <span className="tooltip-header">{meta.header}</span>
      <span className="tooltip-body-text">{meta.body}</span>
      <div className="tooltip-footer">
        <div className="tooltip-dots">
          {Array.from({ length: 9 }, (_, i) => (
            <span key={i + 1} className={`dot${i + 1 === step ? ' active' : ''}`} />
          ))}
        </div>
        <div className="tooltip-actions">
          <button
            type="button"
            className="tooltip-skip-btn"
            onClick={(e) => {
              e.stopPropagation();
              onDismiss(step, true);
            }}
          >
            Skip
          </button>
          <button
            type="button"
            className="tooltip-btn"
            onClick={(e) => {
              e.stopPropagation();
              onDismiss(step, false);
            }}
          >
            {step === 9 ? 'Done' : 'Got It'}
          </button>
        </div>
      </div>
    </div>
  );
}
