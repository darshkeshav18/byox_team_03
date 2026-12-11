/**
 * Pure deterministic 50/30/20, goal, investment, subscription, and formatting math.
 * Shared between authenticated dashboard previews and offline Guest Mode (Phase 6c).
 * Validated against shared/fixtures/budget_math_fixtures.json via Vitest.
 */

import { BUDGET_WARNING_THRESHOLDS, DEFAULT_INVESTMENT_ASSET_TYPES } from './constants.js';

export function generateId() {
  return Math.random().toString(36).substring(2, 9);
}

function parseIsoDate(dateStr) {
  if (!dateStr) return null;
  const parts = String(dateStr).slice(0, 10).split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  return new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
}

function getRefUtcDate(referenceDate) {
  if (referenceDate instanceof Date) return referenceDate;
  if (typeof referenceDate === 'string') {
    const parsed = parseIsoDate(referenceDate);
    if (parsed) return parsed;
  }
  const now = new Date();
  return new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
}

function isSameMonth(dateStr, refDate) {
  const parsed = parseIsoDate(dateStr);
  if (!parsed) return false;
  return parsed.getUTCFullYear() === refDate.getUTCFullYear() && parsed.getUTCMonth() === refDate.getUTCMonth();
}

export function formatNumber(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '0';
  const num = Number(n);
  const sign = num < 0 ? '-' : '';
  const abs = Math.abs(num);

  if (abs % 1 === 0) {
    const x = abs.toString();
    let lastThree = x.substring(x.length - 3);
    const rest = x.substring(0, x.length - 3);
    if (rest !== '') lastThree = ',' + lastThree;
    return sign + rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',') + lastThree;
  }

  const rounded = abs.toFixed(2);
  const [intPart, decPart] = rounded.split('.');
  let lastThree = intPart.substring(intPart.length - 3);
  const rest = intPart.substring(0, intPart.length - 3);
  if (rest !== '') lastThree = ',' + lastThree;
  const formattedInt = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ',') + lastThree;
  return sign + formattedInt + '.' + decPart;
}

