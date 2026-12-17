import React, { useEffect, useRef, useState } from 'react';
import { Lock, Mic, Send } from 'lucide-react';
import {
  clampChatDraft,
  MAX_CHAT_CHARS,
  SUGGESTION_CHIPS,
  validateChatInput,
  VOICE_COMING_SOON_NOTE,
} from '../lib/chatClient.js';

const ADMIN_CHIPS = ['How much is left in my Wants budget?', 'How much did I spend this week?'];
const TOOL_LABELS = { spending: 'Spending', merchant_spending: 'Merchant ledger matches', budget: 'Budget', subscriptions: 'Subscriptions', goals: 'Savings goals', help: 'App help', transactions: 'Your ledger', sql: 'Your ledger', health_score: 'Financial Health Score', accounts: 'Accounts', transfers: 'Transfers' };
const INR = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });

export function GoalProgressCard({ goal, reply }) {
  const { name, target, balance, contributed, remaining, months, monthly, cardMonthly } = goal;
  const percent = target > 0 ? Math.min(100, Math.max(0, balance / target * 100)) : 0;
  return (
    <section className="chat-answer chat-card-goals">
      <strong>{months ? `Save ${INR.format(cardMonthly)} per month` : name}</strong>
      <p>{reply}</p>
      <progress aria-label={`${name} progress`} max="100" value={percent} />
      <small>{INR.format(balance)} on goal card · {INR.format(remaining)} left</small>
      <dl>
        <dt>Goal target</dt><dd>{INR.format(target)}</dd>
        <dt>Recorded contributions</dt><dd>{INR.format(contributed)}</dd>
        {months && <>
          <dt>Monthly plan using goal card</dt>
          <dd>{INR.format(remaining)} ÷ {months} = {INR.format(cardMonthly)}</dd>
          {monthly !== cardMonthly && <>
            <dt>Monthly plan using contributions only</dt><dd>{INR.format(monthly)}</dd>
          </>}
        </>}
      </dl>
    </section>
  );
}

export function CategoryEditCard({ edit, active, busy, onAction }) {
  return (
    <div className="chat-composer-meta">
      {edit.items.map((item) => (
        <div key={item.actionId}>
          <p><strong>{item.merchant}</strong> · {INR.format(item.amount)} · {item.date}</p>
          <p>{item.oldBucket} / {item.oldCategory} → {item.newBucket} / {item.newCategory}</p>
          {item.usesDefault && <p>The new bucket’s default subcategory will be used.</p>}
          {active && (
            <button className="btn btn-outline" type="button" disabled={busy}
              onClick={() => onAction(item, edit.kind === 'preview' ? 'confirm' : 'select')}>
              {edit.kind === 'preview' ? 'Confirm change' : 'Choose this expense'}
            </button>
          )}
        </div>
      ))}
      {active && (
        <button className="btn btn-outline" type="button" disabled={busy}
          onClick={() => onAction(edit.items[0], 'cancel')}>Cancel</button>
      )}
    </div>
  );
}

