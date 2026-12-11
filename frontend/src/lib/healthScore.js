import {
  computeDashboardSummary,
  computeMonthlySpent,
  computeSubscriptionsSummary,
  countsAsSpend,
} from './budgetMath.js';

const FACTOR_WEIGHTS = {
  savingsRate: 0.3,
  bucketCompliance: 0.25,
  spendVolatility: 0.15,
  subscriptionBloat: 0.15,
  anomalyControl: 0.15,
};

function clamp(val, low = 0, high = 100) {
  return Math.max(low, Math.min(high, val));
}

function monthOffsetDate(ref, offset) {
  const idx = ref.getFullYear() * 12 + ref.getMonth() + offset;
  const year = Math.floor(idx / 12);
  const month = ((idx % 12) + 12) % 12;
  return new Date(year, month, 15);
}

function toUtcDay(d) {
  return new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
}

function formatIsoMonth(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

function formatShortMonthLabel(d) {
  return d.toLocaleDateString('en-US', { month: 'short', year: '2-digit' });
}

function scoreGrade(score) {
  if (score >= 80) return 'Strong';
  if (score >= 60) return 'Steady';
  if (score >= 40) return 'Fair';
  return 'Needs Attention';
}

export function scoreSingleMonth(profile, expenses = [], subscriptions = [], refDate = new Date(), accounts = []) {
  const utcRef = toUtcDay(refDate);
  const acctsMap = Object.fromEntries((accounts || []).filter(Boolean).map((a) => [a.id, a]));
  const summary = computeDashboardSummary(profile, expenses, utcRef, accounts);
  const spent = computeMonthlySpent(expenses, utcRef, accounts);
  const effIncome = Math.max(0, Number(summary.effectiveIncome || 0));
  const splits = profile?.budgetSplits || { needs: 50, wants: 30, savings: 20 };

  // 1. Savings Rate (30%)
  const targetSavingsPct = Math.max(10, Number(splits.savings ?? 20));
  const savingsScore =
    effIncome > 0
      ? clamp((((spent.Savings || 0) / effIncome) * 100 / targetSavingsPct) * 100)
      : 0;

  // 2. Bucket Compliance (25%)
  const needsBudget = Number(summary.buckets?.Needs?.targetLimit || 0);
  const wantsBudget = Number(summary.buckets?.Wants?.targetLimit || 0);
  const needsOver = needsBudget > 0 ? Math.max(0, ((spent.Needs || 0) - needsBudget) / needsBudget) : 0;
  const wantsOver = wantsBudget > 0 ? Math.max(0, ((spent.Wants || 0) - wantsBudget) / wantsBudget) : 0;
  const monthPrefix = formatIsoMonth(refDate);
  const monthDebits = expenses.filter(
    (e) => String(e.date || '').startsWith(monthPrefix) && countsAsSpend(e, acctsMap),
  );
  const uncatCount = monthDebits.filter(
    (e) => e.bucket === 'Uncategorized' || e.category === 'Uncategorized',
  ).length;
  const uncatPenalty = monthDebits.length > 0 ? Math.min(20, (uncatCount / monthDebits.length) * 30) : 0;
  const complianceScore = clamp(100 - needsOver * 90 - wantsOver * 75 - uncatPenalty);

  // 3. Spend Stability / Volatility (15%)
  const dailyTotals = {};
  monthDebits.forEach((row) => {
    if (row.bucket === 'Savings' || row.category === 'Rent' || row.category === 'EMI') return;
    const dayKey = String(row.date || '').slice(0, 10);
    dailyTotals[dayKey] = (dailyTotals[dayKey] || 0) + Number(row.amount || 0);
  });
  const dailyVals = Object.values(dailyTotals);
  let volatilityScore = 80;
  if (dailyVals.length > 1) {
    const meanVal = dailyVals.reduce((s, v) => s + v, 0) / dailyVals.length;
    if (meanVal > 0) {
      const variance = dailyVals.reduce((s, v) => s + (v - meanVal) ** 2, 0) / dailyVals.length;
      const cv = Math.sqrt(variance) / meanVal;
      volatilityScore = clamp(100 - Math.max(0, (cv - 0.35) / 1.5) * 80);
    }
  }

  // 4. Subscription Bloat (15%)
  const subSummary = computeSubscriptionsSummary(subscriptions, expenses, wantsBudget, utcRef);
  const mergedSubs = subSummary.subscriptions || [];
  const totalSubCost = Number(subSummary.monthlyDrain || 0);
  const forgottenCount = Number(subSummary.forgottenCount || 0);
  let bloatBase = 70;
  if (effIncome > 0) {
    const subPct = (totalSubCost / effIncome) * 100;
    bloatBase = 100 - Math.max(0, (subPct - 5) * 4.5);
  } else if (totalSubCost > 0) {
    bloatBase = 40;
  }
  const bloatScore = clamp(bloatBase - forgottenCount * 10);

  // 5. Outlier / Anomaly Control (15%)
  const discretionary = monthDebits
    .filter((r) => r.bucket !== 'Savings' && r.category !== 'Rent' && r.category !== 'EMI' && Number(r.amount) > 0)
    .map((r) => Number(r.amount))
    .sort((a, b) => a - b);

  let anomalyCount = 0;
  let anomalyScore = 95;
  if (discretionary.length >= 3) {
    const mid = Math.floor(discretionary.length / 2);
    const med =
      discretionary.length % 2 === 0
        ? (discretionary[mid - 1] + discretionary[mid]) / 2
        : discretionary[mid];
    const cutoff = Math.max(2.5 * med, 2000);
    anomalyCount = discretionary.filter((amt) => amt > cutoff).length;
    anomalyScore = clamp(100 - anomalyCount * 22);
  }

  const total = Math.round(
    savingsScore * FACTOR_WEIGHTS.savingsRate +
      complianceScore * FACTOR_WEIGHTS.bucketCompliance +
      volatilityScore * FACTOR_WEIGHTS.spendVolatility +
      bloatScore * FACTOR_WEIGHTS.subscriptionBloat +
      anomalyScore * FACTOR_WEIGHTS.anomalyControl,
  );
  const score = Math.round(clamp(total, 0, 100));

  const factors = [
    {
      key: 'savingsRate',
      label: 'Savings Rate',
      weight: 30,
      score: Math.round(savingsScore),
      detail: `Saving against ${Math.round(targetSavingsPct)}% goal`,
    },
    {
      key: 'bucketCompliance',
      label: 'Bucket Compliance',
      weight: 25,
      score: Math.round(complianceScore),
      detail: uncatCount ? `${uncatCount} uncategorized row(s)` : 'Needs & Wants within splits',
    },
    {
      key: 'spendVolatility',
      label: 'Spend Stability',
      weight: 15,
      score: Math.round(volatilityScore),
      detail: volatilityScore >= 70 ? 'Consistent daily spending rhythm' : 'High day-to-day swings',
    },
    {
      key: 'subscriptionBloat',
      label: 'Subscription Load',
      weight: 15,
      score: Math.round(bloatScore),
      detail: `${mergedSubs.length} recurring (${forgottenCount} unused 30d+)`,
    },
    {
      key: 'anomalyControl',
      label: 'Outlier Control',
      weight: 15,
      score: Math.round(anomalyScore),
      detail: `${anomalyCount} large spike(s) detected`,
    },
  ];

  const weakest = [...factors].sort((a, b) => a.score - b.score)[0];
  return {
    score,
    grade: scoreGrade(score),
    factors,
    weakestFactor: weakest.label,
    hasActivity: monthDebits.length > 0,
  };
}

export function computeFinancialHealthScore(
  profile,
  expenses = [],
  subscriptions = [],
  referenceDate = new Date(),
  accounts = [],
) {
  const current = scoreSingleMonth(profile, expenses, subscriptions, referenceDate, accounts);
  const trend = [];
  for (let offset = -5; offset <= 0; offset += 1) {
    const mDate = monthOffsetDate(referenceDate, offset);
    const evalDate = offset === 0 ? referenceDate : mDate;
    const res = scoreSingleMonth(profile, expenses, subscriptions, evalDate, accounts);
    trend.push({
      month: formatIsoMonth(mDate),
      label: formatShortMonthLabel(mDate),
      score: res.score,
      hasActivity: res.hasActivity,
    });
  }
  const prevActive = trend.slice(0, -1).filter((t) => t.hasActivity);
  const deltaVsPrevious = prevActive.length > 0 ? current.score - prevActive[prevActive.length - 1].score : 0;

  return {
    score: current.score,
    grade: current.grade,
    deltaVsPrevious,
    weakestFactor: current.weakestFactor,
    factors: current.factors,
    trend,
  };
}