export function formatDate(dStr) {
  const parsed = parseIsoDate(dStr);
  if (!parsed) return '-';
  return parsed.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function ordinalSuffixOf(i) {
  const j = i % 10;
  const k = i % 100;
  if (j === 1 && k !== 11) return `${i}st`;
  if (j === 2 && k !== 12) return `${i}nd`;
  if (j === 3 && k !== 13) return `${i}rd`;
  return `${i}th`;
}

export function isTransferTxn(txn) {
  return Boolean(txn && (txn.kind === 'transfer' || txn.bucket === 'Transfer'));
}

export function countsAsSpend(txn, accountsById = null) {
  if (!txn || isTransferTxn(txn)) return false;
  if (txn.accountIncludeInBudget === false) return false;
  if (accountsById && txn.accountId && accountsById[txn.accountId]) {
    if (accountsById[txn.accountId].includeInBudget === false) return false;
  }
  if (txn.kind && txn.kind !== 'expense') return false;
  return txn.type !== 'credit';
}

export function signedSpendEffect(txn, accountsById = null) {
  if (!txn || isTransferTxn(txn)) return 0;
  if (txn.accountIncludeInBudget === false) return 0;
  if (accountsById && txn.accountId && accountsById[txn.accountId]) {
    if (accountsById[txn.accountId].includeInBudget === false) return 0;
  }
  const amt = Number(txn.amount || 0);
  if (txn.type === 'credit') {
    return txn.kind === 'expense' ? -amt : 0;
  }
  if (txn.kind && txn.kind !== 'expense') return 0;
  return amt;
}

export function countsAsIncome(txn, accountsById = null) {
  if (!txn || isTransferTxn(txn)) return false;
  if (txn.accountIncludeInBudget === false) return false;
  if (accountsById && txn.accountId && accountsById[txn.accountId]) {
    if (accountsById[txn.accountId].includeInBudget === false) return false;
  }
  if (txn.kind === 'expense') return false;
  return txn.type === 'credit';
}

function indexAccounts(accounts = []) {
  if (!Array.isArray(accounts) || accounts.length === 0) return null;
  const map = {};
  accounts.forEach((a) => {
    if (a && a.id) map[a.id] = a;
  });
  return map;
}

export function computeAvailableBalance(budgetRemaining, accounts = []) {
  const included = (accounts || []).filter(
    (a) =>
      a &&
      a.active !== false &&
      a.includeInBalance !== false &&
      a.accountType !== 'credit_card' &&
      a.balance !== null &&
      a.balance !== undefined,
  );
  if (included.length > 0) {
    const tracked = included.reduce((sum, a) => sum + Number(a.balance || 0), 0);
    return {
      availableBalance: Number(tracked.toFixed(2)),
      balanceSource: 'accounts',
      trackedAccountCount: included.length,
    };
  }
  return {
    availableBalance: Number(Number(budgetRemaining || 0).toFixed(2)),
    balanceSource: 'budget',
    trackedAccountCount: 0,
  };
}

export function getCurrentMonthTransactions(expenses = [], referenceDate = null) {
  const ref = getRefUtcDate(referenceDate);
  return expenses.filter((x) => isSameMonth(x.date, ref));
}

export function getCurrentMonthExpenses(expenses = [], referenceDate = null, accounts = []) {
  const acctsMap = indexAccounts(accounts);
  return getCurrentMonthTransactions(expenses, referenceDate).filter((x) => countsAsSpend(x, acctsMap));
}

export function computeMonthlySpentByCategory(expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  const spent = {};
  getCurrentMonthTransactions(expenses, ref).forEach((x) => {
    const delta = signedSpendEffect(x, acctsMap);
    if (delta === 0) return;
    const cat = x.category || 'Uncategorized';
    spent[cat] = (spent[cat] || 0) + delta;
  });
  Object.keys(spent).forEach((k) => {
    if (spent[k] <= 0) delete spent[k];
    else spent[k] = Number(spent[k].toFixed(2));
  });
  return spent;
}

export function getFoodDeliveryStats(expenses = [], referenceDate = null, accounts = []) {
  const list = getCurrentMonthExpenses(expenses, referenceDate, accounts).filter((x) => x.category === 'Food Delivery');
  const total = list.reduce((acc, x) => acc + Number(x.amount || 0), 0);
  const count = list.length;
  const avg = count > 0 ? Math.round(total / count) : 0;
  return { total, count, avg };
}

export function getMoMHistory(profile, expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  const months = [];
  for (let i = 2; i >= 0; i -= 1) {
    months.push(new Date(Date.UTC(ref.getUTCFullYear(), ref.getUTCMonth() - i, 1)));
  }
  const labels = months.map((m) =>
    m.toLocaleDateString('en-IN', { month: 'short', timeZone: 'UTC' }),
  );
  const needs = [0, 0, 0];
  const wants = [0, 0, 0];
  const savings = [0, 0, 0];

  expenses.forEach((x) => {
    const delta = signedSpendEffect(x, acctsMap);
    if (delta === 0) return;
    const expD = parseIsoDate(x.date);
    if (!expD) return;
    months.forEach((m, idx) => {
      if (expD.getUTCFullYear() === m.getUTCFullYear() && expD.getUTCMonth() === m.getUTCMonth()) {
        if (x.bucket === 'Needs') needs[idx] += delta;
        else if (x.bucket === 'Wants') wants[idx] += delta;
        else if (x.bucket === 'Savings') savings[idx] += delta;
      }
    });
  });

  for (let i = 0; i < 3; i += 1) {
    needs[i] = Math.max(0, needs[i]);
    wants[i] = Math.max(0, wants[i]);
    savings[i] = Math.max(0, savings[i]);
  }

  if (needs[0] === 0 && needs[1] === 0 && profile) {
    const inc = effectiveIncome(profile.income || 0, expenses, ref, accounts);
    needs[0] = Math.round(inc * 0.45);
    wants[0] = Math.round(inc * 0.32);
    savings[0] = Math.round(inc * 0.23);
    needs[1] = Math.round(inc * 0.48);
    wants[1] = Math.round(inc * 0.28);
    savings[1] = Math.round(inc * 0.24);
  }

  return { labels, needs, wants, savings };
}

export function getMonthlyCredits(expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  return expenses
    .filter((x) => isSameMonth(x.date, ref) && countsAsIncome(x, acctsMap))
    .reduce((acc, x) => acc + Number(x.amount || 0), 0);
}

export function effectiveIncome(baseIncome, expenses = [], referenceDate = null, accounts = []) {
  return Number(baseIncome || 0) + getMonthlyCredits(expenses, referenceDate, accounts);
}

export function normalizeSplits(needs, wants, savings, activeSlider = 'needs') {
  let n = Math.max(0, Math.min(100, parseInt(needs, 10) || 0));
  let w = Math.max(0, Math.min(100, parseInt(wants, 10) || 0));
  let s = Math.max(0, Math.min(100, parseInt(savings, 10) || 0));

  if (activeSlider === 'needs') {
    const remaining = 100 - n;
    const otherSum = w + s;
    if (otherSum === 0) {
      w = Math.round(remaining / 2);
      s = remaining - w;
    } else {
      w = Math.round(remaining * (w / otherSum));
      s = remaining - w;
    }
  } else if (activeSlider === 'wants') {
    const remaining = 100 - w;
    const otherSum = n + s;
    if (otherSum === 0) {
      n = Math.round(remaining / 2);
      s = remaining - n;
    } else {
      n = Math.round(remaining * (n / otherSum));
      s = remaining - n;
    }
  } else {
    const remaining = 100 - s;
    const otherSum = n + w;
    if (otherSum === 0) {
      n = Math.round(remaining / 2);
      w = remaining - n;
    } else {
      n = Math.round(remaining * (n / otherSum));
      w = remaining - n;
    }
  }

  n = Math.max(0, n);
  w = Math.max(0, w);
  s = Math.max(0, s);

  const total = n + w + s;
  if (total !== 100) {
    const diff = 100 - total;
    if (activeSlider === 'needs') {
      if (w + diff >= 0) w += diff;
      else s += diff;
    } else if (activeSlider === 'wants') {
      if (n + diff >= 0) n += diff;
      else s += diff;
    } else {
      if (n + diff >= 0) n += diff;
      else w += diff;
    }
  }

  return { needs: n, wants: w, savings: s };
}

export function computeMonthlySpent(expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  const spent = { Needs: 0, Wants: 0, Savings: 0 };
  getCurrentMonthTransactions(expenses, ref).forEach((x) => {
    const delta = signedSpendEffect(x, acctsMap);
    if (delta !== 0 && spent[x.bucket] !== undefined) {
      spent[x.bucket] += delta;
    }
  });
  return {
    Needs: Math.max(0, spent.Needs),
    Wants: Math.max(0, spent.Wants),
    Savings: Math.max(0, spent.Savings),
  };
}

export function computeDashboardSummary(profile, expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const baseIncome = Number(profile?.income || 0);
  const monthlyCredits = getMonthlyCredits(expenses, ref, accounts);
  const income = baseIncome + monthlyCredits;
  const splits = profile?.budgetSplits || { needs: 50, wants: 30, savings: 20 };

  const spent = computeMonthlySpent(expenses, ref, accounts);
  const totalSpent = spent.Needs + spent.Wants;
  const totalSaved = spent.Savings;
  const remaining = income - (totalSpent + totalSaved);
  const availInfo = computeAvailableBalance(remaining, accounts);

  const daysInMonth = new Date(Date.UTC(ref.getUTCFullYear(), ref.getUTCMonth() + 1, 0)).getUTCDate();
  const remainingDays = Math.max(1, daysInMonth - ref.getUTCDate() + 1);

  const buckets = {};
  ['Needs', 'Wants', 'Savings'].forEach((b) => {
    const splitPct = Number(splits[b.toLowerCase()] || 0);
    const limitAmt = income * (splitPct / 100);
    const bSpent = spent[b];
    const bRemaining = limitAmt - bSpent;
    const pctUsed = limitAmt > 0 ? Math.min(100, (bSpent / limitAmt) * 100) : 0;
    const actualSplitPct = income > 0 ? Math.round((bSpent / income) * 100) : 0;
    const dailyAllowance = b !== 'Savings' && bRemaining > 0 ? Math.round(bRemaining / remainingDays) : 0;

    buckets[b] = {
      splitPercent: splitPct,
      targetLimit: Number(limitAmt.toFixed(2)),
      spent: Number(bSpent.toFixed(2)),
      remaining: Number(bRemaining.toFixed(2)),
      percentUsed: Number(pctUsed.toFixed(2)),
      actualSplitPct,
      dailyAllowance,
      remainingDays,
    };
  });

  return {
    effectiveIncome: Number(income.toFixed(2)),
    baseIncome: Number(baseIncome.toFixed(2)),
    monthlyCredits: Number(monthlyCredits.toFixed(2)),
    totalSpent: Number(totalSpent.toFixed(2)),
    totalSaved: Number(totalSaved.toFixed(2)),
    remaining: Number(remaining.toFixed(2)),
    availableBalance: availInfo.availableBalance,
    balanceSource: availInfo.balanceSource,
    trackedAccountCount: availInfo.trackedAccountCount,
    savedPercent: income > 0 ? Math.round((totalSaved / income) * 100) : 0,
    spentPercent: income > 0 ? Math.round((totalSpent / income) * 100) : 0,
    buckets,
  };
}

export function computeGoalProgress(goal, effectiveInc, savingsSplit, expenses = [], referenceDate = null) {
  const ref = getRefUtcDate(referenceDate);
  const name = String(goal.name || '');
  const target = Number(goal.target || 0);
  const linkedPct = Number(goal.linkedSplitPercent || 0);

  const injections = expenses
    .filter((x) => x.bucket === 'Savings' && x.note && String(x.note).includes(`Goal Injection: ${name}`))
    .reduce((sum, x) => sum + Number(x.amount || 0), 0);

  const createdD = parseIsoDate(goal.createdAt) || ref;
  const diffMonths =
    (ref.getUTCFullYear() - createdD.getUTCFullYear()) * 12 + (ref.getUTCMonth() - createdD.getUTCMonth());
  const activeMonths = Math.max(1, diffMonths + 1);

  const monthlyRate = effectiveInc * (savingsSplit / 100) * (linkedPct / 100);
  const accumulated = Math.min(target, Math.round(injections + monthlyRate * activeMonths));
  const pctComplete = target > 0 ? Math.min(100, (accumulated / target) * 100) : 0;
  const remaining = Math.max(0, target - accumulated);

  let estimatedMonths = null;
  if (remaining <= 0) estimatedMonths = 0;
  else if (monthlyRate > 0) estimatedMonths = Math.ceil(remaining / monthlyRate);

  return {
    id: goal.id,
    name,
    target,
    linkedSplitPercent: linkedPct,
    createdAt: goal.createdAt,
    activeMonths,
    monthlyRate: Number(monthlyRate.toFixed(2)),
    accumulated,
    percentComplete: Math.round(pctComplete),
    estimatedMonths,
  };
}

export function computeInvestmentSummary(
  profile,
  expenses = [],
  referenceDate = null,
  assetTypes = DEFAULT_INVESTMENT_ASSET_TYPES,
  accounts = [],
) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  const income = effectiveIncome(profile?.income || 0, expenses, ref, accounts);
  const holdingsMap = new Map();
  let monthlyRate = 0;
  const allocationByType = {};
  assetTypes.forEach((t) => {
    allocationByType[t] = 0;
  });

  expenses.forEach((exp) => {
    if (!countsAsSpend(exp, acctsMap)) return;
    if (exp.bucket === 'Savings' && exp.isInvestment) {
      let type = exp.assetType || 'Others';
      if (allocationByType[type] === undefined) type = 'Others';
      const name = (exp.note || '').trim() || type;
      const amt = Number(exp.amount || 0);
      const key = `${type}_${name}`;

      if (!holdingsMap.has(key)) {
        holdingsMap.set(key, { name, type, amount: 0, lastDate: exp.date || '' });
      }
      const item = holdingsMap.get(key);
      item.amount += amt;
      if ((exp.date || '') > item.lastDate) item.lastDate = exp.date || '';

      allocationByType[type] += amt;
      if (isSameMonth(exp.date, ref)) monthlyRate += amt;
    }
  });

  const holdings = Array.from(holdingsMap.values()).sort((a, b) => b.amount - a.amount);
  const totalPortfolio = holdings.reduce((acc, h) => acc + h.amount, 0);
  const investedPercent = income > 0 ? Math.round((monthlyRate / income) * 100) : 0;

  const r = 0.12 / 12;
  const n5 = 60;
  const lumpSum5 = totalPortfolio * Math.pow(1 + r, n5);
  const sip5 = monthlyRate > 0 ? monthlyRate * ((Math.pow(1 + r, n5) - 1) / r) * (1 + r) : 0;
  const projected5Yr = Math.round(lumpSum5 + sip5);

  const principal5 = totalPortfolio + monthlyRate * n5;

  return {
    totalPortfolio,
    monthlyRate,
    investedPercent,
    projected5Yr,
    principal5,
    holdings,
    allocationByType,
  };
}