export default function ChatTab({
  isGuest, canChat, chatConsent, chatFreeRouting, chatTextMode, chatFailure, onChatConsent,
  messages, isTyping, onSendMessage, onSignInClick, onCategoryAction, onVoiceQuickAdd, onChatAppAction, renderChatCreation,
}) {
  const [actionResults, setActionResults] = useState(() => new Map());
  const [draft, setDraft] = useState('');
  const [adult, setAdult] = useState(false);
  const [hitLimitNote, setHitLimitNote] = useState(false);
  const [micNoteVisible, setMicNoteVisible] = useState(false);

  const messagesEndRef = useRef(null);
  const micTimerRef = useRef(null);
  const textareaRef = useRef(null);

  useEffect(() => {
    if (messagesEndRef.current && typeof messagesEndRef.current.scrollIntoView === 'function') {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [messages, isTyping]);

  useEffect(() => {
    return () => {
      if (micTimerRef.current) clearTimeout(micTimerRef.current);
    };
  }, []);

  if (isGuest) {
    return (
      <div id="tab-chat" className="tab-content active chat-tab-root">
        <div className="chat-guest-wrapper">
          <div id="chat-guest-card" className="card chat-guest-card">
            <div className="chat-guest-icon" aria-hidden="true">
              <Lock size={26} />
            </div>
            <h3>Sign in to use the AI Assistant</h3>
            <p>
              Guest Mode stays 100% offline. Sign in to preview the MoneyWise AI Assistant experience.
            </p>
            <button type="button" id="btn-chat-guest-signin" className="btn btn-primary" onClick={onSignInClick}>
              Sign In to Continue
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (canChat && !chatConsent) {
    return (
      <div id="tab-chat" className="tab-content active chat-tab-root">
        <div className="chat-guest-wrapper">
          <div className="card chat-guest-card">
            <h3>Enable the assistant on this device</h3>
            <p>{chatTextMode === 'hybrid_cloud'
              ? 'This synthetic test account may send redacted questions and recent user messages to Groq or the configured Ollama service. MoneyWise keeps ledger rows on the server.'
              : chatTextMode === 'hybrid_local'
                ? 'MoneyWise sends redacted questions and recent user messages to Ollama on this computer. Ledger rows stay with MoneyWise.'
                : chatTextMode
              ? (chatTextMode === 'synthetic'
                ? 'This is a synthetic test account. Gemini may receive redacted questions, recent messages, and up to three short search excerpts. Google may use these test requests to improve its services.'
                : 'Under the configured paid Gemini terms, Gemini may receive redacted questions, recent messages, and up to three short search excerpts.')
              : chatFreeRouting
              ? 'MoneyWise processes your questions and ledger data on its own backend. It may ask Gemini to classify a generic task, such as comparing spending. Google may use those generic requests to improve its services.'
              : 'Google processes your question and may receive a few redacted excerpts from your own ledger. Google keeps a copy for a limited period under its standard retention terms.'}</p>
            <label><input type="checkbox" checked={adult} onChange={(event) => setAdult(event.target.checked)} /> I am 18 or older</label>
            <button type="button" className="btn btn-primary" disabled={!adult} onClick={() => onChatConsent(true)}>Agree and enable assistant</button>
          </div>
        </div>
      </div>
    );
  }

  const trimmedCheck = validateChatInput(draft);
  const canSend = trimmedCheck.valid && !isTyping;
  const showCounter = draft.length >= 400;
  const isWelcomeState = messages.length === 0 && !isTyping;

  const resizeTextarea = (el) => {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 108)}px`;
  };

  const handleDraftChange = (e) => {
    const next = canChat
      ? { text: e.target.value, hitLimit: e.target.value.length > MAX_CHAT_CHARS }
      : clampChatDraft(e.target.value);
    setDraft(next.text);
    setHitLimitNote(next.hitLimit);
    resizeTextarea(e.target);
  };

  const submitMessage = (rawText) => {
    const check = validateChatInput(rawText);
    if (isTyping) return;
    if (!check.valid) {
      if (canChat && check.reason === 'empty') onSendMessage('');
      return;
    }
    setDraft('');
    setHitLimitNote(false);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
    onSendMessage(check.content);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitMessage(draft);
    }
  };

  const handleMicClick = () => {
    setMicNoteVisible(true);
    if (micTimerRef.current) clearTimeout(micTimerRef.current);
    micTimerRef.current = setTimeout(() => setMicNoteVisible(false), 3500);
  };

  return (
    <div id="tab-chat" className="tab-content active chat-tab-root">
      <div className="chat-shell">
        {canChat && (
          <div className="chat-consent-bar">
            <span className="chat-consent-status">AI Assistant enabled on this device</span>
            <button
              type="button"
              className="chat-consent-withdraw"
              onClick={() => { setAdult(false); onChatConsent(false); }}
            >
              Withdraw AI consent
            </button>
          </div>
        )}
        {isWelcomeState ? (
          <div id="chat-welcome-state" className="chat-welcome-state">
            <h2 className="chat-welcome-heading">
              How can I assist{' '}
              <br />
              you today?
            </h2>
            <div className="chat-chips-stack">
              {(canChat ? ADMIN_CHIPS : SUGGESTION_CHIPS).map((chipText) => (
                <button
                  key={chipText}
                  type="button"
                  className="chat-suggestion-chip"
                  onClick={() => submitMessage(chipText)}
                >
                  {chipText}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div
            id="chat-messages-list"
            className="chat-messages-list"
            role="log"
            aria-live="polite"
            aria-label="AI Assistant messages"
          >
            {messages.map((msg, idx) => {
              const isUser = msg.role === 'user';
              const canAct = idx === messages.length - 1 && canChat && chatConsent;
              const actionResult = actionResults.get(msg);
              const topic = msg.toolsUsed?.[0];
              const cardTopic = ['goals', 'budget', 'investments', 'subscriptions'].includes(topic) ? topic : null;
              return (
                <div key={idx} className={`chat-row ${isUser ? 'user' : 'assistant'}`}>
                  {!isUser && (
                    <span className="chat-mw-avatar" aria-hidden="true">
                      MW
                    </span>
                  )}
                  <div className={`chat-bubble ${isUser ? 'user' : 'assistant'}`}>
                    {msg.goalCard ? <GoalProgressCard goal={msg.goalCard} reply={msg.content} /> : cardTopic ? (
                      <section className={`chat-answer chat-card-${cardTopic}`}>
                        <strong>{TOOL_LABELS[cardTopic] || 'Investments'}</strong>
                        <p>{msg.content}</p>
                      </section>
                    ) : msg.content}
                    {msg.edit && (
                      <CategoryEditCard edit={msg.edit} active={canChat && chatConsent && idx === messages.length - 1}
                        busy={isTyping} onAction={onCategoryAction} />
                    )}
                    {!!msg.transactions?.length && (
                      <ul aria-label="Matching expenses">
                        {msg.transactions.map((row, index) => (
                          <li key={index}>{row.merchant} · {INR.format(row.amount)} · {row.date} · {row.bucket}</li>
                        ))}
                      </ul>
                    )}
                    {msg.chatAction === 'voice_quick_add' && (
                      <div><button type="button" className="btn btn-outline" onClick={onVoiceQuickAdd}>Open Voice Quick-Add</button></div>
                    )}
                    {actionResult && <p role="status">{actionResult}</p>}
                    {canAct && !actionResult && msg.chatAction?.type?.startsWith('create_') &&
                      renderChatCreation(msg.chatAction, (status) => {
                        setActionResults((previous) => new Map(previous).set(msg, status));
                      })}
                    {canAct && msg.chatAction?.type?.startsWith('delete_') && (
                      <div><button type="button" className="btn btn-outline" onClick={() => onChatAppAction(msg.chatAction)}>
                        Review deletion
                      </button></div>
                    )}
                    {msg.executionTrace?.length > 0 ? (
                      <details className="chat-execution-trace">
                        <summary>How this answer was produced</summary>
                        {msg.executionTrace.map((step, index) => (
                          <details key={index}>
                            <summary>{step.label}</summary>
                            <small>{step.detail}</small>
                            {step.query && <pre>{step.query}</pre>}
                          </details>
                        ))}
                      </details>
                    ) : !!msg.toolsUsed?.length && (
                      <div><small>{msg.toolsUsed.includes('sql')
                        ? 'Based on your ledger'
                        : `Based on ${msg.toolsUsed.map((tool) => TOOL_LABELS[tool]).filter(Boolean).join(', ')}`}
                      </small></div>
                    )}
                  </div>
                </div>
              );
            })}

            {isTyping && (
              <div className="chat-row assistant" aria-label="AI Assistant is typing">
                <span className="chat-mw-avatar" aria-hidden="true">
                  MW
                </span>
                <div className="chat-bubble assistant chat-typing-bubble">
                  <span className="chat-typing-dot" />
                  <span className="chat-typing-dot" />
                  <span className="chat-typing-dot" />
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        )}

        <div className="chat-composer-dock">
          {canChat && chatFailure && (
            <div role="status" className="chat-composer-meta">
              <span>{chatFailure.error}</span>
              {chatFailure.text && (
                <button type="button" className="btn btn-outline" disabled={isTyping} onClick={() => onSendMessage(chatFailure.text)}>
                  Retry
                </button>
              )}
            </div>
          )}
          {(micNoteVisible || showCounter || hitLimitNote) && (
            <div className="chat-composer-meta">
              {micNoteVisible && (
                <span id="chat-mic-note" className="chat-meta-note" role="status">
                  {VOICE_COMING_SOON_NOTE}
                </span>
              )}
              {hitLimitNote && (
                <span id="chat-limit-note" className="chat-meta-limit" role="status">
                  Maximum 500 characters reached.
                </span>
              )}
              {showCounter && (
                <span id="chat-char-counter" className={`chat-char-counter${hitLimitNote ? ' at-limit' : ''}`}>
                  {draft.length}/{MAX_CHAT_CHARS}
                </span>
              )}
            </div>
          )}

          <div className="chat-input-pill">
            <textarea
              ref={textareaRef}
              id="chat-input-field"
              className="chat-input-field"
              rows={1}
              maxLength={canChat ? undefined : MAX_CHAT_CHARS}
              placeholder="Ask me anything..."
              aria-label="Ask me anything"
              value={draft}
              onChange={handleDraftChange}
              onKeyDown={handleKeyDown}
            />
            <div className="chat-input-actions">
              <button
                type="button"
                id="btn-chat-mic"
                className="chat-circle-btn mic"
                aria-label="Voice input"
                title="Voice input"
                onClick={handleMicClick}
              >
                <Mic size={17} />
              </button>
              <button
                type="button"
                id="btn-chat-send"
                className="chat-circle-btn send"
                aria-label="Send message"
                title="Send message"
                disabled={!canSend}
                onClick={() => submitMessage(draft)}
              >
                <Send size={16} />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
