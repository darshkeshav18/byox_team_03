import React, { useCallback, useEffect, useState } from 'react';
import AlertsDeck from './components/AlertsDeck.jsx';
import AuthScreen from './components/AuthScreen.jsx';
import DashboardTab from './components/DashboardTab.jsx';
import MobileHeader from './components/MobileHeader.jsx';
import MobileNavBar from './components/MobileNavBar.jsx';
import OnboardingScreen from './components/OnboardingScreen.jsx';
import Sidebar from './components/Sidebar.jsx';
import ToastContainer from './components/ToastContainer.jsx';
import {
  notifyLoginSuccess,
  notifyLogout,
  registerForceReloadHandler,
  syncSavingsThresholdToAndroid,
} from './bridge/androidBridge.js';
import {
  clearSessionStorage,
  fetchMetaConstants,
  fetchUserData,
  getStoredToken,
  loginUser,
  registerUser,
  setStoredToken,
  STORAGE_KEYS,
  syncUserData,
} from './lib/api.js';
import { evaluateBudgetAlerts } from './lib/budgetMath.js';
import { DEFAULT_INVESTMENT_ASSET_TYPES } from './lib/constants.js';

const TAB_TITLES = {
  dashboard: 'Financial Dashboard',
  expenses: 'Expenses Ledger',
  subscriptions: 'Recurring Subscriptions',
  goals: 'Savings Objectives',
  investments: 'Asset Portfolio',
  insights: 'Spend Analytics',
  report: 'Personal Monthly Audit',
  settings: 'System Settings',
};

const DEFAULT_PREFS = {
  notifications: { overspend: true, renewal: true, goals: true, phoneNumber: '' },
  darkMode: true,
  showTooltips: true,
  tourCompleted: false,
  hideBalance: false,
  warnedThresholds: {},
};

function readStoredJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export default function App() {
  const [pathname, setPathname] = useState(() => {
    if (typeof window === 'undefined') return '/';
    if (window.location.pathname === '/admin.html') {
      window.history.replaceState(null, '', '/admin');
      return '/admin';
    }
    return window.location.pathname;
  });

  const [user, setUser] = useState(() => readStoredJson(STORAGE_KEYS.USER, { loggedIn: false, username: '', isGuest: false }));
  const [token, setToken] = useState(() => getStoredToken());
  const [profile, setProfile] = useState(() => readStoredJson(STORAGE_KEYS.PROFILE, null));
  const [expenses, setExpenses] = useState(() => readStoredJson(STORAGE_KEYS.EXPENSES, []));
  const [subscriptions, setSubscriptions] = useState(() => readStoredJson(STORAGE_KEYS.SUBSCRIPTIONS, []));
  const [goals, setGoals] = useState(() => readStoredJson(STORAGE_KEYS.GOALS, []));
  const [preferences, setPreferences] = useState(() => readStoredJson(STORAGE_KEYS.PREFERENCES, DEFAULT_PREFS));
  const [assetTypes, setAssetTypes] = useState(DEFAULT_INVESTMENT_ASSET_TYPES);

  const [activeTab, setActiveTab] = useState('dashboard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toasts, setToasts] = useState([]);

  const showToast = useCallback((message, type = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3000);
  }, []);

  // Apply theme attribute to <html>
  useEffect(() => {
    const isDark = preferences?.darkMode !== false;
    document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  }, [preferences?.darkMode]);

  // Listen to browser back/forward for pathname switch
  useEffect(() => {
    const onPop = () => {
      if (window.location.pathname === '/admin.html') {
        window.history.replaceState(null, '', '/admin');
        setPathname('/admin');
      } else {
        setPathname(window.location.pathname);
      }
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  // Sync canonical assetTypes from backend
  useEffect(() => {
    fetchMetaConstants()
      .then((meta) => {
        if (Array.isArray(meta?.assetTypes) && meta.assetTypes.length > 0) {
          setAssetTypes(meta.assetTypes);
        }
      })
      .catch(() => {
        // Fallback to synced local constants if offline
      });
  }, []);

  // Persist local cache helper
  const persistLocal = useCallback((nextState) => {
    if (nextState.user !== undefined) localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(nextState.user));
    if (nextState.profile !== undefined && nextState.profile !== null) {
      localStorage.setItem(STORAGE_KEYS.PROFILE, JSON.stringify(nextState.profile));
    }
    if (nextState.expenses !== undefined) localStorage.setItem(STORAGE_KEYS.EXPENSES, JSON.stringify(nextState.expenses));
    if (nextState.subscriptions !== undefined) localStorage.setItem(STORAGE_KEYS.SUBSCRIPTIONS, JSON.stringify(nextState.subscriptions));
    if (nextState.goals !== undefined) localStorage.setItem(STORAGE_KEYS.GOALS, JSON.stringify(nextState.goals));
    if (nextState.preferences !== undefined) localStorage.setItem(STORAGE_KEYS.PREFERENCES, JSON.stringify(nextState.preferences));
  }, []);

  const refreshFromBackend = useCallback(async () => {
    const activeToken = getStoredToken();
    if (!user?.loggedIn || user?.isGuest || !activeToken) return;
    try {
      const data = await fetchUserData(activeToken);
      setProfile(data.profile || null);
      setExpenses(data.expenses || []);
      setSubscriptions(data.subscriptions || []);
      setGoals(data.goals || []);
      setPreferences(data.preferences || DEFAULT_PREFS);
      persistLocal({
        profile: data.profile || null,
        expenses: data.expenses || [],
        subscriptions: data.subscriptions || [],
        goals: data.goals || [],
        preferences: data.preferences || DEFAULT_PREFS,
      });
    } catch (err) {
      if (err.status === 401) {
        clearSessionStorage();
        setToken('');
        setUser({ loggedIn: false, username: '', isGuest: false });
        setProfile(null);
      }
    }
  }, [user?.loggedIn, user?.isGuest, persistLocal]);

  // Initial background sync + visibility/focus listeners + Android forceReloadDashboard
  useEffect(() => {
    if (user?.loggedIn && !user?.isGuest && token) {
      notifyLoginSuccess(token);
      refreshFromBackend();
    }
  }, [user?.loggedIn, user?.isGuest, token, refreshFromBackend]);

  useEffect(() => {
    const unregister = registerForceReloadHandler(() => {
      refreshFromBackend();
    });
    const onVis = () => {
      if (document.visibilityState === 'visible') refreshFromBackend();
    };
    const onFocus = () => refreshFromBackend();

    document.addEventListener('visibilitychange', onVis);
    window.addEventListener('focus', onFocus);
    return () => {
      unregister();
      document.removeEventListener('visibilitychange', onVis);
      window.removeEventListener('focus', onFocus);
    };
  }, [refreshFromBackend]);

  // Sync Android savings threshold whenever profile/preferences update
  useEffect(() => {
    if (profile && user?.loggedIn && !user?.isGuest) {
      const inc = profile.income || 0;
      const savPct = profile.budgetSplits?.savings ?? 20;
      const target = Math.round(inc * (savPct / 100));
      const phone = preferences?.notifications?.phoneNumber || '';
      syncSavingsThresholdToAndroid(inc, target, phone);
    }
  }, [profile, preferences?.notifications?.phoneNumber, user?.loggedIn, user?.isGuest]);

  const handleLogin = async (username, password) => {
    try {
      const res = await loginUser(username, password);
      const nextUser = { loggedIn: true, username: res.username, isGuest: false };
      setStoredToken(res.access_token);
      setToken(res.access_token);
      setUser(nextUser);
      persistLocal({ user: nextUser });
      notifyLoginSuccess(res.access_token);

      const data = await fetchUserData(res.access_token);
      setProfile(data.profile || null);
      setExpenses(data.expenses || []);
      setSubscriptions(data.subscriptions || []);
      setGoals(data.goals || []);
      setPreferences(data.preferences || DEFAULT_PREFS);
      persistLocal({
        profile: data.profile || null,
        expenses: data.expenses || [],
        subscriptions: data.subscriptions || [],
        goals: data.goals || [],
        preferences: data.preferences || DEFAULT_PREFS,
      });
      showToast(`Welcome back, ${res.username}!`, 'success');
    } catch (err) {
      showToast(err.message || 'Authentication failed', 'danger');
    }
  };

  const handleRegister = async (username, email, password) => {
    try {
      const res = await registerUser(username, email, password);
      const nextUser = { loggedIn: true, username: res.username, isGuest: false };
      setStoredToken(res.access_token);
      setToken(res.access_token);
      setUser(nextUser);
      setProfile(null);
      setExpenses([]);
      setSubscriptions([]);
      setGoals([]);
      const initPrefs = { ...DEFAULT_PREFS, darkMode: preferences?.darkMode !== false };
      setPreferences(initPrefs);
      persistLocal({ user: nextUser, expenses: [], subscriptions: [], goals: [], preferences: initPrefs });
      notifyLoginSuccess(res.access_token);
      showToast(`Welcome ${res.username}! Account created.`, 'success');
    } catch (err) {
      showToast(err.message || 'Registration failed', 'danger');
    }
  };

  const handleGuest = () => {
    const nextUser = { loggedIn: true, username: 'Guest User', isGuest: true };
    const initPrefs = { ...DEFAULT_PREFS, darkMode: preferences?.darkMode !== false };
    setStoredToken('');
    setToken('');
    setUser(nextUser);
    setProfile(null);
    setExpenses([]);
    setSubscriptions([]);
    setGoals([]);
    setPreferences(initPrefs);
    persistLocal({ user: nextUser, expenses: [], subscriptions: [], goals: [], preferences: initPrefs });
    showToast('Guest mode initialized', 'info');
  };

  const handleLogout = () => {
    notifyLogout();
    clearSessionStorage();
    setToken('');
    setUser({ loggedIn: false, username: '', isGuest: false });
    setProfile(null);
    setExpenses([]);
    setSubscriptions([]);
    setGoals([]);
    setActiveTab('dashboard');
    showToast('Signed out', 'info');
  };

  const handleCompleteOnboarding = async (newProfile) => {
    setProfile(newProfile);
    persistLocal({ profile: newProfile });
    if (!user.isGuest && token) {
      try {
        await syncUserData(token, {
          profile: newProfile,
          expenses,
          subscriptions,
          goals,
          preferences,
        });
      } catch (err) {
        showToast(err.message || 'Failed to sync profile', 'warning');
      }
    }
    showToast('MoneyWise Personal Ledger Engine launched!', 'success');
  };

  const handleToggleTheme = async () => {
    const nextPrefs = { ...preferences, darkMode: !(preferences?.darkMode !== false) };
    setPreferences(nextPrefs);
    persistLocal({ preferences: nextPrefs });
    showToast(nextPrefs.darkMode ? 'Dark theme' : 'Light theme', 'info');
    if (!user.isGuest && token) {
      try {
        await syncUserData(token, { preferences: nextPrefs });
      } catch {
        // Non-blocking
      }
    }
  };

  const handleToggleBalanceVisibility = async () => {
    const nextPrefs = { ...preferences, hideBalance: !preferences?.hideBalance };
    setPreferences(nextPrefs);
    persistLocal({ preferences: nextPrefs });
    if (!user.isGuest && token) {
      try {
        await syncUserData(token, { preferences: nextPrefs });
      } catch {
        // Non-blocking
      }
    }
  };

  // Admin route placeholder for Phase 6a (full AdminPage lands in Phase 6c)
  if (pathname === '/admin') {
    return (
      <>
        <div className="auth-card" style={{ margin: 'auto' }}>
          <div className="auth-brand">
            <div className="brand-icon">MW</div>
            <h2>Admin Console</h2>
          </div>
          <p className="auth-tagline">
            Full Admin Console (Sign-in / Access Check / Analytics) arrives in Phase 6c.
          </p>
          <a
            href="/"
            className="btn btn-secondary"
            style={{ width: '100%' }}
            onClick={(e) => {
              e.preventDefault();
              window.history.pushState(null, '', '/');
              setPathname('/');
            }}
          >
            Back to App
          </a>
        </div>
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  const todayFormatted = new Date().toLocaleDateString('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });

  const alerts = profile ? evaluateBudgetAlerts(profile, expenses, subscriptions) : [];

  if (!user?.loggedIn) {
    return (
      <>
        <AuthScreen
          onLogin={handleLogin}
          onRegister={handleRegister}
          onGuest={handleGuest}
          onShowToast={showToast}
        />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  if (!profile) {
    return (
      <>
        <OnboardingScreen
          onComplete={handleCompleteOnboarding}
          onLogout={handleLogout}
          onShowToast={showToast}
        />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  return (
    <>
      <div id="app-container" data-asset-types-count={assetTypes.length}>
        <Sidebar
          activeTab={activeTab}
          onSelectTab={(tab) => {
            setActiveTab(tab);
            setSidebarOpen(false);
          }}
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          username={user.username}
          profession={profile.profession}
          darkMode={preferences?.darkMode !== false}
          onToggleTheme={handleToggleTheme}
          onLogout={handleLogout}
        />

        <MobileHeader
          onOpenSidebar={() => setSidebarOpen(true)}
          onBellClick={() => showToast('No new notifications', 'info')}
          username={user.username}
          onOpenSettings={() => setActiveTab('settings')}
        />

        <MobileNavBar activeTab={activeTab} onSelectTab={setActiveTab} />

        <main>
          <div className="viewport-sub-header">
            <div>
              <h2 id="tab-title-text" style={{ fontSize: '1.75rem' }}>
                {TAB_TITLES[activeTab] || 'MoneyWise'}
              </h2>
              <p id="current-date-text" style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginTop: '0.2rem' }}>
                {todayFormatted}
              </p>
            </div>
          </div>

          <AlertsDeck
            alerts={alerts}
            onUncategorizedClick={() => showToast('Uncategorized Spend resolver arrives in Phase 6b.', 'info')}
          />

          {activeTab === 'dashboard' ? (
            <DashboardTab
              profile={profile}
              expenses={expenses}
              hideBalance={Boolean(preferences?.hideBalance)}
              onToggleBalanceVisibility={handleToggleBalanceVisibility}
              onRefresh={refreshFromBackend}
              onQuickAction={(kind) => {
                if (kind === 'insights') setActiveTab('insights');
                else showToast(`${kind} modal arrives in Phase 6b/6c.`, 'info');
              }}
              onViewAllTransactions={() => setActiveTab('expenses')}
            />
          ) : (
            <div className="card" style={{ padding: '2rem', textAlign: 'center' }}>
              <h3>{TAB_TITLES[activeTab]}</h3>
              <p style={{ color: 'var(--text-secondary)', marginTop: '0.5rem' }}>
                This screen is scheduled for Phase 6b/6c. Return to Dashboard to inspect live budget telemetry.
              </p>
              <button
                type="button"
                className="btn btn-primary"
                style={{ marginTop: '1rem' }}
                onClick={() => setActiveTab('dashboard')}
              >
                Back to Dashboard
              </button>
            </div>
          )}
        </main>
      </div>
      <ToastContainer toasts={toasts} />
    </>
  );
}
