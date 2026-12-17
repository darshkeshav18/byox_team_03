import React, { useEffect, useRef, useState } from 'react';
import { Check, Mic, MicOff, Sparkles, X } from 'lucide-react';
import { hasNativeVoiceInput, startNativeVoiceInput } from '../bridge/androidBridge.js';
import { DEFAULT_CATEGORIES_MAPPING } from '../lib/constants.js';
import { getSpeechRecognitionCtor, parseVoiceExpense } from '../lib/voiceParser.js';

const SAMPLE_PHRASES = [
  'spent 250 on lunch',
  'paid 450 for groceries',
  'invested 3000 in mutual funds',
];

function describeSpeechError(code) {
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Microphone access was blocked. Allow mic access in your browser address bar, or type your phrase below.';
    case 'audio-capture':
      return 'No working microphone was detected. Connect a mic or type your phrase below.';
    case 'no-speech':
      return 'No speech detected. Tap "Tap to Speak" again and speak right away, or type below.';
    case 'network':
      return 'Browser cloud speech recognition is unavailable or blocked here (common in Brave/offline browsers). Use Chrome/Edge online or type/tap a phrase below.';
    case 'aborted':
      return '';
    default:
      return 'Could not capture speech cleanly. Try again or type below.';
  }
}

export default function VoiceQuickAddModal({
  isOpen,
  accounts = [],
  onClose,
  onSaveExpense,
  onShowToast,
}) {
  const [transcript, setTranscript] = useState('');
  const [listening, setListening] = useState(false);
  const [saving, setSaving] = useState(false);
  const [parseError, setParseError] = useState('');
  const [draft, setDraft] = useState(null);
  const recognitionRef = useRef(null);
  const nativeVoiceSupported = hasNativeVoiceInput();
  const webSpeechSupported = Boolean(getSpeechRecognitionCtor());
  const supported = nativeVoiceSupported || webSpeechSupported;
  const activeAccounts = accounts.filter((a) => a && a.active !== false);

  useEffect(() => {
    if (!isOpen) {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // Ignore stop errors when already closed
        }
        recognitionRef.current = null;
      }
      if (typeof window !== 'undefined' && window.__moneywiseOnNativeSpeech) {
        delete window.__moneywiseOnNativeSpeech;
      }
      setListening(false);
      setSaving(false);
      setTranscript('');
      setParseError('');
      setDraft(null);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const applyParsedText = (text, { silentError = false } = {}) => {
    const trimmed = String(text || '').trim();
    if (!trimmed) {
      setDraft(null);
      setParseError(silentError ? '' : 'Say or enter a phrase like "spent 250 on lunch".');
      return false;
    }
    const res = parseVoiceExpense(trimmed);
    if (!res.ok) {
      setDraft(null);
      if (!silentError) setParseError(res.error);
      return false;
    }
    const defaultAcct =
      activeAccounts.find((a) => a.includeInBudget !== false) || activeAccounts[0] || null;
    setParseError('');
    setDraft((prev) => ({
      ...res.expense,
      accountId: prev?.accountId !== undefined ? prev.accountId : defaultAcct ? defaultAcct.id : '',
    }));
    return true;
  };

  const handleTranscriptChange = (val) => {
    setTranscript(val);
    setParseError('');
    applyParsedText(val, { silentError: true });
  };

  const startNativeSpeechFlow = () => {
    setParseError('');
    setListening(true);
    const launched = startNativeVoiceInput(({ transcript: spokenText, error }) => {
      setListening(false);
      if (error) {
        setParseError(error);
        return;
      }
      const cleaned = String(spokenText || '').trim();
      if (cleaned) {
        setTranscript(cleaned);
        applyParsedText(cleaned, { silentError: false });
      }
    }, 'en-IN');
    if (!launched) {
      setListening(false);
      setParseError('Voice input is unavailable on this device. Type your phrase or tap a sample below.');
    }
  };

  const handleToggleSpeech = () => {
    if (nativeVoiceSupported) {
      if (listening) {
        setListening(false);
        return;
      }
      startNativeSpeechFlow();
      return;
    }
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setParseError('Browser speech recognition is unavailable in this browser. Type your phrase or tap a sample below.');
      return;
    }
    if (listening && recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // Ignore stop race
      }
      setListening(false);
      return;
    }

    try {
      const rec = new Ctor();
      rec.lang = 'en-IN';
      rec.continuous = false;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      rec.onresult = (event) => {
        let combined = '';
        let hasFinal = false;
        for (let i = 0; i < (event?.results?.length || 0); i += 1) {
          const item = event.results[i];
          combined += item?.[0]?.transcript || '';
          if (item?.isFinal) hasFinal = true;
        }
        const spoken = combined.trim();
        if (spoken) {
          setTranscript(spoken);
          applyParsedText(spoken, { silentError: !hasFinal });
        }
      };
      rec.onerror = (event) => {
        setListening(false);
        recognitionRef.current = null;
        const msg = describeSpeechError(event?.error || 'unknown');
        if (msg) setParseError(msg);
      };
      rec.onend = () => {
        setListening(false);
        recognitionRef.current = null;
      };
      recognitionRef.current = rec;
      setParseError('');
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      recognitionRef.current = null;
      setParseError('Speech recognition failed to start. Check microphone permissions or type below.');
    }
  };

  const handleConfirmSave = async (e) => {
    e.preventDefault();
    if (saving || !draft || !(Number(draft.amount) > 0)) return;
    setSaving(true);
    try {
      const saved = await onSaveExpense?.({
        ...draft,
        accountId: draft.accountId || undefined,
      });
      if (saved !== false) {
        onClose();
      }
    } catch (err) {
      onShowToast?.(err?.message || 'Could not save voice transaction', 'danger');
    } finally {
      setSaving(false);
    }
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

        <p style={{ color: 'var(--text-secondary)', fontSize: '0.84rem', marginBottom: '0.85rem' }}>
          Speak or type a natural phrase such as <strong>&quot;spent 250 on lunch&quot;</strong> or{' '}
          <strong>&quot;paid 450 for groceries yesterday&quot;</strong>. Preview updates automatically.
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
            {listening
              ? 'Listening now (en-IN)… speak clearly'
              : nativeVoiceSupported
                ? 'Android voice input ready'
                : webSpeechSupported
                  ? 'Web Speech API ready'
                  : 'Using text fallback'}
          </span>
        </div>

        <div className="input-group" style={{ marginTop: '0.9rem' }}>
          <label htmlFor="voice-transcript-input">Spoken or Typed Phrase</label>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              id="voice-transcript-input"
              type="text"
              className="input-field"
              placeholder='e.g. "spent 250 on lunch"'
              value={transcript}
              onChange={(e) => handleTranscriptChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  applyParsedText(transcript, { silentError: false });
                }
              }}
            />
            <button
              type="button"
              id="btn-voice-parse"
              className="btn btn-secondary"
              onClick={() => applyParsedText(transcript, { silentError: false })}
            >
              Parse
            </button>
          </div>
          <div className="voice-samples-row">
            {SAMPLE_PHRASES.map((phrase) => (
              <button
                key={phrase}
                type="button"
                className="voice-sample-chip"
                onClick={() => handleTranscriptChange(phrase)}
              >
                {phrase}
              </button>
            ))}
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
                  className="input-field"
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
                  className="input-field"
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
                  className="input-field"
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
                <label htmlFor="voice-date">Date</label>
                <input
                  id="voice-date"
                  type="date"
                  className="input-field"
                  required
                  value={draft.date}
                  onChange={(e) => setDraft((p) => ({ ...p, date: e.target.value }))}
                />
              </div>
              <div className="input-group" style={{ gridColumn: activeAccounts.length > 0 ? 'auto' : '1 / -1' }}>
                <label htmlFor="voice-note">Note</label>
                <input
                  id="voice-note"
                  type="text"
                  className="input-field"
                  maxLength={120}
                  value={draft.note}
                  onChange={(e) => setDraft((p) => ({ ...p, note: e.target.value }))}
                />
              </div>
              {activeAccounts.length > 0 && (
                <div className="input-group">
                  <label htmlFor="voice-account">Account</label>
                  <select
                    id="voice-account"
                    className="input-field"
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
              <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={onClose} disabled={saving}>
                Cancel
              </button>
              <button type="submit" id="btn-voice-save" className="btn btn-primary" style={{ flex: 1.4 }} disabled={saving}>
                <Check size={16} /> {saving ? 'Saving…' : 'Save Transaction'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