export function computeMonthlyAudit(profile, expenses = [], referenceDate = null, accounts = []) {
  const ref = getRefUtcDate(referenceDate);
  const income = effectiveIncome(profile?.income || 0, expenses, ref, accounts);
  const splits = profile?.budgetSplits || { needs: 50, wants: 30, savings: 20 };
  const spent = computeMonthlySpent(expenses, ref, accounts);

  let score = 100;
  const rows = [];
  ['Needs', 'Wants', 'Savings'].forEach((b) => {
    const targetSplit = Number(splits[b.toLowerCase()] || 0);
    const targetAmt = income * (targetSplit / 100);
    const actualAmt = spent[b];
    const actualPct = income > 0 ? Math.round((actualAmt / income) * 100) : 0;
    const variance = actualAmt - targetAmt;

    let statusText = 'On Track';
    let color = 'var(--color-success)';
    if (variance > 0) {
      statusText = `+₹${formatNumber(variance)} over`;
      color = 'var(--color-danger)';
      if (targetAmt > 0) score -= Math.round((variance / targetAmt) * 30);
    } else if (variance < 0 && b === 'Savings') {
      statusText = `-₹${formatNumber(Math.abs(variance))} short`;
      color = 'var(--color-warning)';
      if (targetAmt > 0) score -= Math.round((Math.abs(variance) / targetAmt) * 20);
    } else if (variance < 0) {
      statusText = `-₹${formatNumber(Math.abs(variance))} saved`;
      color = 'var(--color-success)';
    }

    rows.push({
      bucket: b,
      targetSplit,
      targetAmt,
      actualAmt,
      actualPct,
      variance,
      statusText,
      color,
    });
  });

  score = Math.max(0, Math.min(100, score));
  let status = 'COMPLIANT';
  let recommendation =
    'Financial allocations strictly align with the 50/30/20 guidelines. Savings rate targets are fully met.';
  if (score < 70) {
    status = 'NON-COMPLIANT';
    recommendation =
      'Severe budget overruns in operating accounts. Review fixed costs and lower discretionary spend.';
  } else if (score < 90) {
    status = 'WARNING';
    recommendation =
      'Minor slippage in lifestyle allocations. Prune subscription drains to balance savings.';
  }

  return {
    effectiveIncome: income,
    totalSpent: spent.Needs + spent.Wants,
    totalSaved: spent.Savings,
    score,
    status,
    recommendation,
    rows,
  };
}

