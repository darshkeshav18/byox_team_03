import React, { useEffect, useRef, useState } from 'react';
import { Check, Mic, MicOff, Sparkles, X } from 'lucide-react';
import { DEFAULT_CATEGORIES_MAPPING } from '../lib/constants.js';
import { getSpeechRecognitionCtor, parseVoiceExpense } from '../lib/voiceParser.js';

export default function VoiceQuickAddModal({
  isOpen,
  accounts = [],
  onClose,
  onSaveExpense,
  onShowToast,
}) {
  const [transcript, setTranscript] = useState('');
  const [listening, setListening] = useState(false);
  const [parseError, setParseError] = useState('');
  const [draft, setDraft] = useState(null);
  const recognitionRef = useRef(null);
  const supported = Boolean(getSpeechRecognitionCtor());
  const activeAccounts = accounts.filter((a) => a && a.active !== false);

  useEffect(() => {
    if (!isOpen) {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // Ignore stop errors when already closed
        }
        recognitionRef.current = null;
      }
      setListening(false);
      setTranscript('');
      setParseError('');
      setDraft(null);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const applyParsedText = (text) => {
    const res = parseVoiceExpense(text);
    if (!res.ok) {
      setParseError(res.error);
      setDraft(null);
      return;
    }
    const defaultAcct =
      activeAccounts.find((a) => a.includeInBudget !== false) || activeAccounts[0] || null;
    setParseError('');
    setDraft({
      ...res.expense,
      accountId: defaultAcct ? defaultAcct.id : '',
    });
  };

  const handleToggleSpeech = () => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setParseError('Browser speech recognition is unavailable here. Type your phrase below.');
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    try {
      const rec = new Ctor();
      rec.lang = 'en-IN';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event) => {
        const spoken = event?.results?.[0]?.[0]?.transcript || '';
        setTranscript(spoken);
        applyParsedText(spoken);
        setListening(false);
      };
      rec.onerror = (event) => {
        setListening(false);
        const code = event?.error || 'unknown';
        setParseError(
          code === 'not-allowed'
            ? 'Microphone permission was declined. Type your phrase below instead.'
            : 'Could not capture speech cleanly. Try again or type below.',
        );
      };
      rec.onend = () => {
        setListening(false);
      };
      recognitionRef.current = rec;
      setParseError('');
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      setParseError('Speech recognition failed to start. Use the text input below.');
    }
  };

  const handleConfirmSave = async (e) => {
    e.preventDefault();
    if (!draft || !(Number(draft.amount) > 0)) return;
    await onSaveExpense?.({
      ...draft,
      accountId: draft.accountId || undefined,
    });
    onShowToast?.(`Voice added: ₹${draft.amount} (${draft.category})`, 'success');
    onClose();
  };

  const bucketOptions = DEFAULT_CATEGORIES_MAPPING[draft?.bucket] || DEFAULT_CATEGORIES_MAPPING.Wants;

  return (
    <div id="modal-voice-quick-add" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '460px' }}>
        <div className="modal-header">
          <h3>
            <Sparkles size={17} style={{ verticalAlign: 'text-bottom', marginRight: '0.4rem' }} />
            Voice Quick-Add
          </h3>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
            <X />
          </button>
        </div>

        <p style={{ color: 'var(--text-secondary)', fontSize: '0.84rem', marginBottom: '1rem' }}>
          Speak or type a natural phrase such as <strong>&quot;spent 250 on lunch&quot;</strong> or{' '}
          <strong>&quot;paid 450 for groceries&quot;</strong>.
        </p>

        <div className="voice-mic-row">
          <button
            type="button"
            id="btn-voice-mic"
            className={`btn ${listening ? 'btn-danger' : 'btn-primary'}`}
            onClick={handleToggleSpeech}
          >
            {listening ? <MicOff size={16} /> : <Mic size={16} />}
            <span>{listening ? 'Stop Listening' : supported ? 'Tap to Speak' : 'Speech Unavailable'}</span>
          </button>
          <span className="voice-status-text">
            {listening ? 'Listening (en-IN)…' : supported ? 'Web Speech API ready' : 'Using text fallback'}
          </span>
        </div>

        <div className="input-group" style={{ marginTop: '0.9rem' }}>
          <label htmlFor="voice-transcript-input">Spoken or Typed Phrase</label>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              id="voice-transcript-input"
              type="text"
              placeholder='e.g. "spent 250 on lunch"'
              value={transcript}
              onChange={(e) => {
                setTranscript(e.target.value);
                if (!e.target.value.trim()) {
                  setDraft(null);
                  setParseError('');
                }
              }}
            />
            <button
              type="button"
              id="btn-voice-parse"
              className="btn btn-secondary"
              onClick={() => applyParsedText(transcript)}
            >
              Parse
            </button>
          </div>
        </div>

        {parseError && (
          <div className="voice-error-banner" role="alert">
            <span>{parseError}</span>
          </div>
        )}

        {draft && (
          <form onSubmit={handleConfirmSave} id="voice-preview-form" className="voice-preview-box">
            <div className="voice-preview-grid">
              <div className="input-group">
                <label htmlFor="voice-amount">Amount (₹)</label>
                <input
                  id="voice-amount"
                  type="number"
                  step="any"
                  min="1"
                  required
                  value={draft.amount}
                  onChange={(e) => setDraft((p) => ({ ...p, amount: parseFloat(e.target.value) || 0 }))}
                />
              </div>
              <div className="input-group">
                <label htmlFor="voice-bucket">Bucket</label>
                <select
                  id="voice-bucket"
                  value={draft.bucket}
                  onChange={(e) => {
                    const b = e.target.value;
                    setDraft((p) => ({
                      ...p,
                      bucket: b,
                      category: DEFAULT_CATEGORIES_MAPPING[b]?.[0] || 'Other Wants',
                    }));
                  }}
                >
                  <option value="Needs">Needs</option>
                  <option value="Wants">Wants</option>
                  <option value="Savings">Savings</option>
                </select>
              </div>
              <div className="input-group">
                <label htmlFor="voice-category">Category</label>
                <select
                  id="voice-category"
                  value={draft.category}
                  onChange={(e) => setDraft((p) => ({ ...p, category: e.target.value }))}
                >
                  {bucketOptions.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                  {!bucketOptions.includes(draft.category) && (
                    <option value={draft.category}>{draft.category}</option>
                  )}
                </select>
              </div>
              <div className="input-group">
                <label htmlFor="voice-note">Note</label>
                <input
                  id="voice-note"
                  type="text"
                  maxLength={120}
                  value={draft.note}
                  onChange={(e) => setDraft((p) => ({ ...p, note: e.target.value }))}
                />
              </div>
              {activeAccounts.length > 0 && (
                <div className="input-group" style={{ gridColumn: '1 / -1' }}>
                  <label htmlFor="voice-account">Account</label>
                  <select
                    id="voice-account"
                    value={draft.accountId || ''}
                    onChange={(e) => setDraft((p) => ({ ...p, accountId: e.target.value }))}
                  >
                    <option value="">Default / Unassigned</option>
                    {activeAccounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.nickname}
                        {a.maskedLast4 ? ` (••${a.maskedLast4})` : ''}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
            <div className="modal-actions" style={{ marginTop: '0.9rem' }}>
              <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={onClose}>
                Cancel
              </button>
              <button type="submit" id="btn-voice-save" className="btn btn-primary" style={{ flex: 1.4 }}>
                <Check size={16} /> Save Transaction
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
