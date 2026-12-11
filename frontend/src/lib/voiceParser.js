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
const FILLER_PREFIX_RE = /^(?:i\s+)?(?:spent|paid|logged|add(?:ed)?|received|credited|earned|invested|put|buy|bought)\s+/i;
const CURRENCY_TOKEN_RE = /(?:rs\.?|inr|₹|rupees?)/gi;

const WORD_NUM_UNITS = {
  zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9,
  ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16,
  seventeen: 17, eighteen: 18, nineteen: 19,
  twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90,
};
const WORD_NUM_SCALES = { hundred: 100, thousand: 1000, lakh: 100000, lacs: 100000 };

function localIsoDate(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function shiftIsoDate(isoStr, offsetDays) {
  const parts = String(isoStr || '').slice(0, 10).split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return localIsoDate(offsetDays);
  const d = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + offsetDays));
  return d.toISOString().slice(0, 10);
}

function wordsToAmount(text) {
  const tokens = String(text || '')
    .toLowerCase()
    .replace(/-/g, ' ')
    .split(/\s+/)
    .filter(Boolean);

  let bestMatch = null;
  let i = 0;
  while (i < tokens.length) {
    const t = tokens[i].replace(/[^a-z]/g, '');
    if (WORD_NUM_UNITS[t] !== undefined || WORD_NUM_SCALES[t] !== undefined) {
      let total = 0;
      let current = 0;
      let matchedTokens = [];
      let j = i;
      while (j < tokens.length) {
        const w = tokens[j].replace(/[^a-z]/g, '');
        if (w === 'and' && matchedTokens.length > 0) {
          matchedTokens.push(tokens[j]);
          j += 1;
          continue;
        }
        if (WORD_NUM_UNITS[w] !== undefined) {
          current += WORD_NUM_UNITS[w];
          matchedTokens.push(tokens[j]);
          j += 1;
        } else if (WORD_NUM_SCALES[w] !== undefined) {
          const scale = WORD_NUM_SCALES[w];
          current = (current || 1) * scale;
          if (scale >= 1000) {
            total += current;
            current = 0;
          }
          matchedTokens.push(tokens[j]);
          j += 1;
        } else {
          break;
        }
      }
      const value = total + current;
      if (value > 0) {
        bestMatch = { value, phrase: matchedTokens.join(' ') };
        break;
      }
      i = j;
    } else {
      i += 1;
    }
  }
  return bestMatch;
}

export function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported() {
  return Boolean(getSpeechRecognitionCtor());
}

/**
 * Parse natural-language voice or typed expense commands such as:
 * "spent 250 on lunch", "spent two hundred fifty on coffee yesterday",
 * "paid ₹450 for groceries via UPI", "received 5000 salary".
 */
export function parseVoiceExpense(rawTranscript, todayStr = localIsoDate(0)) {
  const cleaned = String(rawTranscript || '').replace(/\s+/g, ' ').trim();
  if (!cleaned) {
    return { ok: false, error: 'Say or enter a phrase like "spent 250 on lunch".' };
  }

  let amount = null;
  let matchedAmountToken = '';

  const numMatch = cleaned.match(/(?:₹|rs\.?|inr)?\s*(-?\d+(?:,\d+)*(?:\.\d{1,2})?)/i);
  if (numMatch) {
    amount = Number(numMatch[1].replace(/,/g, ''));
    matchedAmountToken = numMatch[0];
  } else {
    const wordAmount = wordsToAmount(cleaned);
    if (wordAmount) {
      amount = wordAmount.value;
      matchedAmountToken = wordAmount.phrase;
    }
  }

  if (amount === null || !Number.isFinite(amount)) {
    return { ok: false, error: 'Could not detect an amount. Try "spent 250 on lunch".' };
  }

  if (amount <= 0) {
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

  const resolvedDate = /\byesterday\b/i.test(low) ? shiftIsoDate(todayStr, -1) : todayStr;

  let noteText = cleaned
    .replace(FILLER_PREFIX_RE, '')
    .replace(new RegExp(matchedAmountToken.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'), ' ')
    .replace(CURRENCY_TOKEN_RE, ' ')
    .replace(/\b(?:yesterday|today)\b/gi, ' ')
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
      amount: Math.round(amount * 100) / 100,
      type: isCredit ? 'credit' : 'debit',
      kind: isCredit ? 'income' : 'expense',
      bucket,
      category,
      date: resolvedDate,
      note: noteText.slice(0, 120),
      isRecurring: false,
      isInvestment,
      assetType,
    },
  };
}
