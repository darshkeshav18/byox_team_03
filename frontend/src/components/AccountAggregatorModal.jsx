import React, { useEffect, useState } from 'react';
import { Landmark, X } from 'lucide-react';

export default function AccountAggregatorModal({ isOpen, onClose, onShowToast, onVerified }) {
  const [step, setStep] = useState('phone');
  const [phone, setPhone] = useState('');
  const [otp, setOtp] = useState('');

  useEffect(() => {
    if (isOpen) {
      setStep('phone');
      setPhone('');
      setOtp('');
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSendOtp = () => {
    if (phone.trim().length < 10) {
      onShowToast('Please enter a valid 10-digit mobile number', 'warning');
      return;
    }
    onShowToast('Authorization OTP code dispatched to phone', 'info');
    setStep('otp');
  };

  const handleConfirmOtp = () => {
    if (otp.trim().length < 6) {
      onShowToast('OTP must be 6 digits', 'warning');
      return;
    }
    onShowToast('Consent Verified. Banking records linked successfully!', 'success');
    onVerified();
  };

  return (
    <div id="modal-aa-sim" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '440px' }}>
        <div className="modal-header">
          <h3 style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <Landmark style={{ color: 'var(--color-accent)' }} /> Account Aggregator
          </h3>
          <button type="button" className="btn-icon" onClick={onClose}>
            <X />
          </button>
        </div>

        {step === 'phone' ? (
          <div id="aa-view-phone">
            <p style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
              Enter mobile number linked with your bank accounts.
            </p>
            <div className="input-group" style={{ marginTop: '1rem' }}>
              <label htmlFor="aa-phone">Mobile Number</label>
              <input
                type="tel"
                id="aa-phone"
                className="input-field"
                placeholder="98765 43210"
                maxLength={10}
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
            <button
              type="button"
              className="btn btn-primary"
              style={{ width: '100%', marginTop: '1.5rem' }}
              onClick={handleSendOtp}
            >
              Send Consent OTP
            </button>
          </div>
        ) : (
          <div id="aa-view-otp">
            <p style={{ fontSize: '0.875rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
              Enter the 6-digit OTP code received.
            </p>
            <div className="input-group" style={{ marginTop: '1rem' }}>
              <label htmlFor="aa-otp">One-Time Password (OTP)</label>
              <input
                type="text"
                id="aa-otp"
                className="input-field"
                placeholder="123456"
                maxLength={6}
                style={{ letterSpacing: '0.5em', textAlign: 'center', fontWeight: 700 }}
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
              />
            </div>
            <button
              type="button"
              className="btn btn-primary"
              style={{ width: '100%', marginTop: '1.5rem' }}
              onClick={handleConfirmOtp}
            >
              Verify and Connect
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
