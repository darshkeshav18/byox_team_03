/**
 * Frontend-only AI Assistant prototype client.
 *
 * SINGLE INTEGRATION POINT: In a future release, replace the timer stub inside
 * `sendChatMessage` with a `fetch('/api/chat', ...)` call passing `{ message, history }`
 * and the user's Bearer JWT without changing `ChatTab.jsx` or `App.jsx`.
 */

export const MAX_CHAT_CHARS = 500;
export const CHAT_RESPONSE_DELAY_MS = 1000;
export const NEAR_LIMIT_THRESHOLD = 400;

export const WELCOME_GREETING =
  "Hello! How can I help you with your Financial Dashboard, budget split, or ledger records today? Let me know what you'd like to check!";

export const PLACEHOLDER_CHAT_REPLY =
  "The AI Assistant isn't available yet. This is a preview of the upcoming feature, and answers will be switched on in a future release. In the meantime, your Dashboard, Ledger and Analytics have all your numbers.";

export const SUGGESTION_CHIPS = [
  'Check my available balance',
  'How is my spending in Wants?',
];

export const VOICE_COMING_SOON_NOTE = 'Voice input is coming soon.';

export function chatConsentKey(username) {
  return `mw_chat_consent_v2:${username.toLowerCase()}`;
}

export function hasChatCapability(user, token, authorizedToken) {
  return Boolean(user?.loggedIn && !user.isGuest && token && token === authorizedToken);
}

export function redactChatText(text) {
  if (/\b(?:debited|credited)\b/i.test(text) && /\b(?:a\/c|acct|avl bal|utr)\b/i.test(text)) {
    return '[private bank message]';
  }
  return text
    .replace(/(?:account|a\/c|acct|balance|avl bal)\s*[:#]?\s*(?:INR|₹|Rs\.?|[x*]+)?\s*[\d,. -]{3,}/gi, '[private detail] ')
    .replace(/(?<!\w)\+?\d(?:[ -]?\d){7,}(?!\w)/g, '[private number]')
    .replace(/[\w.+-]+@[\w.-]+/g, '[private address]');
}

/**
 * Validate and normalize user input before sending or adding to chat history.
 * Enforces non-empty trimmed text and the hard 500-character limit.
 */
export function validateChatInput(rawText) {
  const trimmed = typeof rawText === 'string' ? rawText.trim() : '';
  if (!trimmed) {
    return { valid: false, content: '', reason: 'empty' };
  }
  if (trimmed.length > MAX_CHAT_CHARS) {
    return { valid: false, content: trimmed.slice(0, MAX_CHAT_CHARS), reason: 'too_long' };
  }
  return { valid: true, content: trimmed, reason: null };
}

/**
 * Clamp draft text input to the hard 500-character cap and report limit/counter flags.
 */
export function clampChatDraft(rawValue) {
  const str = typeof rawValue === 'string' ? rawValue : '';
  const hitLimit = str.length >= MAX_CHAT_CHARS;
  const text = hitLimit ? str.slice(0, MAX_CHAT_CHARS) : str;
  return {
    text,
    length: text.length,
    showCounter: text.length >= NEAR_LIMIT_THRESHOLD,
    hitLimit,
  };
}

/**
 * Simulate sending a chat message using `{ role, content }` shapes.
 * Zero network calls are made in this prototype.
 *
 * Future replacement:
 *   POST /api/chat with { message: normalized, history } -> returns { role: 'assistant', content }
 */
export async function sendChatMessage(message, history = [], delayMs = CHAT_RESPONSE_DELAY_MS) {
  const raw = typeof message === 'string' ? message : message?.content;
  const check = validateChatInput(raw);
  if (!check.valid) {
    throw new Error(
      check.reason === 'too_long'
        ? `Message exceeds ${MAX_CHAT_CHARS} character limit.`
        : 'Message cannot be empty.',
    );
  }

  // Keep reference to sanitized history shape for future POST /api/chat integration
  const _normalizedHistory = Array.isArray(history)
    ? history
        .filter((item) => item && typeof item.content === 'string')
        .map((item) => ({
          role: item.role === 'user' ? 'user' : 'assistant',
          content: item.content,
        }))
    : [];
  void _normalizedHistory;

  if (delayMs > 0) {
    await new Promise((resolve) => setTimeout(resolve, delayMs));
  }

  return {
    role: 'assistant',
    content: PLACEHOLDER_CHAT_REPLY,
  };
}
