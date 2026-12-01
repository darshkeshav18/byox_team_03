import React, { useCallback, useEffect, useState } from 'react';
import { AlertOctagon, ArrowLeft, BarChart2, Briefcase } from 'lucide-react';
import { fetchAdminAnalytics, loginUser, setStoredToken, STORAGE_KEYS } from '../lib/api.js';
import { formatNumber } from '../lib/budgetMath.js';

export default function AdminPage({ token, user, onTokenChange, onUserChange, onBackToApp, onShowToast }) {
  const [status, setStatus] = useState(token ? 'checking' : 'unauthenticated');
  const [analytics, setAnalytics] = useState(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadAnalytics = useCallback(async (activeToken) => {
    if (!activeToken) {
      setAnalytics(null);
      setStatus('unauthenticated');
      return;
    }

    setStatus('checking');
    setAnalytics(null);
    try {
      const data = await fetchAdminAnalytics(activeToken);
      setAnalytics(data);
      setStatus('authorized');
    } catch (err) {
      setAnalytics(null);
      if (err.status === 403) {
        setStatus('forbidden');
      } else {
        setStatus('unauthenticated');
        if (err.status === 401) {
          onTokenChange('');
          setStoredToken('');
        }
      }
    }
  }, [onTokenChange]);

  useEffect(() => {
    loadAnalytics(token);
  }, [token, loadAnalytics]);

  const handleAdminSignIn = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await loginUser(username.trim(), password);
      const nextUser = { loggedIn: true, username: res.username, isGuest: false };
      setStoredToken(res.access_token);
      localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(nextUser));
      onTokenChange(res.access_token);
      onUserChange(nextUser);
      setPassword('');
    } catch (err) {
      onShowToast(err.message || 'Authentication failed', 'danger');
    } finally {
      setSubmitting(false);
    }
  };

  // Strict zero-flash rule: never render analytics DOM until status === 'authorized' && analytics is populated
  if (status === 'checking') {
    return (
      <div className="auth-card" style={{ margin: 'auto', textAlign: 'center' }}>
        <div className="auth-brand" style={{ justifyContent: 'center' }}>
          <div className="brand-icon">MW</div>
          <h2>Admin Console</h2>
        </div>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
          Verifying administrator privileges...
        </p>
      </div>
    );
  }

  if (status === 'unauthenticated') {
    return (
      <div className="auth-card" style={{ margin: 'auto' }}>
        <div className="auth-brand">
          <div className="brand-icon">MW</div>
          <h2>Admin Sign In</h2>
        </div>
        <p className="auth-tagline">Sign in with an administrator account to inspect platform analytics.</p>

        <form className="auth-form active" onSubmit={handleAdminSignIn}>
          <div className="input-group">
            <label htmlFor="admin-login-username">Admin Username</label>
            <input
              type="text"
              id="admin-login-username"
              className="input-field"
              placeholder="Enter admin username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </div>
          <div className="input-group">
            <label htmlFor="admin-login-password">Password</label>
            <input
              type="password"
              id="admin-login-password"
              className="input-field"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: '100%' }} disabled={submitting}>
            {submitting ? 'Verifying...' : 'Sign In to Admin Console'}
          </button>
        </form>

        <a
          href="/"
          className="btn btn-secondary"
          style={{ width: '100%', marginTop: '0.75rem' }}
          onClick={(e) => {
            e.preventDefault();
            onBackToApp();
          }}
        >
          <ArrowLeft style={{ width: '14px' }} /> Back to App
        </a>
      </div>
    );
  }

  if (status === 'forbidden' || !analytics) {
    return (
      <div className="auth-card" style={{ margin: 'auto', textAlign: 'center' }} id="admin-forbidden-card">
        <div style={{ display: 'flex', justifyContent: 'center', color: 'var(--color-danger)', marginBottom: '0.5rem' }}>
          <AlertOctagon />
        </div>
        <h2 style={{ marginBottom: '0.5rem' }}>Admin access required</h2>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', lineHeight: 1.5, marginBottom: '1.25rem' }}>
          {user?.username
            ? `Signed in as "${user.username}", which does not hold administrator privileges.`
            : 'Your account does not hold administrator privileges.'}
        </p>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <a
            href="/"
            className="btn btn-primary"
            style={{ width: '100%' }}
            onClick={(e) => {
              e.preventDefault();
              onBackToApp();
            }}
          >
            <ArrowLeft style={{ width: '14px' }} /> Back to App
          </a>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ width: '100%' }}
            onClick={() => {
              setStoredToken('');
              onTokenChange('');
              setStatus('unauthenticated');
            }}
          >
            Sign In with Another Account
          </button>
        </div>
      </div>
    );
  }

  const totalUsers = analytics.totalUsers || 0;
  const denomUsers = totalUsers || 1;
  const splits = analytics.professionSplit || {};
  const categories = analytics.topCategories || [];

  return (
    <div className="admin-container">
      <div className="admin-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <div className="brand-icon">MW</div>
          <div>
            <h2>MoneyWise Administrative Platform</h2>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginTop: '0.15rem' }}>
              Anonymized aggregated statistics for operational decisions
            </p>
          </div>
        </div>
        <a
          href="/"
          className="btn btn-secondary"
          style={{ fontSize: '0.85rem', padding: '0.5rem 1rem' }}
          onClick={(e) => {
            e.preventDefault();
            onBackToApp();
          }}
        >
          <ArrowLeft style={{ width: '14px' }} /> Back to App
        </a>
      </div>

      <div className="admin-stats-grid">
        <div className="stat-box">
          <span className="stat-title">Active User Base</span>
          <span className="stat-value" id="stat-users">
            {formatNumber(totalUsers)}
          </span>
          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
            {analytics.nonAdminCount ?? totalUsers} standard • {analytics.adminCount ?? 0} admin
          </span>
        </div>
        <div className="stat-box success">
          <span className="stat-title">Average Monthly Income</span>
          <span className="stat-value" id="stat-income">
            ₹{formatNumber(analytics.avgIncome || 0)}
          </span>
        </div>
        <div className="stat-box danger">
          <span className="stat-title">Cumulative Outflows (Spent)</span>
          <span className="stat-value" id="stat-expenses">
            ₹{formatNumber(analytics.totalExpenses || 0)}
          </span>
        </div>
        <div className="stat-box info">
          <span className="stat-title">Cumulative Asset Value (Saved)</span>
          <span className="stat-value" id="stat-savings">
            ₹{formatNumber(analytics.totalSavings || 0)}
          </span>
        </div>
      </div>

      <div className="admin-main-grid">
        <div className="card">
          <h3
            style={{
              marginBottom: '1rem',
              borderBottom: '1px solid var(--border-color)',
              paddingBottom: '0.5rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
            }}
          >
            <Briefcase style={{ color: 'var(--color-accent)' }} /> Profession Demographic
          </h3>
          <div id="profession-list" style={{ display: 'flex', flexDirection: 'column' }}>
            {Object.keys(splits).length === 0 ? (
              <p style={{ textAlign: 'center', padding: '1.5rem', color: 'var(--text-muted)' }}>
                No demographics logged yet
              </p>
            ) : (
              Object.keys(splits).map((prof) => {
                const count = splits[prof];
                const pct = Math.round((count / denomUsers) * 100);
                return (
                  <div key={prof} className="dist-row">
                    <span style={{ fontWeight: 600, fontSize: '0.9rem', minWidth: '100px' }}>{prof}</span>
                    <div className="bar-wrapper">
                      <div className="bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                    <span style={{ fontWeight: 700, color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
                      {count} user(s) ({pct}%)
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="card">
          <h3
            style={{
              marginBottom: '1rem',
              borderBottom: '1px solid var(--border-color)',
              paddingBottom: '0.5rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
            }}
          >
            <BarChart2 style={{ color: 'var(--color-wants)' }} /> Top Spending Categories
          </h3>
          <div id="category-list" style={{ display: 'flex', flexDirection: 'column' }}>
            {categories.length === 0 ? (
              <p style={{ textAlign: 'center', padding: '1.5rem', color: 'var(--text-muted)' }}>
                No transactions logged yet
              </p>
            ) : (
              categories.map((cat) => (
                <div key={cat.category} className="dist-row">
                  <span style={{ fontWeight: 600, fontSize: '0.9rem', minWidth: '150px' }}>{cat.category}</span>
                  <span style={{ fontWeight: 800, color: 'var(--color-wants)', fontSize: '0.95rem' }}>
                    ₹{formatNumber(cat.amount)}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
