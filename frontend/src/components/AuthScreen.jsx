import React, { useState } from 'react';
import { UserCheck } from 'lucide-react';

export default function AuthScreen({ onLogin, onRegister, onGuest, onShowToast, onNavigate }) {
  const [activeTab, setActiveTab] = useState('login');
  const [loginUsername, setLoginUsername] = useState('');
  const [loginPassword, setLoginPassword] = useState('');

  const [signupUsername, setSignupUsername] = useState('');
  const [signupEmail, setSignupEmail] = useState('');
  const [signupPassword, setSignupPassword] = useState('');
  const [signupConfirm, setSignupConfirm] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await onLogin(loginUsername.trim(), loginPassword);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignupSubmit = async (e) => {
    e.preventDefault();
    if (signupPassword !== signupConfirm) {
      onShowToast('Passwords do not match!', 'danger');
      return;
    }
    setSubmitting(true);
    try {
      await onRegister(signupUsername.trim(), signupEmail.trim(), signupPassword);
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgotPassword = (e) => {
    e.preventDefault();
    onShowToast("Password reset isn't available yet. Please contact support.", 'info');
  };

  return (
    <div id="auth-overlay">
      <div className="auth-card">
        <div className="auth-brand">
          <div className="brand-icon">MW</div>
          <h2>MoneyWise</h2>
        </div>
        <p className="auth-tagline">Spend Smarter. Save Faster. Accumulate Wealth.</p>

        <div className="auth-tabs">
          <button
            id="tab-btn-login"
            type="button"
            className={`auth-tab-btn ${activeTab === 'login' ? 'active' : ''}`}
            onClick={() => setActiveTab('login')}
          >
            Sign In
          </button>
          <button
            id="tab-btn-signup"
            type="button"
            className={`auth-tab-btn ${activeTab === 'signup' ? 'active' : ''}`}
            onClick={() => setActiveTab('signup')}
          >
            Create Account
          </button>
        </div>

        {activeTab === 'login' ? (
          <form id="login-form" className="auth-form" onSubmit={handleLoginSubmit}>
            <div className="input-group">
              <label htmlFor="login-username">Username or Email</label>
              <input
                type="text"
                id="login-username"
                className="input-field"
                placeholder="wealth_builder"
                value={loginUsername}
                onChange={(e) => setLoginUsername(e.target.value)}
                required
              />
            </div>
            <div className="input-group">
              <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                <label htmlFor="login-password">Password</label>
                <a href="#" className="auth-link" onClick={handleForgotPassword}>
                  Forgot Password?
                </a>
              </div>
              <input
                type="password"
                id="login-password"
                className="input-field"
                placeholder="••••••••"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                required
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%', marginTop: '0.5rem' }}
              disabled={submitting}
            >
              {submitting ? 'Signing In...' : 'Access Dashboard'}
            </button>
          </form>
        ) : (
          <form id="signup-form" className="auth-form" onSubmit={handleSignupSubmit}>
            <div className="input-group">
              <label htmlFor="signup-username">Preferred Username</label>
              <input
                type="text"
                id="signup-username"
                className="input-field"
                placeholder="wealth_builder"
                value={signupUsername}
                onChange={(e) => setSignupUsername(e.target.value)}
                required
              />
            </div>
            <div className="input-group">
              <label htmlFor="signup-email">Email Address</label>
              <input
                type="email"
                id="signup-email"
                className="input-field"
                placeholder="builder@moneywise.in"
                value={signupEmail}
                onChange={(e) => setSignupEmail(e.target.value)}
                required
              />
            </div>
            <div className="input-group">
              <label htmlFor="signup-password">Secure Password</label>
              <input
                type="password"
                id="signup-password"
                className="input-field"
                placeholder="Min. 8 characters"
                minLength={8}
                value={signupPassword}
                onChange={(e) => setSignupPassword(e.target.value)}
                required
              />
            </div>
            <div className="input-group">
              <label htmlFor="signup-confirm">Confirm Password</label>
              <input
                type="password"
                id="signup-confirm"
                className="input-field"
                placeholder="Re-type password"
                value={signupConfirm}
                onChange={(e) => setSignupConfirm(e.target.value)}
                required
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%', marginTop: '0.5rem' }}
              disabled={submitting}
            >
              {submitting ? 'Creating Account...' : 'Create My Account'}
            </button>
          </form>
        )}

        <div className="auth-divider">
          <span>OR</span>
        </div>

        <button
          type="button"
          className="btn btn-secondary"
          style={{ width: '100%' }}
          onClick={onGuest}
        >
          <UserCheck style={{ width: '16px' }} /> Continue as Guest
        </button>

        <div className="auth-legal-links">
          <a
            href="/privacy"
            onClick={(e) => {
              if (onNavigate) {
                e.preventDefault();
                onNavigate('/privacy');
              }
            }}
          >
            Privacy Policy
          </a>
          <span aria-hidden="true">·</span>
          <a
            href="/terms"
            onClick={(e) => {
              if (onNavigate) {
                e.preventDefault();
                onNavigate('/terms');
              }
            }}
          >
            Terms &amp; Conditions
          </a>
        </div>
      </div>
    </div>
  );
}
