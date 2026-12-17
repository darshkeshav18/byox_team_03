import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import AccountModal from './components/AccountModal.jsx';
import AccountsTab from './components/AccountsTab.jsx';
import AddIncomeModal from './components/AddIncomeModal.jsx';
import AdminPage from './components/AdminPage.jsx';
import AlertsDeck from './components/AlertsDeck.jsx';
import AuthScreen from './components/AuthScreen.jsx';
import BugReportModal from './components/BugReportModal.jsx';
import ChatTab from './components/ChatTab.jsx';
import ConfirmDialog from './components/ConfirmDialog.jsx';
import DashboardTab from './components/DashboardTab.jsx';
import ExpenseModal from './components/ExpenseModal.jsx';
import ExpensesTab from './components/ExpensesTab.jsx';
import GoalModal from './components/GoalModal.jsx';
import GoalsTab from './components/GoalsTab.jsx';
import InsightsTab from './components/InsightsTab.jsx';
import InvestmentsTab from './components/InvestmentsTab.jsx';
import LegalPage from './components/LegalPage.jsx';
import MobileHeader from './components/MobileHeader.jsx';
import MobileNavBar from './components/MobileNavBar.jsx';
import NotFoundPage from './components/NotFoundPage.jsx';
import OnboardingScreen from './components/OnboardingScreen.jsx';
import PromptDialog from './components/PromptDialog.jsx';
import ReportTab from './components/ReportTab.jsx';
import SettingsTab from './components/SettingsTab.jsx';
import Sidebar from './components/Sidebar.jsx';
import SubscriptionModal from './components/SubscriptionModal.jsx';
import SubscriptionsTab from './components/SubscriptionsTab.jsx';
import ToastContainer from './components/ToastContainer.jsx';
import { TOUR_STEPS_META } from './components/TourTooltip.jsx';
import UncategorizedModal from './components/UncategorizedModal.jsx';
import VoiceQuickAddModal from './components/VoiceQuickAddModal.jsx';
import {
  notifyLoginSuccess,
  notifyLogout,
  registerForceReloadHandler,
  syncSavingsThresholdToAndroid,
  triggerSystemNotification,
} from './bridge/androidBridge.js';
import {
  clearSessionStorage,
  confirmSuggestedTransferApi,
  createAccount,
  deactivateAccountApi,
  deleteAccountApi,
  dismissSuggestedTransferApi,
  fetchMetaConstants,
  fetchUserData,
  flipTransactionKindApi,
  mergeAccountsApi,
  requestChat,
  requestChatCategoryAction,
  requestChatIndexBatch,
  updateAccount,
  updateChatConsent,
  getStoredToken,
  loginUser,
  registerUser,
  setStoredToken,
  STORAGE_KEYS,
  syncUserData,
} from './lib/api.js';
import {
  evaluateBudgetAlerts,
  evaluateThresholdNotification,
  formatNumber,
  generateId,
} from './lib/budgetMath.js';
import { chatConsentKey, hasChatCapability, redactChatText, sendChatMessage, WELCOME_GREETING } from './lib/chatClient.js';
import { DEFAULT_INVESTMENT_ASSET_TYPES } from './lib/constants.js';
import { canSyncLedger, ledgerChanges, ledgerRows } from './lib/ledgerSync.js';
import { startChatIndexCatchUp } from './lib/chatIndex.js';

const TAB_TITLES = {
  dashboard: 'Financial Dashboard',
  expenses: 'Expenses Ledger',
  accounts: 'Accounts & Cards',
  subscriptions: 'Recurring Subscriptions',
  goals: 'Savings Objectives',
  investments: 'Asset Portfolio',
  insights: 'Spend Analytics',
  report: 'Personal Monthly Audit',
  chat: 'AI Assistant',
  settings: 'System Settings',
};