export function computeSubscriptionsSummary(
  subscriptions = [],
  expenses = [],
  wantsBudget = 0,
  referenceDate = null,
  accounts = [],
) {
  const ref = getRefUtcDate(referenceDate);
  const acctsMap = indexAccounts(accounts);
  const merged = subscriptions.map((s) => ({ ...s, isFromExpenses: false }));
  const seen = new Set(merged.map((s) => String(s.name || '').toLowerCase()));

  expenses.forEach((x) => {
    if (!isSameMonth(x.date, ref) || !countsAsSpend(x, acctsMap)) return;
    const note = String(x.note || '');
    const isSubLike =
      Boolean(x.isRecurring) ||
      x.category === 'OTT Subscriptions' ||
      note.toLowerCase().includes('subscription');
    if (!isSubLike) return;

    let name = note || x.category || 'Subscription';
    if (name.startsWith('Subscription: ')) name = name.replace('Subscription: ', '');
    if (name.startsWith('AutoSMS: ')) name = name.replace('AutoSMS: ', '');

    if (!seen.has(name.toLowerCase())) {
      seen.add(name.toLowerCase());
      const parsed = parseIsoDate(x.date);
      merged.push({
        id: x.id,
        name,
        cost: Number(x.amount || 0),
        billingDate: parsed ? parsed.getUTCDate() : 1,
        lastUsedDate: x.date,
        isFromExpenses: true,
      });
    }
  });

  const daysInM = new Date(Date.UTC(ref.getUTCFullYear(), ref.getUTCMonth() + 1, 0)).getUTCDate();
  const day = ref.getUTCDate();

  let forgottenCount = 0;
  let monthlyDrain = 0;
  const enriched = merged.map((s) => {
    const cost = Number(s.cost || 0);
    monthlyDrain += cost;
    const lastUsed = parseIsoDate(s.lastUsedDate) || ref;
    const daysUnused = Math.abs(Math.round((ref.getTime() - lastUsed.getTime()) / (1000 * 60 * 60 * 24)));
    const isForgotten = daysUnused > 30;
    if (isForgotten) forgottenCount += 1;

    const bDay = Number(s.billingDate || 1);
    const daysUntilRenewal = bDay >= day ? bDay - day : daysInM - day + bDay;
    return { ...s, cost, isForgotten, daysUntilRenewal };
  });

  const upcoming = [...enriched].sort((a, b) => a.daysUntilRenewal - b.daysUntilRenewal);
  const nextRenewal = upcoming.length
    ? { name: upcoming[0].name, cost: upcoming[0].cost, daysLeft: upcoming[0].daysUntilRenewal }
    : null;

  return {
    subscriptions: enriched,
    monthlyDrain,
    wantsBudgetPercent: wantsBudget > 0 ? Math.round((monthlyDrain / wantsBudget) * 100) : 0,
    forgottenCount,
    nextRenewal,
    upcomingWithin3Days: upcoming
      .filter((s) => s.daysUntilRenewal <= 3)
      .map((s) => ({ name: s.name, cost: s.cost, daysLeft: s.daysUntilRenewal })),
  };
}

