import { describe, it, expect, vi, afterEach } from 'vitest';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  MAX_CHAT_CHARS,
  NEAR_LIMIT_THRESHOLD,
  PLACEHOLDER_CHAT_REPLY,
  SUGGESTION_CHIPS,
  WELCOME_GREETING,
  clampChatDraft,
  sendChatMessage,
  validateChatInput,
} from '../chatClient.js';
import ChatTab, { GoalProgressCard } from '../../components/ChatTab.jsx';

describe('AI Assistant prototype client (chatClient)', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('rejects empty or whitespace-only messages in validation and sendChatMessage', async () => {
    expect(validateChatInput('')).toEqual({ valid: false, content: '', reason: 'empty' });
    expect(validateChatInput('   \n\t  ')).toEqual({ valid: false, content: '', reason: 'empty' });

    await expect(sendChatMessage('', [], 0)).rejects.toThrow();
    await expect(sendChatMessage('    ', [], 0)).rejects.toThrow();
  });

  it('enforces the 500-character limit and exposes counter threshold metadata', async () => {
    expect(MAX_CHAT_CHARS).toBe(500);

    const shortDraft = clampChatDraft('Check balance');
    expect(shortDraft).toEqual({
      text: 'Check balance',
      length: 13,
      showCounter: false,
      hitLimit: false,
    });

    const nearDraft = clampChatDraft('a'.repeat(NEAR_LIMIT_THRESHOLD));
    expect(nearDraft.showCounter).toBe(true);
    expect(nearDraft.hitLimit).toBe(false);

    const overDraft = clampChatDraft('x'.repeat(550));
    expect(overDraft.length).toBe(500);
    expect(overDraft.text).toHaveLength(500);
    expect(overDraft.showCounter).toBe(true);
    expect(overDraft.hitLimit).toBe(true);

    expect(validateChatInput('x'.repeat(501))).toEqual({
      valid: false,
      content: 'x'.repeat(500),
      reason: 'too_long',
    });
    await expect(sendChatMessage('x'.repeat(501), [], 0)).rejects.toThrow();
  });

  it('supports sending suggestion chip prompts cleanly', async () => {
    expect(SUGGESTION_CHIPS).toEqual([
      'Check my available balance',
      'How is my spending in Wants?',
    ]);

    const reply = await sendChatMessage(SUGGESTION_CHIPS[0], [], 0);
    expect(reply).toEqual({
      role: 'assistant',
      content: PLACEHOLDER_CHAT_REPLY,
    });
  });

  it('always returns the constant placeholder reply as { role, content }', async () => {
    const history = [
      { role: 'assistant', content: WELCOME_GREETING },
      { role: 'user', content: 'What did I spend this week?' },
    ];
    const reply = await sendChatMessage('  Show summary  ', history, 0);
    expect(reply.role).toBe('assistant');
    expect(reply.content).toBe(PLACEHOLDER_CHAT_REPLY);
  });

  it('makes ZERO network requests during sendChatMessage', async () => {
    const fetchSpy = vi.fn();
    const xhrSpy = vi.fn();
    vi.stubGlobal('fetch', fetchSpy);
    vi.stubGlobal('XMLHttpRequest', xhrSpy);

    await sendChatMessage('Check my available balance', [], 0);

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(xhrSpy).not.toHaveBeenCalled();
  });
});

describe('AI Assistant prototype component (ChatTab)', () => {
  it('shows the sign-in card in Guest Mode and hides the chat UI', () => {
    const html = renderToStaticMarkup(
      React.createElement(ChatTab, {
        isGuest: true,
        messages: [],
        isTyping: false,
        onSendMessage: () => {},
        onSignInClick: () => {},
      }),
    );

    expect(html).toContain('id="chat-guest-card"');
    expect(html).toContain('Sign in to use the AI Assistant');
    expect(html).toContain('id="btn-chat-guest-signin"');
    expect(html).not.toContain('id="chat-welcome-state"');
    expect(html).not.toContain('id="chat-input-field"');
  });

  it('renders Welcome state with centered heading, suggestion chips, and disabled send button', () => {
    const html = renderToStaticMarkup(
      React.createElement(ChatTab, {
        isGuest: false,
        messages: [],
        isTyping: false,
        onSendMessage: () => {},
        onSignInClick: () => {},
      }),
    );

    expect(html).toContain('id="chat-welcome-state"');
    expect(html).toContain('How can I assist');
    expect(html).toContain('you today?');
    expect(html).toContain('Check my available balance');
    expect(html).toContain('How is my spending in Wants?');
    expect(html).toContain('Ask me anything...');
    expect(html).toContain('id="btn-chat-mic"');
    expect(html).toContain('id="btn-chat-send"');
    expect(html).toContain('disabled=""');
  });

  it('renders Chat messages with aria-live log and safely escapes HTML', () => {
    const html = renderToStaticMarkup(
      React.createElement(ChatTab, {
        isGuest: false,
        messages: [
          { id: '1', role: 'assistant', content: WELCOME_GREETING },
          { id: '2', role: 'user', content: '<script>alert("xss")</script>' },
          { id: '3', role: 'assistant', content: PLACEHOLDER_CHAT_REPLY },
        ],
        isTyping: false,
        onSendMessage: () => {},
        onSignInClick: () => {},
      }),
    );

    expect(html).toContain('id="chat-messages-list"');
    expect(html).toContain('role="log"');
    expect(html).toContain('aria-live="polite"');
    expect(html).toContain('&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;');
    expect(html).not.toContain('<script>alert("xss")</script>');
  });
});

it('renders goal progress and distinguishes the monthly savings bases', () => {
  const markup = renderToStaticMarkup(React.createElement(GoalProgressCard, {
    goal: { name: 'Vacation', target: 30000, balance: 19000, remaining: 11000, contributed: 9025,
      months: 3, monthly: 6991.67, cardMonthly: 3666.67 },
    reply: 'Your vacation savings plan',
  }));
  expect(markup).toContain('<progress');
  expect(markup).toContain('aria-label="Vacation progress"');
  expect(markup).toContain('₹11,000.00 ÷ 3 = ₹3,666.67');
  expect(markup).toContain('₹6,991.67');
});
