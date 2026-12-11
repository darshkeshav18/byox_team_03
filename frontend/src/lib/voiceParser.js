const KEYWORD_RULES = [
  { words: ['swiggy', 'zomato', 'eatsure', 'delivery', 'takeaway'], bucket: 'Wants', category: 'Food Delivery' },
  { words: ['lunch', 'dinner', 'breakfast', 'brunch', 'cafe', 'coffee', 'tea', 'restaurant', 'dining', 'pizza', 'burger', 'snack'], bucket: 'Wants', category: 'Dining Out' },
  { words: ['groceries', 'grocery', 'vegetables', 'fruits', 'milk', 'supermarket', 'blinkit', 'zepto', 'bigbasket', 'dmart'], bucket: 'Needs', category: 'Groceries' },
  { words: ['rent', 'landlord', 'hostel', 'pg'], bucket: 'Needs', category: 'Rent' },
  { words: ['emi', 'loan', 'installment'], bucket: 'Needs', category: 'EMI' },
  { words: ['electricity', 'water', 'wifi', 'broadband', 'recharge', 'bill', 'utilities', 'gas', 'mobile'], bucket: 'Needs', category: 'Utilities' },
  { words: ['uber', 'ola', 'auto', 'rickshaw', 'metro', 'bus', 'cab', 'train', 'fuel', 'petrol', 'diesel', 'parking', 'transport'], bucket: 'Needs', category: 'Transport' },
  { words: ['medicine', 'pharmacy', 'doctor', 'hospital', 'clinic', 'medical', 'tablet', 'health'], bucket: 'Needs', category: 'Medical' },
  { words: ['netflix', 'spotify', 'hotstar', 'prime', 'subscription', 'ott', 'youtube'], bucket: 'Wants', category: 'OTT Subscriptions' },
  { words: ['movie', 'cinema', 'ticket', 'game', 'concert', 'entertainment'], bucket: 'Wants', category: 'Entertainment' },
  { words: ['amazon', 'flipkart', 'shopping', 'clothes', 'shoes', 'mall', 'myntra'], bucket: 'Wants', category: 'Shopping' },
  { words: ['mutual fund', 'mutual funds', 'sip', 'index fund'], bucket: 'Savings', category: 'Mutual Funds', isInvestment: true, assetType: 'Mutual Funds' },
  { words: ['stocks', 'shares', 'zerodha', 'equity'], bucket: 'Savings', category: 'Stocks', isInvestment: true, assetType: 'Stocks' },
  { words: ['gold'], bucket: 'Savings', category: 'Gold', isInvestment: true, assetType: 'Gold' },
  { words: ['ppf'], bucket: 'Savings', category: 'PPF', isInvestment: true, assetType: 'PPF' },
  { words: ['emergency', 'saving', 'savings'], bucket: 'Savings', category: 'Emergency Fund' },
];

const CREDIT_HINTS = /\b(received|credited|salary|bonus|refund|cashback|earned|income)\b/i;
const FILLER_PREFIX_RE = /^(?:i\s+)?(?:spent|paid|logged|add(?:ed)?|received|credited|earned|invested|put)\s+/i;
const CURRENCY_TOKEN_RE = /(?:rs\.?|inr|₹|rupees?)/gi;

export function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported() {
  return Boolean(getSpeechRecognitionCtor());
}

/**
 * Parse natural-language voice or typed expense commands such as:
 * "spent 250 on lunch", "paid ₹450 for groceries via UPI", "received 5000 salary".
 */
export function parseVoiceExpense(rawTranscript, todayStr = new Date().toISOString().split('T')[0]) {
  const cleaned = String(rawTranscript || '').replace(/\s+/g, ' ').trim();
  if (!cleaned) {
    return { ok: false, error: 'Say or enter a phrase like "spent 250 on lunch".' };
  }

  const numMatch = cleaned.match(/(?:₹|rs\.?|inr)?\s*(-?\d+(?:,\d+)*(?:\.\d{1,2})?)/i);
  if (!numMatch) {
    return { ok: false, error: 'Could not detect an amount. Try "spent 250 on lunch".' };
  }

  const numericValue = Number(numMatch[1].replace(/,/g, ''));
  if (!Number.isFinite(numericValue) || numericValue <= 0) {
    return { ok: false, error: 'Amount must be greater than zero.' };
  }

  const isCredit = CREDIT_HINTS.test(cleaned);
  let bucket = isCredit ? 'Savings' : 'Wants';
  let category = isCredit ? 'Other Income' : 'Other Wants';
  let isInvestment = false;
  let assetType = '';

  const low = cleaned.toLowerCase();
  if (!isCredit) {
    for (const rule of KEYWORD_RULES) {
      if (rule.words.some((w) => new RegExp(`\\b${w.replace(/\s+/g, '\\s+')}\\b`, 'i').test(low))) {
        bucket = rule.bucket;
        category = rule.category;
        isInvestment = Boolean(rule.isInvestment);
        assetType = rule.assetType || '';
        break;
      }
    }
  }

  let noteText = cleaned
    .replace(FILLER_PREFIX_RE, '')
    .replace(numMatch[0], ' ')
    .replace(CURRENCY_TOKEN_RE, ' ')
    .replace(/\b(?:on|for|at|to|in|from)\b/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  if (!noteText) {
    noteText = category;
  } else {
    noteText = noteText.charAt(0).toUpperCase() + noteText.slice(1);
  }

  return {
    ok: true,
    transcript: cleaned,
    expense: {
      amount: Math.round(numericValue * 100) / 100,
      type: isCredit ? 'credit' : 'debit',
      kind: isCredit ? 'income' : 'expense',
      bucket,
      category,
      date: todayStr,
      note: noteText.slice(0, 120),
      isRecurring: false,
      isInvestment,
      assetType,
    },
  };
}
