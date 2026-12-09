import React, { useEffect, useRef, useState } from 'react';
import { RefreshCw, Smartphone, Sparkles, Zap } from 'lucide-react';
import { getStoredToken } from '../lib/api.js';
import {
  buildDemoIngestTimestamp,
  fetchDemoPresets,
  resetDemoAccount,
  submitDemoIngest,
} from '../lib/categorizationApi.js';

export default function DemoCapturePanel({
  demoEnabled,
  onAfterCapture,
  onAfterReset,
  onOpenVerifyModal,
  onShowToast,
}) {
  const [presets, setPresets] = useState([]);
  const [timezoneLabel, setTimezoneLabel] = useState('Asia/Kolkata (IST)');
  const [busyId, setBusyId] = useState(null);
  const [resetting, setResetting] = useState(false);
  const [lastCapture, setLastCapture] = useState(null);
  const lastTimestampRef = useRef(0);

  const loadPresets = async () => {
    const token = getStoredToken();
    if (!demoEnabled || !token) {
      setPresets([]);
      return;
    }
    const res = await fetchDemoPresets(token);
    if (res && Array.isArray(res.presets)) {
      setPresets(res.presets);
      if (res.timezoneLabel) setTimezoneLabel(res.timezoneLabel);
    }
  };

  useEffect(() => {
    loadPresets();
  }, [demoEnabled]);

  if (!demoEnabled) return null;

  const handleSimulatePreset = async (preset) => {
    const token = getStoredToken();
    if (!token || busyId || resetting) return;
    setBusyId(preset.id);
    try {
      const ts = buildDemoIngestTimestamp(lastTimestampRef.current);
      lastTimestampRef.current = ts;
      const captureId = `demo-${preset.id}-${ts}-${Math.random().toString(36).slice(2, 6)}`;
      const payload = {
        raw_text: preset.raw_text,
        source_type: preset.source_type,
        sender_or_package: preset.sender_or_package,
        timestamp: ts,
        capture_id: captureId,
        category: preset.category,
      };
      const result = await submitDemoIngest(token, payload);
      setLastCapture({
        presetTitle: preset.title,
        payload,
        result,
      });
      await onAfterCapture?.();
      await loadPresets();
      const outcomeLabel =
        result.action === 'auto_filed'
          ? `Auto-filed (${result.bucket} / ${result.category})`
          : result.action === 'needs_categorization'
            ? 'Saved as Uncategorized — check Suggested/Change below'
            : `Deduplicated (${result.deduplicated_by})`;
      onShowToast?.(`${preset.title}: ${outcomeLabel}`, result.action === 'needs_categorization' ? 'info' : 'success');
    } catch (err) {
      onShowToast?.(err.message || 'Simulated capture failed', 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const handleDuplicateTapDemo = async () => {
    const token = getStoredToken();
    if (!token || !lastCapture || busyId || resetting) return;
    setBusyId('dup-tap');
    try {
      const replayPayload = {
        ...lastCapture.payload,
        category: lastCapture.payload.category || 'Wants',
      };
      const result = await submitDemoIngest(token, replayPayload);
      setLastCapture({
        presetTitle: `Replay same capture_id (${lastCapture.presetTitle})`,
        payload: replayPayload,
        result,
      });
      await onAfterCapture?.();
      onShowToast?.(
        `Dedupe verified (${result.deduplicated_by}): ${result.bucket} / ${result.category}`,
        'info',
      );
    } catch (err) {
      onShowToast?.(err.message || 'Duplicate replay failed', 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const handleResetDemo = async () => {
    const token = getStoredToken();
    if (!token || busyId || resetting) return;
    setResetting(true);
    try {
      await resetDemoAccount(token);
      setLastCapture(null);
      await onAfterReset?.();
      await loadPresets();
      onShowToast?.('Demo account reset to clean starter dataset', 'success');
    } catch (err) {
      onShowToast?.(err.message || 'Reset failed', 'danger');
    } finally {
      setResetting(false);
    }
  };

  return (
    <section id="demo-capture-panel" className="demo-panel-card" aria-label="Classroom Demo Controls">
      <div className="demo-panel-header">
        <div>
          <div className="demo-panel-title-row">
            <Sparkles size={16} aria-hidden="true" />
            <h4>Live Classroom Demo Console</h4>
            <span className="demo-mode-pill">Demo Only · {timezoneLabel}</span>
          </div>
          <p className="demo-panel-subtitle">
            Submits real synthetic bank SMS &amp; UPI notifications through <code>/api/ingest</code> under your demo JWT.
          </p>
        </div>

        <div className="demo-panel-header-actions">
          {onOpenVerifyModal && (
            <button
              type="button"
              id="btn-demo-open-verify"
              className="btn btn-secondary demo-action-btn"
              onClick={onOpenVerifyModal}
              disabled={busyId !== null || resetting}
            >
              Verify CSV Statement
            </button>
          )}
          <button
            type="button"
            id="btn-demo-reset"
            className="btn btn-secondary demo-action-btn"
            onClick={handleResetDemo}
            disabled={busyId !== null || resetting}
          >
            <RefreshCw size={14} className={resetting ? 'spin-icon' : ''} />
            {resetting ? 'Resetting…' : 'Reset Demo Data'}
          </button>
        </div>
      </div>

      <div className="demo-presets-grid">
        {presets.map((preset) => (
          <button
            key={preset.id}
            type="button"
            id={`demo-preset-${preset.id}`}
            className="demo-preset-btn"
            disabled={busyId !== null || resetting}
            onClick={() => handleSimulatePreset(preset)}
          >
            <div className="demo-preset-top">
              <span className="demo-preset-title">
                <Smartphone size={13} aria-hidden="true" /> {preset.title}
              </span>
              <span className="demo-preset-badge">{busyId === preset.id ? 'Sending…' : preset.badge}</span>
            </div>
            <span className="demo-preset-desc">{preset.description}</span>
          </button>
        ))}
      </div>

      {lastCapture && (
        <div id="demo-last-result" className="demo-last-result">
          <div className="demo-last-result-meta">
            <strong>
              <Zap size={13} aria-hidden="true" /> Last /api/ingest result:
            </strong>{' '}
            <span>
              status=<code>{lastCapture.result.status}</code> · action=<code>{lastCapture.result.action}</code> ·{' '}
              bank=<code>{lastCapture.result.bank || '-'}</code> ·{' '}
              <code>
                {lastCapture.result.bucket} / {lastCapture.result.category}
              </code>
              {lastCapture.result.deduplicated_by ? ` (dedupe: ${lastCapture.result.deduplicated_by})` : ''}
            </span>
          </div>
          <button
            type="button"
            id="btn-demo-replay-dedupe"
            className="suggested-category-btn"
            disabled={busyId !== null || resetting}
            onClick={handleDuplicateTapDemo}
          >
            Replay same capture_id (test dedupe)
          </button>
        </div>
      )}
    </section>
  );
}
