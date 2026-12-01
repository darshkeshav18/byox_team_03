/**
 * Canonical MoneyWise constants.
 * Kept in sync with backend/services/constants.py and GET /api/meta/constants.
 */

export const DEFAULT_CATEGORIES_MAPPING = {
  Needs: ['Rent', 'Groceries', 'EMI', 'Utilities', 'Transport', 'Medical', 'Other Needs'],
  Wants: ['Food Delivery', 'OTT Subscriptions', 'Shopping', 'Dining Out', 'Entertainment', 'Other Wants'],
  Savings: ['Emergency Fund', 'Mutual Funds', 'Stocks', 'Gold', 'PPF', 'Other Savings'],
};

export const DEFAULT_INVESTMENT_ASSET_TYPES = [
  'Mutual Funds',
  'Stocks',
  'Fixed Deposits',
  'Gold',
  'PPF / EPF',
  'Real Estate',
  'Cryptocurrencies',
  'Others',
];

export const BUDGET_WARNING_THRESHOLDS = [30, 50, 70, 80, 90, 95, 100];