const DEFAULT_PREFS = {
  notifications: { overspend: true, renewal: true, goals: true, phoneNumber: '' },
  darkMode: false,
  showTooltips: false,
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
  const [accounts, setAccounts] = useState(() => readStoredJson(STORAGE_KEYS.ACCOUNTS, []));
  const [selectedAccountId, setSelectedAccountId] = useState('all');
  const [subscriptions, setSubscriptions] = useState(() => readStoredJson(STORAGE_KEYS.SUBSCRIPTIONS, []));
  const [goals, setGoals] = useState(() => readStoredJson(STORAGE_KEYS.GOALS, []));
  const [preferences, setPreferences] = useState(() => readStoredJson(STORAGE_KEYS.PREFERENCES, DEFAULT_PREFS));
  const [assetTypes, setAssetTypes] = useState(DEFAULT_INVESTMENT_ASSET_TYPES);

  const [activeTab, setActiveTab] = useState('dashboard');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [toasts, setToasts] = useState([]);

  // Modals state
  const [expenseModalState, setExpenseModalState] = useState({ open: false, item: null });
  const [accountModalState, setAccountModalState] = useState({ open: false, item: null });
  const [subModalState, setSubModalState] = useState({ open: false, item: null });
  const [goalModalState, setGoalModalState] = useState({ open: false, item: null });
  const [addIncomeOpen, setAddIncomeOpen] = useState(false);
  const [uncatOpen, setUncatOpen] = useState(false);
  const [voiceModalOpen, setVoiceModalOpen] = useState(false);
  const [bugModalOpen, setBugModalOpen] = useState(false);
  const [initialSyncPending, setInitialSyncPending] = useState(
    () => Boolean(user?.loggedIn && !user?.isGuest && token && !profile),
  );
  const [confirmState, setConfirmState] = useState(null);
  const confirmResolveRef = useRef(null);
  const [promptState, setPromptState] = useState(null);
  const promptResolveRef = useRef(null);
  const [tourStep, setTourStep] = useState(null);
  const tourBootstrappedRef = useRef(false);
  const [chatMessages, setChatMessages] = useState([]);
  const [chatTyping, setChatTyping] = useState(false);
  const [chatAccessToken, setChatAccessToken] = useState(null);
  const [chatConsentReceipt, setChatConsentReceipt] = useState(null);
  const [chatTextMode, setChatTextMode] = useState('');
  const [chatFreeRouting, setChatFreeRouting] = useState(false);
  const [chatFailure, setChatFailure] = useState(null);
  const chatSendingRef = useRef(false);
  const chatEpochRef = useRef(0);

  const lastNotifiedTxnIdRef = useRef(
    typeof window !== 'undefined' ? localStorage.getItem('mw_last_notified_txn_id') || '' : '',
  );

  const showToast = useCallback((message, type = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3000);
  }, []);

  const askConfirm = useCallback((title, message, confirmLabel = 'Delete') => {
    return new Promise((resolve) => {
      confirmResolveRef.current = resolve;
      setConfirmState({ title, message, confirmLabel });
    });
  }, []);

  const handleConfirmResolve = (confirmed) => {
    setConfirmState(null);
    if (confirmResolveRef.current) {
      confirmResolveRef.current(Boolean(confirmed));
      confirmResolveRef.current = null;
    }
  };

  const askPrompt = useCallback((title, label) => {
    return new Promise((resolve) => {
      promptResolveRef.current = resolve;
      setPromptState({ title, label });
    });
  }, []);

  const handlePromptResolve = (val) => {
    setPromptState(null);
    if (promptResolveRef.current) {
      promptResolveRef.current(val);
      promptResolveRef.current = null;
    }
  };

  useEffect(() => {
    const isDark = preferences?.darkMode === true;
    document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  }, [preferences?.darkMode]);

  // Keep mobile keyboard visibility synchronized so fixed bottom nav never covers active inputs
  useEffect(() => {
    if (typeof window === 'undefined' || typeof document === 'undefined') return undefined;
    let baseHeight = window.visualViewport ? window.visualViewport.height : window.innerHeight;
    let blurTimer = null;

    const isTextEditable = (el) => {
      if (!el || !el.tagName) return false;
      const tag = el.tagName.toUpperCase();
      if (tag === 'TEXTAREA') return true;
      if (tag !== 'INPUT') return false;
      const inputType = (el.getAttribute('type') || 'text').toLowerCase();
      return !['checkbox', 'radio', 'range', 'button', 'submit', 'reset', 'file', 'color', 'hidden'].includes(inputType);
    };

    const syncKeyboardState = () => {
      const isNarrow = window.innerWidth <= 768;
      const vvHeight = window.visualViewport ? window.visualViewport.height : window.innerHeight;
      if (vvHeight > baseHeight) baseHeight = vvHeight;
      const viewportShrunk = (baseHeight - vvHeight) > 120;
      const inputFocused = isTextEditable(document.activeElement);
      const open = Boolean(isNarrow && (inputFocused || viewportShrunk));
      document.body.classList.toggle('keyboard-open', open);
      if (vvHeight > 0) {
        document.documentElement.style.setProperty('--vv-height', `${Math.round(vvHeight)}px`);
      }
    };

    const scheduleSync = () => {
      if (blurTimer) window.clearTimeout(blurTimer);
      blurTimer = window.setTimeout(syncKeyboardState, 60);
    };

    syncKeyboardState();
    document.addEventListener('focusin', syncKeyboardState);
    document.addEventListener('focusout', scheduleSync);
    window.addEventListener('resize', scheduleSync);
    window.visualViewport?.addEventListener('resize', syncKeyboardState);
    return () => {
      if (blurTimer) window.clearTimeout(blurTimer);
      document.removeEventListener('focusin', syncKeyboardState);
      document.removeEventListener('focusout', scheduleSync);
      window.removeEventListener('resize', scheduleSync);
      window.visualViewport?.removeEventListener('resize', syncKeyboardState);
      document.body.classList.remove('keyboard-open');
    };
  }, []);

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

  useEffect(() => {
    if (!user?.loggedIn || user?.isGuest) return;
    fetchMetaConstants()
      .then((meta) => {
        if (Array.isArray(meta?.assetTypes) && meta.assetTypes.length > 0) {
          setAssetTypes(meta.assetTypes);
        }
      })
      .catch(() => {
        // Fallback to local constants
      });
  }, [user?.loggedIn, user?.isGuest]);

  // Keep body tour classes synchronized with user preferences and active tour state
  useEffect(() => {
    const showTooltips = preferences?.showTooltips === true;
    document.body.classList.toggle('show-tour-tooltips', showTooltips);
    document.body.classList.toggle('tour-active', tourStep !== null);
  }, [preferences?.showTooltips, tourStep]);

  // Tour only opens when explicitly requested by user in Settings (never auto-loops after onboarding)
  useEffect(() => {
    if (!user?.loggedIn || !profile || pathname === '/admin') {
      tourBootstrappedRef.current = false;
      setTourStep(null);
      return;
    }
    const showTooltips = preferences?.showTooltips === true;
    const tourCompleted = preferences?.tourCompleted === true;
    if (!showTooltips || tourCompleted) {
      setTourStep(null);
    }
  }, [user?.loggedIn, profile, pathname, preferences?.showTooltips, preferences?.tourCompleted]);

  const persistLocal = useCallback((nextState) => {
    if (nextState.user !== undefined) localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(nextState.user));
    if (nextState.profile !== undefined && nextState.profile !== null) {
      localStorage.setItem(STORAGE_KEYS.PROFILE, JSON.stringify(nextState.profile));
    }
    if (nextState.expenses !== undefined) localStorage.setItem(STORAGE_KEYS.EXPENSES, JSON.stringify(nextState.expenses));
    if (nextState.accounts !== undefined) localStorage.setItem(STORAGE_KEYS.ACCOUNTS, JSON.stringify(nextState.accounts));
    if (nextState.subscriptions !== undefined) {
      localStorage.setItem(STORAGE_KEYS.SUBSCRIPTIONS, JSON.stringify(nextState.subscriptions));
    }
    if (nextState.goals !== undefined) localStorage.setItem(STORAGE_KEYS.GOALS, JSON.stringify(nextState.goals));
    if (nextState.preferences !== undefined) {
      localStorage.setItem(STORAGE_KEYS.PREFERENCES, JSON.stringify(nextState.preferences));
    }
  }, []);

  const savingFinanceRef = useRef(false);
  const financeSaveGeneration = useRef(0);
  const commitFinanceData = useCallback(
    async ({ nextProfile, nextExpenses, nextSubscriptions, nextGoals, nextPreferences, addedTxn = null }) => {
      const resolvedProfile = nextProfile !== undefined ? nextProfile : profile;
      let resolvedExpenses = nextExpenses !== undefined ? nextExpenses : expenses;
      const resolvedSubs = nextSubscriptions !== undefined ? nextSubscriptions : subscriptions;
      const resolvedGoals = nextGoals !== undefined ? nextGoals : goals;
      let resolvedPrefs = nextPreferences !== undefined ? nextPreferences : preferences;

      let thresholdResult;
      if (addedTxn && resolvedProfile) {
        const res = evaluateThresholdNotification(
          addedTxn,
          resolvedProfile,
          resolvedExpenses,
          resolvedPrefs,
          lastNotifiedTxnIdRef.current,
        );
        resolvedPrefs = res.updatedPreferences;
        thresholdResult = res;
      }

      if (canSyncLedger(user, token)) {
        if (savingFinanceRef.current) {
          showToast('A save is already in progress. Please try again in a moment.', 'warning');
          return false;
        }
        savingFinanceRef.current = true;
        financeSaveGeneration.current += 1;
        try {
          const payload = {
            ...(nextProfile !== undefined && { profile: resolvedProfile }),
            ...(nextExpenses !== undefined && { ledgerChanges: ledgerChanges(expenses, resolvedExpenses) }),
            ...(nextSubscriptions !== undefined && { subscriptions: resolvedSubs }),
            ...(nextGoals !== undefined && { goals: resolvedGoals }),
            ...((nextPreferences !== undefined || addedTxn) && { preferences: resolvedPrefs }),
          };
          const result = await syncUserData(token, payload);
          if (getStoredToken() !== token) return false;
          if (result.expenses) resolvedExpenses = ledgerRows(result.expenses);
        } catch (err) {
          if (err.status === 409 && getStoredToken() === token) {
            try {
              const data = await fetchUserData(token);
              if (getStoredToken() === token) {
                const currentRows = ledgerRows(data.expenses);
                setExpenses(currentRows);
                persistLocal({ expenses: currentRows });
              }
            } catch {
              // Keep the last confirmed ledger and ask the user to refresh.
            }
          }
          showToast(err.message || 'Failed to sync changes with server', 'warning');
          return false;
        } finally {
          savingFinanceRef.current = false;
        }
      }

      if (thresholdResult) {
        const { nextLastNotifiedTxnId, notification } = thresholdResult;
        lastNotifiedTxnIdRef.current = nextLastNotifiedTxnId;
        if (nextLastNotifiedTxnId) localStorage.setItem('mw_last_notified_txn_id', nextLastNotifiedTxnId);
        if (notification) {
          showToast(notification.toastMessage, notification.toastType);
          triggerSystemNotification(notification.title, notification.message);
        }
      }

      if (nextProfile !== undefined) setProfile(resolvedProfile);
      if (nextExpenses !== undefined) setExpenses(resolvedExpenses);
      if (nextSubscriptions !== undefined) setSubscriptions(resolvedSubs);
      if (nextGoals !== undefined) setGoals(resolvedGoals);
      setPreferences(resolvedPrefs);

      persistLocal({
        profile: resolvedProfile,
        expenses: resolvedExpenses,
        subscriptions: resolvedSubs,
        goals: resolvedGoals,
        preferences: resolvedPrefs,
      });

      return true;
    },
    [profile, expenses, subscriptions, goals, preferences, persistLocal, user, token, showToast],
  );

  const refreshFromBackend = useCallback(async () => {
    const activeToken = getStoredToken();
    if (!user?.loggedIn || user?.isGuest || !activeToken || savingFinanceRef.current) return;
    const generation = financeSaveGeneration.current;
    try {
      const data = await fetchUserData(activeToken);
      if (generation !== financeSaveGeneration.current || activeToken !== getStoredToken()) return;
      setChatAccessToken(data.capabilities?.chat === true ? activeToken : null);
      setChatConsentReceipt(data.capabilities?.chatConsentReceipt || null);
      setChatTextMode(data.capabilities?.chatTextMode || '');
      setChatFreeRouting(data.capabilities?.chatFreeRouting === true);
      setProfile(data.profile || null);
      setExpenses(ledgerRows(data.expenses));
      setAccounts(data.accounts || []);
      setSubscriptions(data.subscriptions || []);
      setGoals(data.goals || []);
      setPreferences(data.preferences || DEFAULT_PREFS);
      persistLocal({
        profile: data.profile || null,
        expenses: ledgerRows(data.expenses),
        accounts: data.accounts || [],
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
    } finally {
      setInitialSyncPending(false);
    }
  }, [user?.loggedIn, user?.isGuest, persistLocal]);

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
      if (getStoredToken() !== res.access_token) return;
      setChatAccessToken(data.capabilities?.chat === true ? res.access_token : null);
      setChatConsentReceipt(data.capabilities?.chatConsentReceipt || null);
      setChatTextMode(data.capabilities?.chatTextMode || '');
      setChatFreeRouting(data.capabilities?.chatFreeRouting === true);
      setProfile(data.profile || null);
      setExpenses(ledgerRows(data.expenses));
      setAccounts(data.accounts || []);
      setSubscriptions(data.subscriptions || []);
      setGoals(data.goals || []);
      setPreferences(data.preferences || DEFAULT_PREFS);
      persistLocal({
        profile: data.profile || null,
        expenses: ledgerRows(data.expenses),
        accounts: data.accounts || [],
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
      setAccounts([]);
      setSelectedAccountId('all');
      setSubscriptions([]);
      setGoals([]);
      const initPrefs = { ...DEFAULT_PREFS, darkMode: preferences?.darkMode === true };
      setPreferences(initPrefs);
      persistLocal({ user: nextUser, expenses: [], accounts: [], subscriptions: [], goals: [], preferences: initPrefs });
      notifyLoginSuccess(res.access_token);
      showToast(`Welcome ${res.username}! Account created.`, 'success');
    } catch (err) {
      showToast(err.message || 'Registration failed', 'danger');
    }
  };

  const handleGuest = () => {
    const nextUser = { loggedIn: true, username: 'Guest User', isGuest: true };
    const initPrefs = { ...DEFAULT_PREFS, darkMode: preferences?.darkMode === true };
    setStoredToken('');
    setToken('');
    setUser(nextUser);
    setProfile(null);
    setExpenses([]);
    setAccounts([]);
    setSelectedAccountId('all');
    setSubscriptions([]);
    setGoals([]);
    setPreferences(initPrefs);
    persistLocal({ user: nextUser, expenses: [], accounts: [], subscriptions: [], goals: [], preferences: initPrefs });
    showToast('Guest mode initialized', 'info');
  };

  const handleLogout = async () => {
    const confirmed = await askConfirm(
      'Confirm Logout',
      'Are you sure you want to log out? Local session variables will be cleared.',
      'Logout',
    );
    if (!confirmed) return;

    notifyLogout();
    clearSessionStorage();
    chatEpochRef.current += 1;
    setChatMessages([]);
    setChatTyping(false);
    setToken('');
    setUser({ loggedIn: false, username: '', isGuest: false });
    setProfile(null);
    setExpenses([]);
    setAccounts([]);
    setSelectedAccountId('all');
    setSubscriptions([]);
    setGoals([]);
    setActiveTab('dashboard');
    showToast('Signed out', 'info');
  };

  const handleCompleteOnboarding = async (newProfile) => {
    await commitFinanceData({ nextProfile: newProfile });
    showToast('MoneyWise Personal Ledger Engine launched!', 'success');
  };

  const handleToggleTheme = async () => {
    const nextPrefs = { ...preferences, darkMode: !(preferences?.darkMode === true) };
    showToast(nextPrefs.darkMode ? 'Dark theme' : 'Light theme', 'info');
    await commitFinanceData({ nextPreferences: nextPrefs });
  };

  const handleToggleBalanceVisibility = async () => {
    const nextPrefs = { ...preferences, hideBalance: !preferences?.hideBalance };
    await commitFinanceData({ nextPreferences: nextPrefs });
  };

  // Phase 6b CRUD handlers
  const handleAddIncome = async (amt) => {
    const creditTxn = {
      id: generateId(),
      amount: amt,
      type: 'credit',
      bucket: 'Savings',
      category: 'Other Income',
      date: new Date().toISOString().split('T')[0],
      note: 'Manual Income Injection',
      isRecurring: false,
      isInvestment: false,
      assetType: '',
    };
    setAddIncomeOpen(false);
    if (!await commitFinanceData({ nextExpenses: [...expenses, creditTxn] })) return;
    showToast(`₹${formatNumber(amt)} added to Available Balance`, 'success');
  };

  const handleSaveExpense = async (payload) => {
    let nextExpenses;
    let savedTxn;
    if (payload.id) {
      const original = expenseModalState.item;
      const current = expenses.find((row) => row.id === payload.id);
      if (!user?.isGuest && (!current || current.rowVersion !== original?.rowVersion)) {
        showToast('Your ledger has changed. Please refresh and try again.', 'warning');
        setExpenseModalState({ open: false, item: null });
        return false;
      }
      savedTxn = { ...payload };
      nextExpenses = expenses.map((x) => (x.id === payload.id ? { ...x, ...savedTxn } : x));
    } else {
      savedTxn = { ...payload, id: generateId() };
      nextExpenses = [...expenses, savedTxn];
    }
    setExpenseModalState({ open: false, item: null });
    if (!await commitFinanceData({ nextExpenses, addedTxn: savedTxn })) return false;
    showToast(payload.id ? 'Transaction updated successfully' : 'Transaction logged successfully', 'success');
    return true;
  };

  const handleDeleteExpense = async (id) => {
    const confirmed = await askConfirm(
      'Delete Transaction',
      'Are you sure you want to delete this transaction permanently?',
    );
    if (!confirmed) return;
    const nextExpenses = expenses.filter((x) => x.id !== id);
    if (!await commitFinanceData({ nextExpenses })) return;
    showToast('Transaction removed', 'warning');
  };

  const handleSaveAccount = async (payload) => {
    if (canSyncLedger(user, token)) {
      try {
        if (payload.id) {
          await updateAccount(token, payload.id, payload);
          showToast('Account updated', 'success');
        } else {
          await createAccount(token, payload);
          showToast('Account added', 'success');
        }
        setAccountModalState({ open: false, item: null });
        await refreshFromBackend();
      } catch (err) {
        showToast(err.message || 'Could not save account', 'danger');
      }
      return;
    }

    const nowStr = new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
    let nextAccounts;
    if (payload.id) {
      nextAccounts = accounts.map((a) =>
        a.id === payload.id
          ? {
              ...a,
              ...payload,
              balance: payload.clearBalance ? null : payload.balance,
              balanceAsOf: payload.clearBalance ? null : payload.balance !== null ? nowStr : a.balanceAsOf,
              needsSetup: false,
            }
          : a,
      );
    } else {
      nextAccounts = [
        ...accounts,
        {
          ...payload,
          id: `acct-${generateId()}`,
          balanceAsOf: payload.balance !== null ? nowStr : null,
          active: true,
          needsSetup: false,
          transactionCount: 0,
          currentMonthSpend: 0,
        },
      ];
    }
    setAccounts(nextAccounts);
    persistLocal({ accounts: nextAccounts });
    setAccountModalState({ open: false, item: null });
    showToast(payload.id ? 'Account updated' : 'Account added', 'success');
  };

  const handleUpdateAccountInline = async (accountId, patch) => {
    if (canSyncLedger(user, token)) {
      try {
        await updateAccount(token, accountId, patch);
        await refreshFromBackend();
      } catch (err) {
        showToast(err.message || 'Failed to update account', 'warning');
      }
      return;
    }
    const nextAccounts = accounts.map((a) => (a.id === accountId ? { ...a, ...patch } : a));
    setAccounts(nextAccounts);
    persistLocal({ accounts: nextAccounts });
  };

  const handleMergeAccounts = async (targetId, sourceAccountId) => {
    const confirmed = await askConfirm(
      'Merge Accounts',
      'Move all transactions from the selected duplicate into this account and deactivate the duplicate?',
      'Merge',
    );
    if (!confirmed) return;
    if (canSyncLedger(user, token)) {
      try {
        await mergeAccountsApi(token, targetId, sourceAccountId);
        await refreshFromBackend();
        showToast('Duplicate account merged cleanly', 'success');
      } catch (err) {
        showToast(err.message || 'Failed to merge accounts', 'danger');
      }
      return;
    }
    const target = accounts.find((a) => a.id === targetId);
    const nextExpenses = expenses.map((x) =>
      x.accountId === sourceAccountId
        ? { ...x, accountId: targetId, accountLabel: target?.nickname || x.accountLabel }
        : x,
    );
    const nextAccounts = accounts.map((a) => (a.id === sourceAccountId ? { ...a, active: false } : a));
    setAccounts(nextAccounts);
    await commitFinanceData({ nextExpenses });
    persistLocal({ accounts: nextAccounts });
    showToast('Duplicate account merged cleanly', 'success');
  };

  const handleDeactivateAccount = async (accountId) => {
    if (canSyncLedger(user, token)) {
      try {
        await deactivateAccountApi(token, accountId);
        if (selectedAccountId === accountId) setSelectedAccountId('all');
        await refreshFromBackend();
        showToast('Account deactivated', 'info');
      } catch (err) {
        showToast(err.message || 'Could not deactivate account', 'danger');
      }
      return;
    }
    const nextAccounts = accounts.map((a) => (a.id === accountId ? { ...a, active: false } : a));
    if (selectedAccountId === accountId) setSelectedAccountId('all');
    setAccounts(nextAccounts);
    persistLocal({ accounts: nextAccounts });
  };

  const handleDeleteAccount = async (acct) => {
    const accountId = typeof acct === 'string' ? acct : acct?.id;
    const nickname = typeof acct === 'string' ? 'this account' : acct?.nickname || 'this account';
    if (!accountId) return;
    const confirmed = await askConfirm(
      'Delete Bank Account',
      `Permanently remove "${nickname}"? Existing ledger transactions will remain preserved.`,
      'Delete Account',
    );
    if (!confirmed) return;

    if (canSyncLedger(user, token)) {
      try {
        await deleteAccountApi(token, accountId);
        if (selectedAccountId === accountId) setSelectedAccountId('all');
        await refreshFromBackend();
        showToast(`${nickname} deleted`, 'info');
      } catch (err) {
        showToast(err.message || 'Could not delete account', 'danger');
      }
      return;
    }

    const nextAccounts = accounts.filter((a) => a.id !== accountId);
    const nextExpenses = expenses.map((e) => (e.accountId === accountId ? { ...e, accountId: undefined, accountLabel: undefined } : e));
    if (selectedAccountId === accountId) setSelectedAccountId('all');
    setAccounts(nextAccounts);
    await commitFinanceData({ nextExpenses });
    persistLocal({ accounts: nextAccounts });
    showToast(`${nickname} deleted`, 'info');
  };

  const handleFlipTransactionKind = async (exp) => {
    const currentlyTransfer = exp.kind === 'transfer' || exp.bucket === 'Transfer';
    const nextKind = currentlyTransfer ? (exp.type === 'credit' ? 'income' : 'expense') : 'transfer';
    if (canSyncLedger(user, token)) {
      try {
        await flipTransactionKindApi(token, exp.ledgerId, {
          rowVersion: exp.rowVersion,
          kind: nextKind,
        });
        await refreshFromBackend();
        showToast(
          nextKind === 'transfer' ? 'Marked as Transfer (excluded from spend)' : 'Restored to Spend/Income',
          'success',
        );
      } catch (err) {
        showToast(err.message || 'Please refresh and try again', 'warning');
        await refreshFromBackend();
      }
      return;
    }
    const nextExpenses = expenses.map((x) => {
      if (x.id !== exp.id) return x;
      if (nextKind === 'transfer') {
        return { ...x, kind: 'transfer', bucket: 'Transfer', category: 'Credit Card Payment', transferPairId: null };
      }
      return {
        ...x,
        kind: nextKind,
        bucket: nextKind === 'income' ? 'Savings' : 'Wants',
        category: nextKind === 'income' ? 'Other Income' : 'Other Wants',
        transferPairId: null,
      };
    });
    await commitFinanceData({ nextExpenses });
  };

  const handleConfirmSuggestedTransfer = async (suggestedPairId) => {
    if (canSyncLedger(user, token)) {
      try {
        await confirmSuggestedTransferApi(token, suggestedPairId);
        await refreshFromBackend();
        showToast('Own-account transfer confirmed and excluded from spend', 'success');
      } catch (err) {
        showToast(err.message || 'Failed to confirm transfer', 'warning');
      }
    }
  };

  const handleDismissSuggestedTransfer = async (suggestedPairId) => {
    if (canSyncLedger(user, token)) {
      try {
        await dismissSuggestedTransferApi(token, suggestedPairId);
        await refreshFromBackend();
      } catch (err) {
        showToast(err.message || 'Failed to dismiss suggestion', 'warning');
      }
    }
  };

  const handleApplySuggestedCategory = async (id, bucket, category) => {
    const nextExpenses = expenses.map((x) => (x.id === id ? { ...x, bucket, category } : x));
    if (!await commitFinanceData({ nextExpenses })) return;
    showToast(`Categorized as ${category}`, 'success');
  };

  const handleSaveSubscription = async (payload) => {
    const currentMonthYear = new Date().toISOString().substring(0, 7);
    const paddedDay = String(payload.billingDate).padStart(2, '0');
    let nextSubs = [...subscriptions];
    let nextExpenses = [...expenses];

    if (payload.id) {
      const existing = nextSubs.find((s) => s.id === payload.id);
      const oldName = existing?.name;
      nextSubs = nextSubs.map((s) => (s.id === payload.id ? { ...s, ...payload } : s));
      if (oldName) {
        nextExpenses = nextExpenses.map((x) => {
          if (x.isRecurring && x.note === `Subscription: ${oldName}`) {
            const monthPart = (x.date || currentMonthYear).substring(0, 7);
            return {
              ...x,
              amount: payload.cost,
              note: `Subscription: ${payload.name}`,
              date: `${monthPart}-${paddedDay}`,
            };
          }
          return x;
        });
      }
    } else {
      nextSubs.push({ ...payload, id: generateId() });
      nextExpenses.push({
        id: generateId(),
        amount: payload.cost,
        bucket: 'Wants',
        category: 'OTT Subscriptions',
        date: `${currentMonthYear}-${paddedDay}`,
        note: `Subscription: ${payload.name}`,
        type: 'debit',
        isRecurring: true,
        isInvestment: false,
        assetType: '',
      });
    }

    setSubModalState({ open: false, item: null });
    if (!await commitFinanceData({ nextSubscriptions: nextSubs, nextExpenses })) return;
    showToast(`${payload.name} subscription ${payload.id ? 'updated' : 'linked'}`, 'success');
    return true;
  };

  const handleDeleteSubscription = async (id) => {
    const confirmed = await askConfirm(
      'Delete Subscription',
      'Are you sure you want to stop tracking this subscription?',
    );
    if (!confirmed) return;
    const nextSubs = subscriptions.filter((s) => s.id !== id);
    if (!await commitFinanceData({ nextSubscriptions: nextSubs })) return;
    showToast('Subscription removed', 'warning');
  };

  const handleDeleteLedgerExpenseFromSub = async (id) => {
    const confirmed = await askConfirm(
      'Delete Expense',
      'Are you sure you want to delete this auto-tracked ledger expense?',
    );
    if (!confirmed) return;
    const nextExpenses = expenses.filter((x) => x.id !== id);
    if (!await commitFinanceData({ nextExpenses })) return;
    showToast('Ledger subscription deleted', 'success');
  };

  const handleLogSubActivity = async (id, isFromExpenses) => {
    const todayStr = new Date().toISOString().split('T')[0];
    if (isFromExpenses) {
      const target = expenses.find((x) => x.id === id);
      if (!target) return;
      const nextExpenses = expenses.map((x) => (x.id === id ? { ...x, date: todayStr } : x));
      if (!await commitFinanceData({ nextExpenses })) return;
      showToast(`Access logged for ${target.note || target.category} (Ledger)`, 'success');
    } else {
      const target = subscriptions.find((s) => s.id === id);
      if (!target) return;
      const nextSubs = subscriptions.map((s) => (s.id === id ? { ...s, lastUsedDate: todayStr } : s));
      await commitFinanceData({ nextSubscriptions: nextSubs });
      showToast(`Access logged for ${target.name}`, 'success');
    }
  };

  const handleSaveGoal = async (payload) => {
    const otherGoals = payload.id ? goals.filter((g) => g.id !== payload.id) : goals;
    const activeSplits = otherGoals.reduce((acc, g) => acc + Number(g.linkedSplitPercent || 0), 0);
    if (activeSplits + payload.linkedSplitPercent > 100) {
      showToast(`Capacity overflow. Remaining: ${100 - activeSplits}%`, 'danger');
      return;
    }

    let nextGoals = [...goals];
    let nextExpenses = [...expenses];

    if (payload.id) {
      const existing = nextGoals.find((g) => g.id === payload.id);
      const oldName = existing?.name;
      nextGoals = nextGoals.map((g) => (g.id === payload.id ? { ...g, ...payload } : g));
      if (oldName) {
        nextExpenses = nextExpenses.map((x) => {
          if (x.bucket === 'Savings' && x.note && x.note.includes(`Goal Injection: ${oldName}`)) {
            return { ...x, note: x.note.replace(`Goal Injection: ${oldName}`, `Goal Injection: ${payload.name}`) };
          }
          return x;
        });
      }
    } else {
      nextGoals.push({
        ...payload,
        id: generateId(),
        createdAt: new Date().toISOString().split('T')[0],
      });
    }

    setGoalModalState({ open: false, item: null });
    if (!await commitFinanceData({ nextGoals, nextExpenses })) return;
    showToast(`Savings target "${payload.name}" ${payload.id ? 'updated' : 'created'}`, 'success');
    return true;
  };

  const handleDeleteGoal = async (id) => {
    const confirmed = await askConfirm(
      'Delete Savings Target',
      'Are you sure you want to delete this savings goal?',
    );
    if (!confirmed) return;
    const nextGoals = goals.filter((g) => g.id !== id);
    if (!await commitFinanceData({ nextGoals })) return;
    showToast('Goal removed', 'warning');
  };

  const handleAddGoalContribution = async (id) => {
    const goal = goals.find((g) => g.id === id);
    if (!goal) return;
    const amt = await askPrompt('Add Extra Saving', `Enter extra savings amount for "${goal.name}" (₹):`);
    if (!amt || Number.isNaN(amt) || amt <= 0) return;

    const newTxn = {
      id: generateId(),
      amount: amt,
      bucket: 'Savings',
      category: 'Emergency Fund',
      date: new Date().toISOString().split('T')[0],
      note: `Goal Injection: ${goal.name}`,
      type: 'debit',
      isRecurring: false,
      isInvestment: false,
      assetType: '',
    };
    if (!await commitFinanceData({ nextExpenses: [...expenses, newTxn] })) return;
    showToast(`Contribution of ₹${formatNumber(amt)} saved`, 'success');
  };

  const handleAddInvestment = async ({ name, assetType, amount, date, isRecurring }) => {
    const newTxn = {
      id: generateId(),
      amount,
      bucket: 'Savings',
      category: assetType,
      date,
      note: name,
      type: 'debit',
      isRecurring,
      isInvestment: true,
      assetType,
    };
    if (!await commitFinanceData({ nextExpenses: [...expenses, newTxn], addedTxn: newTxn })) return;
    showToast(`Logged ₹${formatNumber(amount)} under "${name}" successfully!`, 'success');
  };

  const handleDeleteAssetHolding = async (type, name) => {
    const confirmed = await askConfirm(
      'Sell Asset Holding',
      `Liquidate and sell holdings for "${name}" (${type})? This will delete all underlying transactions.`,
      'Sell',
    );
    if (!confirmed) return;
    const nextExpenses = expenses.filter(
      (x) =>
        !(
          x.bucket === 'Savings' &&
          x.isInvestment &&
          (x.assetType || 'Others') === type &&
          ((x.note || '').trim() || x.assetType || 'Others') === name
        ),
    );
    if (!await commitFinanceData({ nextExpenses })) return;
    showToast('Asset holdings sold & removed', 'warning');
  };

  const uncategorizedList = useMemo(
    () => expenses.filter((x) => x.bucket === 'Uncategorized' || x.category === 'Uncategorized'),
    [expenses],
  );

  const handleResolveUncategorized = async (bucket) => {
    const targetItem = uncategorizedList[0];
    if (!targetItem) {
      setUncatOpen(false);
      return;
    }

    const mappedCategory =
      bucket === 'Needs' ? 'Other Needs' : bucket === 'Wants' ? 'Other Wants' : 'Other Savings';

    const resolvedItem = { ...targetItem, bucket, category: mappedCategory };
    const nextExpenses = expenses.map((x) => (x.id === targetItem.id ? resolvedItem : x));
    const remainingCount = nextExpenses.filter(
      (x) => x.bucket === 'Uncategorized' || x.category === 'Uncategorized',
    ).length;

    if (!await commitFinanceData({ nextExpenses, addedTxn: resolvedItem })) return;
    if (remainingCount === 0) setUncatOpen(false);
    showToast(`Transaction categorized as ${bucket}`, 'success');
  };

  const canChat = hasChatCapability(user, token, chatAccessToken);
  const consentKey = chatConsentKey(user?.username || '');
  const chatConsent = Boolean(canChat && chatConsentReceipt && localStorage.getItem(consentKey) === chatConsentReceipt);

  useEffect(() => {
    if (!chatFreeRouting || !chatConsent) return undefined;
    return startChatIndexCatchUp((signal) => requestChatIndexBatch(token, chatConsentReceipt, signal));
  }, [chatFreeRouting, chatConsent, token, chatConsentReceipt]);

  const handleChatConsent = async (accepted) => {
    try {
      const result = await updateChatConsent(token, accepted, chatTextMode);
      if (getStoredToken() !== token) return;
      if (accepted) {
        localStorage.setItem(consentKey, result.receipt);
        setChatConsentReceipt(result.receipt);
      } else {
        localStorage.removeItem(consentKey);
        setChatConsentReceipt(null);
        chatEpochRef.current += 1;
        setChatMessages([]);
        setChatTyping(false);
        setChatFailure(null);
      }
    } catch (error) {
      showToast(error.message || 'Could not update your AI consent. Please try again.', 'warning');
    }
  };

  const handleChatCategoryAction = async (item, operation) => {
    if (!canChat || !chatConsent || chatSendingRef.current) return;
    const pending = chatMessages.at(-1)?.edit;
    if (!pending?.items.some((candidate) => candidate.actionId === item.actionId)) return;
    chatSendingRef.current = true;
    const epoch = chatEpochRef.current;
    setChatTyping(true);
    setChatFailure(null);
    try {
      const result = await requestChatCategoryAction(token, chatConsentReceipt, item, operation);
      if (chatEpochRef.current !== epoch || getStoredToken() !== token) return;
      setChatMessages((previous) => [...previous, {
        role: 'assistant', content: result.reply, edit: result.edit, editReference: result.editReference, editLocal: true,
        executionTrace: result.executionTrace,
      }]);
      if (result.editApplied) await refreshFromBackend();
    } catch (error) {
      if (chatEpochRef.current !== epoch || getStoredToken() !== token) return;
      if (error.status === 401) {
        handleLogout();
      } else if ([403, 404, 409].includes(error.status)) {
        setChatMessages((previous) => [...previous, {
          role: 'assistant', content: error.message, editLocal: true,
        }]);
      } else {
        setChatFailure({ error: error.status === 429 ? error.message : 'Could not verify the change. Try the same action again.' });
      }
    } finally {
      chatSendingRef.current = false;
      if (chatEpochRef.current === epoch) setChatTyping(false);
    }
  };

  const renderChatCreation = (action, finish) => {
    const save = (handler) => async (values) => {
      if (canChat && chatConsent && await handler(values)) finish('Saved.');
    };
    const props = { inline: true, isOpen: true, onClose: () => finish('Canceled.') };
    if (action.type === 'create_transaction') {
      return <ExpenseModal {...props} editingExpense={action.draft} accounts={accounts}
        assetTypes={assetTypes} onSave={save(handleSaveExpense)} />;
    }
    if (action.type === 'create_goal') {
      return <GoalModal {...props} editingGoal={action.draft} onSave={save(handleSaveGoal)} />;
    }
    return <SubscriptionModal {...props} editingSub={action.draft} onSave={save(handleSaveSubscription)} />;
  };

  const handleChatAppAction = (action) => {
    if (!canChat || !chatConsent) return;
    if (action.type === 'delete_transaction') {
      const row = expenses.find((item) => item.id === action.id);
      if (row && row.rowVersion === action.rowVersion) handleDeleteExpense(row.id);
      else showToast('The transaction changed. Ask for a fresh preview.', 'warning');
    } else if (action.type === 'delete_goal' && goals.some((item) => item.id === action.id)) {
      handleDeleteGoal(action.id);
    } else if (action.type === 'delete_subscription' && subscriptions.some((item) => item.id === action.id)) {
      handleDeleteSubscription(action.id);
    }
  };

  const handleSendChatMessage = async (trimmedText) => {
    if (chatSendingRef.current || (canChat && !chatConsent)) return;
    if (canChat && !/[\p{L}\p{N}]/u.test(trimmedText)) {
      setChatFailure({ error: 'What would you like to know about your MoneyWise finances?' });
      return;
    }
    if (!canChat && !trimmedText) return;
    if (canChat && navigator.onLine === false) {
      setChatFailure({ error: 'You’re offline. Reconnect to send your message.', text: trimmedText });
      return;
    }
    chatSendingRef.current = true;
    setChatFailure(null);
    const epoch = chatEpochRef.current;
    const baseHistory =
      chatMessages.length === 0
        ? [{ role: 'assistant', content: WELCOME_GREETING }, { role: 'user', content: trimmedText }]
        : [...chatMessages, { role: 'user', content: trimmedText }];

    setChatMessages(baseHistory);
    setChatTyping(true);
    try {
      let reply;
      if (canChat) {
        const last = chatMessages.at(-1);
        const previousEdit = last?.edit?.kind === 'preview' ? last.edit.items[0].actionId : undefined;
        const conversation = chatMessages.filter((message) =>
          !message.editLocal && !message.toolsUsed?.includes('sql')).slice(-6).map(({ role, content }) => ({
          role, content: redactChatText(content).slice(0, 600),
        }));
        const result = await requestChat(token, redactChatText(trimmedText).slice(0, 500), conversation,
          chatConsentReceipt, { previousEdit, editContext: last?.editContext, editReference: last?.editReference });
        reply = { role: 'assistant', content: result.reply, toolsUsed: result.toolsUsed, sqlProvider: result.sqlProvider,
          executionTrace: result.executionTrace, chatAction: result.chatAction, goalCard: result.goalCard,
          edit: result.edit, editContext: result.editContext, editReference: result.editReference,
          transactions: result.transactions,
          editLocal: result.editLocal, editApplied: result.editApplied };
      } else {
        reply = await sendChatMessage(trimmedText, baseHistory);
      }
      if (chatEpochRef.current !== epoch || (canChat && getStoredToken() !== token)) return;
      setChatMessages((prev) => [
        ...prev.map((message, index) => index === prev.length - 1 && reply.editLocal
          ? { ...message, editLocal: true }
          : message),
        reply,
      ]);
      if (reply.editApplied) await refreshFromBackend();
    } catch (error) {
      if (chatEpochRef.current !== epoch || getStoredToken() !== token) return;
      if (error.status === 401) {
        handleLogout();
      } else if (error.status === 403) {
        setChatConsentReceipt(null);
        localStorage.removeItem(consentKey);
        setChatMessages([]);
        await refreshFromBackend();
      } else {
        setChatMessages(chatMessages);
        const message = error.status && error.status !== 503
          ? error.message
          : 'The assistant couldn’t reply. Please try again.';
        setChatFailure({ error: message, text: trimmedText });
      }
    } finally {
      chatSendingRef.current = false;
      if (chatEpochRef.current === epoch) {
        setChatTyping(false);
      }
    }
  };

  const handleGuestChatSignIn = () => {
    clearSessionStorage();
    chatEpochRef.current += 1;
    setChatMessages([]);
    setChatTyping(false);
    setToken('');
    setUser({ loggedIn: false, username: '', isGuest: false });
    setProfile(null);
    setExpenses([]);
    setSubscriptions([]);
    setGoals([]);
    setActiveTab('dashboard');
  };

  // Phase 6c Tour & Settings handlers
  const handleSelectTab = (tabId) => {
    setActiveTab(tabId);
    setSidebarOpen(false);
    if (tourStep !== null && preferences?.showTooltips === true && preferences?.tourCompleted !== true) {
      const tabToStep = {
        dashboard: tourStep === 2 ? 2 : 1,
        expenses: 3,
        subscriptions: 4,
        goals: 5,
        investments: 6,
        insights: 7,
        report: 8,
        settings: 9,
      };
      if (tabToStep[tabId]) setTourStep(tabToStep[tabId]);
    }
  };

  const handleDismissTourStep = async (step, skip = false) => {
    if (!skip && step >= 1 && step < 9) {
      const nextStep = step + 1;
      const nextTab = TOUR_STEPS_META[nextStep]?.tab;
      if (nextTab && nextTab !== activeTab) setActiveTab(nextTab);
      setTourStep(nextStep);
    } else {
      setTourStep(null);
      if (!skip) setActiveTab('dashboard');
      await commitFinanceData({ nextPreferences: { ...preferences, showTooltips: false, tourCompleted: true } });
      showToast(skip ? 'Walkthrough skipped. You can replay it anytime in Settings.' : 'Onboarding walkthrough completed!', skip ? 'info' : 'success');
    }
  };

  const handleSaveSettingsSplits = async (newIncome, newSplits) => {
    const updatedProfile = { ...profile, income: newIncome, budgetSplits: newSplits };
    await commitFinanceData({ nextProfile: updatedProfile });
    showToast('Personal budget limits re-allocated', 'success');
  };

  const handleSaveNotificationPrefs = async (nextNotifs) => {
    const nextPrefs = { ...preferences, notifications: nextNotifs };
    await commitFinanceData({ nextPreferences: nextPrefs });
    showToast('Alert preferences saved', 'success');
  };

  const handleToggleSmsConsent = async (checked) => {
    const updatedProfile = { ...profile, smsConsent: checked };
    await commitFinanceData({ nextProfile: updatedProfile });
    showToast(
      checked ? 'Auto SMS transaction scanning enabled' : 'SMS permission scanning disabled',
      checked ? 'info' : 'warning',
    );
  };

  const handleToggleTooltips = async (enabled) => {
    if (enabled) {
      const nextPrefs = { ...preferences, showTooltips: true, tourCompleted: false };
      tourBootstrappedRef.current = true;
      await commitFinanceData({ nextPreferences: nextPrefs });
      setActiveTab('dashboard');
      setTourStep(1);
      showToast('Walkthrough tooltips enabled. Starting demo tour!', 'info');
    } else {
      const nextPrefs = { ...preferences, showTooltips: false, tourCompleted: true };
      setTourStep(null);
      await commitFinanceData({ nextPreferences: nextPrefs });
      showToast('Walkthrough tooltips disabled', 'info');
    }
  };

  const handleResetAllData = async () => {
    const confirmed = await askConfirm(
      'Reset Database',
      'CAUTION: This will permanently delete ALL registration data and history. Proceed?',
      'Clear All Data',
    );
    if (!confirmed) return;

    if (!user?.isGuest && token) {
      try {
        await syncUserData(token, {
          profile: null,
          ledgerChanges: ledgerChanges(expenses, []),
          subscriptions: [],
          goals: [],
          preferences: DEFAULT_PREFS,
        });
      } catch (err) {
        showToast(err.message || 'Could not clear data. Please refresh and try again.', 'warning');
        await refreshFromBackend();
        return;
      }
    }

    notifyLogout();
    clearSessionStorage();
    localStorage.removeItem('mw_last_notified_txn_id');
    chatEpochRef.current += 1;
    setChatMessages([]);
    setChatTyping(false);
    setToken('');
    setUser({ loggedIn: false, username: '', isGuest: false });
    setProfile(null);
    setExpenses([]);
    setAccounts([]);
    setSelectedAccountId('all');
    setSubscriptions([]);
    setGoals([]);
    setPreferences(DEFAULT_PREFS);
    setTourStep(null);
    setActiveTab('dashboard');
    showToast('All local ledger data cleared', 'warning');
  };

  const navigate = (nextPath) => {
    window.history.pushState(null, '', nextPath);
    setPathname(nextPath);
  };

  if (pathname === '/privacy' || pathname === '/privacy.html') {
    return (
      <>
        <LegalPage type="privacy" onBack={() => navigate('/')} />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  if (pathname === '/terms' || pathname === '/terms.html') {
    return (
      <>
        <LegalPage type="terms" onBack={() => navigate('/')} />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  if (pathname === '/admin') {
    return (
      <>
        <AdminPage
          token={token}
          user={user}
          onTokenChange={setToken}
          onUserChange={setUser}
          onBackToApp={() => navigate('/')}
          onShowToast={showToast}
        />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  if (pathname !== '/' && pathname !== '/index.html') {
    return (
      <>
        <NotFoundPage pathname={pathname} onGoHome={() => navigate('/')} />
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

  const alerts = profile ? evaluateBudgetAlerts(profile, expenses, subscriptions, null, accounts) : [];

  if (!user?.loggedIn) {
    return (
      <>
        <AuthScreen
          onLogin={handleLogin}
          onRegister={handleRegister}
          onGuest={handleGuest}
          onShowToast={showToast}
          onNavigate={navigate}
        />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  if (initialSyncPending && !profile) {
    return (
      <div className="legal-page-shell">
        <div className="card status-page-card" id="app-loading-state">
          <div className="pull-to-refresh-spinner" style={{ width: '28px', height: '28px', margin: '0 auto' }} />
          <h3>Loading your workspace...</h3>
          <p>Syncing your accounts, ledger records, and financial health score.</p>
        </div>
      </div>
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
        <ConfirmDialog dialog={confirmState} onResolve={handleConfirmResolve} />
        <ToastContainer toasts={toasts} />
      </>
    );
  }

  return (
    <>
      <div id="app-container" data-asset-types-count={assetTypes.length}>
        <Sidebar
          activeTab={activeTab}
          onSelectTab={handleSelectTab}
          isOpen={sidebarOpen}
          onClose={() => setSidebarOpen(false)}
          username={user.username}
          profession={profile.profession}
          darkMode={preferences?.darkMode === true}
          onToggleTheme={handleToggleTheme}
          onLogout={handleLogout}
          onOpenBugReport={() => setBugModalOpen(true)}
          onNavigate={navigate}
        />

        <MobileHeader
          onOpenSidebar={() => setSidebarOpen(true)}
          onBellClick={() => showToast('No new notifications', 'info')}
          username={user.username}
          onOpenSettings={() => handleSelectTab('settings')}
        />

        <MobileNavBar activeTab={activeTab} onSelectTab={handleSelectTab} />

        <main className={activeTab === 'chat' ? 'chat-mode-main' : ''}>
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

          {activeTab !== 'chat' && (
            <AlertsDeck
              alerts={alerts}
              onUncategorizedClick={() => {
                if (uncategorizedList.length > 0) setUncatOpen(true);
              }}
            />
          )}

          {activeTab === 'dashboard' && (
            <DashboardTab
              profile={profile}
              expenses={expenses}
              accounts={accounts}
              subscriptions={subscriptions}
              selectedAccountId={selectedAccountId}
              onSelectAccount={setSelectedAccountId}
              onConfigureAccount={(acct) => setAccountModalState({ open: true, item: acct })}
              onDismissNewAccount={(acctId) => handleUpdateAccountInline(acctId, { needsSetup: false })}
              onNavigateAccounts={() => handleSelectTab('accounts')}
              hideBalance={Boolean(preferences?.hideBalance)}
              onToggleBalanceVisibility={handleToggleBalanceVisibility}
              onRefresh={refreshFromBackend}
              onQuickAction={(kind) => {
                if (kind === 'insights') handleSelectTab('insights');
                else if (kind === 'income') setAddIncomeOpen(true);
                else if (kind === 'expense') setExpenseModalState({ open: true, item: null });
                else if (kind === 'voice') setVoiceModalOpen(true);
                else if (kind === 'subscription') setSubModalState({ open: true, item: null });
                else if (kind === 'goal') setGoalModalState({ open: true, item: null });
              }}
              onViewAllTransactions={() => handleSelectTab('expenses')}
              onOpenBugReport={() => setBugModalOpen(true)}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'expenses' && (
            <ExpensesTab
              expenses={expenses}
              accounts={accounts}
              selectedAccountId={selectedAccountId}
              onSelectAccount={setSelectedAccountId}
              onFlipTransactionKind={handleFlipTransactionKind}
              onConfirmSuggestedTransfer={handleConfirmSuggestedTransfer}
              onDismissSuggestedTransfer={handleDismissSuggestedTransfer}
              onOpenExpenseModal={(item) => setExpenseModalState({ open: true, item })}
              onOpenVoiceModal={() => setVoiceModalOpen(true)}
              onDeleteExpense={handleDeleteExpense}
              onApplySuggestedCategory={handleApplySuggestedCategory}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'accounts' && (
            <AccountsTab
              accounts={accounts}
              onOpenAccountModal={(acct) => setAccountModalState({ open: true, item: acct })}
              onUpdateAccount={handleUpdateAccountInline}
              onMergeAccounts={handleMergeAccounts}
              onDeactivateAccount={handleDeactivateAccount}
              onDeleteAccount={handleDeleteAccount}
              onFilterLedgerByAccount={(acctId) => {
                setSelectedAccountId(acctId);
                handleSelectTab('expenses');
              }}
            />
          )}

          {activeTab === 'subscriptions' && (
            <SubscriptionsTab
              profile={profile}
              subscriptions={subscriptions}
              expenses={expenses}
              accounts={accounts}
              onOpenAddSubModal={() => setSubModalState({ open: true, item: null })}
              onOpenEditSubModal={(item) => setSubModalState({ open: true, item })}
              onDeleteSub={handleDeleteSubscription}
              onEditLedgerExpense={(id) => {
                const exp = expenses.find((x) => x.id === id);
                handleSelectTab('expenses');
                if (exp) setExpenseModalState({ open: true, item: exp });
              }}
              onDeleteLedgerExpense={handleDeleteLedgerExpenseFromSub}
              onLogSubActivity={handleLogSubActivity}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'goals' && (
            <GoalsTab
              profile={profile}
              goals={goals}
              expenses={expenses}
              accounts={accounts}
              onOpenAddGoalModal={() => setGoalModalState({ open: true, item: null })}
              onOpenEditGoalModal={(item) => setGoalModalState({ open: true, item })}
              onDeleteGoal={handleDeleteGoal}
              onAddGoalContribution={handleAddGoalContribution}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'investments' && (
            <InvestmentsTab
              profile={profile}
              expenses={expenses}
              accounts={accounts}
              assetTypes={assetTypes}
              darkMode={preferences?.darkMode === true}
              onAddInvestment={handleAddInvestment}
              onDeleteAssetHolding={handleDeleteAssetHolding}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'insights' && (
            <InsightsTab
              profile={profile}
              expenses={expenses}
              accounts={accounts}
              subscriptions={subscriptions}
              darkMode={preferences?.darkMode === true}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'report' && (
            <ReportTab
              profile={profile}
              expenses={expenses}
              accounts={accounts}
              user={user}
              token={token}
              onShowToast={showToast}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
            />
          )}

          {activeTab === 'chat' && (
            <ChatTab
              isGuest={Boolean(user?.isGuest)}
              canChat={canChat}
              chatConsent={chatConsent}
              chatFreeRouting={chatFreeRouting}
              chatTextMode={chatTextMode}
              chatFailure={chatFailure}
              onChatConsent={handleChatConsent}
              messages={chatMessages}
              isTyping={chatTyping}
              onSendMessage={handleSendChatMessage}
              onCategoryAction={handleChatCategoryAction}
              onVoiceQuickAdd={() => setVoiceModalOpen(true)}
              onChatAppAction={handleChatAppAction}
              renderChatCreation={renderChatCreation}
              onSignInClick={handleGuestChatSignIn}
            />
          )}

          {activeTab === 'settings' && (
            <SettingsTab
              profile={profile}
              preferences={preferences}
              activeTourStep={tourStep}
              onDismissTourStep={handleDismissTourStep}
              onSaveSplits={handleSaveSettingsSplits}
              onSavePreferences={handleSaveNotificationPrefs}
              onToggleSmsConsent={handleToggleSmsConsent}
              onToggleTooltips={handleToggleTooltips}
              onResetAllData={handleResetAllData}
              onShowToast={showToast}
            />
          )}
        </main>
      </div>

      <AddIncomeModal
        isOpen={addIncomeOpen}
        onClose={() => setAddIncomeOpen(false)}
        onSubmit={handleAddIncome}
      />

      <ExpenseModal
        isOpen={expenseModalState.open}
        editingExpense={expenseModalState.item}
        assetTypes={assetTypes}
        accounts={accounts}
        onClose={() => setExpenseModalState({ open: false, item: null })}
        onSave={handleSaveExpense}
      />

      <AccountModal
        isOpen={accountModalState.open}
        editingAccount={accountModalState.item}
        onClose={() => setAccountModalState({ open: false, item: null })}
        onSave={handleSaveAccount}
      />

      <SubscriptionModal
        isOpen={subModalState.open}
        editingSub={subModalState.item}
        onClose={() => setSubModalState({ open: false, item: null })}
        onSave={handleSaveSubscription}
      />

      <GoalModal
        isOpen={goalModalState.open}
        editingGoal={goalModalState.item}
        onClose={() => setGoalModalState({ open: false, item: null })}
        onSave={handleSaveGoal}
      />

      <UncategorizedModal
        isOpen={uncatOpen}
        item={uncategorizedList[0] || null}
        onClose={() => setUncatOpen(false)}
        onResolveBucket={handleResolveUncategorized}
      />

      <VoiceQuickAddModal
        isOpen={voiceModalOpen}
        accounts={accounts}
        onClose={() => setVoiceModalOpen(false)}
        onSaveExpense={handleSaveExpense}
        onShowToast={showToast}
      />

      <BugReportModal
        isOpen={bugModalOpen}
        onClose={() => setBugModalOpen(false)}
        pagePath={`/${activeTab}`}
        onShowToast={showToast}
      />

      <ConfirmDialog dialog={confirmState} onResolve={handleConfirmResolve} />
      <PromptDialog dialog={promptState} onResolve={handlePromptResolve} />
      <ToastContainer toasts={toasts} />
    </>
  );
}