export function evaluateBudgetAlerts(profile, expenses = [], subscriptions = [], referenceDate = null, accounts = []) {
  if (!profile) return [];
  const ref = getRefUtcDate(referenceDate);
  const income = effectiveIncome(profile.income || 0, expenses, ref, accounts);
  const splits = profile.budgetSplits || { needs: 50, wants: 30, savings: 20 };
  const spent = computeMonthlySpent(expenses, ref, accounts);
  const isMidMonth = ref.getUTCDate() <= 15;
  const alerts = [];

  const uncatCount = expenses.filter(
    (x) => !isTransferTxn(x) && (x.bucket === 'Uncategorized' || x.category === 'Uncategorized'),
  ).length;
  if (uncatCount > 0) {
    alerts.push({
      kind: 'uncategorized',
      severity: 'warning',
      icon: 'help-circle',
      count: uncatCount,
    });
  }

  ['Needs', 'Wants'].forEach((b) => {
    const limitAmt = income * (Number(splits[b.toLowerCase()] || 0) / 100);
    if (limitAmt <= 0) return;
    const pct = (spent[b] / limitAmt) * 100;

    if (pct >= 100) {
      alerts.push({
        kind: 'threshold',
        bucket: b,
        pct: 100,
        severity: 'danger',
        icon: 'alert-octagon',
        isMidMonth,
        dayOfMonth: ref.getUTCDate(),
      });
    } else if (pct >= 95) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 95, severity: 'danger', icon: 'alert-octagon' });
    } else if (pct >= 90) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 90, severity: 'danger', icon: 'alert-octagon' });
    } else if (pct >= 80) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 80, severity: 'warning', icon: 'alert-triangle' });
    } else if (pct >= 70) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 70, severity: 'warning', icon: 'alert-triangle' });
    } else if (pct >= 50) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 50, severity: 'warning', icon: 'alert-triangle' });
    } else if (pct >= 30) {
      alerts.push({ kind: 'threshold', bucket: b, pct: 30, severity: 'info', icon: 'info' });
    }
  });

  const subsSummary = computeSubscriptionsSummary(subscriptions, expenses, 0, ref);
  subsSummary.upcomingWithin3Days.forEach((sub) => {
    alerts.push({
      kind: 'renewal',
      severity: 'info',
      icon: 'bell',
      name: sub.name,
      cost: sub.cost,
      daysLeft: sub.daysLeft,
    });
  });

  return alerts;
}

export function evaluateThresholdNotification(
  txn,
  profile,
  expenses = [],
  preferences = {},
  lastNotifiedTxnId = '',
  referenceDate = null,
  accounts = [],
) {
  const overspendEnabled = preferences?.notifications?.overspend !== false;
  if (!overspendEnabled || !profile || !txn || !countsAsSpend(txn, indexAccounts(accounts))) {
    return { updatedPreferences: preferences, notification: null, nextLastNotifiedTxnId: lastNotifiedTxnId };
  }
  if (txn.id && txn.id === lastNotifiedTxnId) {
    return { updatedPreferences: preferences, notification: null, nextLastNotifiedTxnId: lastNotifiedTxnId };
  }

  const bucket = txn.bucket;
  if (bucket !== 'Needs' && bucket !== 'Wants') {
    return { updatedPreferences: preferences, notification: null, nextLastNotifiedTxnId: lastNotifiedTxnId };
  }

  const ref = getRefUtcDate(referenceDate);
  const income = effectiveIncome(profile.income || 0, expenses, ref, accounts);
  const splits = profile.budgetSplits || { needs: 50, wants: 30, savings: 20 };
  const limitPct = bucket === 'Needs' ? splits.needs : splits.wants;
  const limitAmt = Math.round(income * (limitPct / 100));
  if (limitAmt <= 0) {
    return { updatedPreferences: preferences, notification: null, nextLastNotifiedTxnId: lastNotifiedTxnId };
  }

  const monthKey = `${ref.getUTCFullYear()}-${String(ref.getUTCMonth() + 1).padStart(2, '0')}`;
  const totalSpent = computeMonthlySpent(expenses, ref, accounts)[bucket] || 0;

  const remaining = limitAmt - totalSpent;
  const spentPct = (totalSpent / limitAmt) * 100;

  const existingWarned = preferences?.warnedThresholds || {};
  const existingMonth = existingWarned[monthKey] || {};
  const defaultMap = { 30: false, 50: false, 70: false, 80: false, 90: false, 95: false };
  const monthWarns = { ...defaultMap, ...(existingMonth[bucket] || {}) };

  let notification = null;
  let nextTxnId = lastNotifiedTxnId;

  if (spentPct >= 100) {
    const overrun = Math.abs(remaining);
    nextTxnId = txn.id || lastNotifiedTxnId;
    notification = {
      threshold: 100,
      toastType: 'danger',
      toastMessage: `Warning: ${bucket} budget limit exceeded!`,
      title: `⚠️ Budget Limit Exceeded Warning!`,
      message: `Overspent on ${bucket}! Spent ₹${formatNumber(totalSpent)} / Limit ₹${formatNumber(limitAmt)}. Exceeded by ₹${formatNumber(overrun)}. Current remaining ${bucket} balance is -₹${formatNumber(overrun)}.`,
    };
  } else {
    const checks = [
      { pct: 95, toastType: 'danger', emoji: '🚨', label: 'Critical Warning', suffix: 'Tighten your belt!' },
      { pct: 90, toastType: 'danger', emoji: '🚨', label: 'Critical Warning', suffix: 'Tighten your belt!' },
      { pct: 80, toastType: 'warning', emoji: '⚠️', label: 'Warning', suffix: 'Spend wisely!' },
      { pct: 70, toastType: 'warning', emoji: '⚠️', label: 'Warning', suffix: 'Spend wisely!' },
      { pct: 50, toastType: 'warning', emoji: '💡', label: 'MoneyWise Notification', suffix: 'Use it wisely!' },
      { pct: 30, toastType: 'info', emoji: '💡', label: 'MoneyWise Notification', suffix: 'Keep it up!' },
    ];
    for (const c of checks) {
      if (spentPct >= c.pct) {
        if (!monthWarns[String(c.pct)]) {
          monthWarns[String(c.pct)] = true;
          nextTxnId = txn.id || lastNotifiedTxnId;
          notification = {
            threshold: c.pct,
            toastType: c.toastType,
            toastMessage: `Disclaimer: You have spent ${c.pct}% of your ${bucket} budget!`,
            title: `${c.emoji} ${c.label}: ${bucket} Budget at ${c.pct}%!`,
            message: `Disclaimer: You have spent ${c.pct}% of your ${bucket} budget! Remaining balance: ₹${formatNumber(remaining)} / ₹${formatNumber(limitAmt)}. ${c.suffix}`,
          };
        }
        break;
      }
    }
  }

  const nextPreferences = {
    ...preferences,
    warnedThresholds: {
      ...existingWarned,
      [monthKey]: {
        ...existingMonth,
        [bucket]: monthWarns,
      },
    },
  };

  return { updatedPreferences: nextPreferences, notification, nextLastNotifiedTxnId: nextTxnId };
}
