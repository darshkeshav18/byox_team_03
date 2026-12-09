import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Upload, X } from 'lucide-react';
import { formatDate, formatNumber } from '../lib/budgetMath.js';
import { getStoredToken } from '../lib/api.js';
import {
  applyStatementVerification,
  fetchDemoStatementSample,
  MAX_STATEMENT_CSV_BYTES,
  previewStatementCsv,
} from '../lib/categorizationApi.js';

export default function StatementVerifyModal({
  isOpen,
  onClose,
  demoEnabled,
  onApplied,
  onShowToast,
}) {
  const [loading, setLoading] = useState(false);
  const [applying, setApplying] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [preview, setPreview] = useState(null);

  const [selectedVerified, setSelectedVerified] = useState({});
  const [selectedCorrections, setSelectedCorrections] = useState({});
  const [selectedAdditions, setSelectedAdditions] = useState({});

  useEffect(() => {
    if (!isOpen) {
      setErrorMsg('');
      setPreview(null);
      setSelectedVerified({});
      setSelectedCorrections({});
      setSelectedAdditions({});
      setLoading(false);
      setApplying(false);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const hydratePreview = (data) => {
    setPreview(data);
    const vMap = {};
    (data.matched || []).forEach((m) => {
      vMap[m.ledgerEntry.ledgerId] = true;
    });
    const cMap = {};
    (data.different || []).forEach((m) => {
      cMap[m.ledgerEntry.ledgerId] = true;
    });
    const aMap = {};
    (data.statementOnly || []).forEach((s) => {
      aMap[s.rowId] = true;
    });
    setSelectedVerified(vMap);
    setSelectedCorrections(cMap);
    setSelectedAdditions(aMap);
  };

  const runPreview = async (filename, csvText) => {
    const token = getStoredToken();
    if (!token) return;
    setErrorMsg('');
    setLoading(true);
    try {
      const data = await previewStatementCsv(token, { filename, csvText });
      hydratePreview(data);
    } catch (err) {
      setErrorMsg(err.message || 'Could not parse statement CSV');
      setPreview(null);
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > MAX_STATEMENT_CSV_BYTES) {
      setErrorMsg('File exceeds 1 MB serverless limit. Please export a single month or trimmed CSV.');
      setPreview(null);
      return;
    }
    const text = await file.text();
    await runPreview(file.name, text);
  };

  const handleLoadDemoCsv = async () => {
    const token = getStoredToken();
    if (!token || loading) return;
    setErrorMsg('');
    setLoading(true);
    try {
      const sample = await fetchDemoStatementSample(token);
      await runPreview(sample.filename, sample.csvText);
    } catch (err) {
      setErrorMsg(err.message || 'Could not load demo CSV');
      setLoading(false);
    }
  };

  const handleApply = async () => {
    const token = getStoredToken();
    if (!token || !preview || applying) return;

    const verified = (preview.matched || [])
      .filter((m) => selectedVerified[m.ledgerEntry.ledgerId])
      .map((m) => ({
        ledgerId: m.ledgerEntry.ledgerId,
        rowVersion: m.ledgerEntry.rowVersion,
      }));

    const corrections = (preview.different || [])
      .filter((m) => selectedCorrections[m.ledgerEntry.ledgerId])
      .map((m) => ({
        ledgerId: m.ledgerEntry.ledgerId,
        rowVersion: m.ledgerEntry.rowVersion,
        amount: m.differences.includes('amount') ? m.statementRow.amount : undefined,
        date: m.differences.includes('date') ? m.statementRow.date : undefined,
      }));

    const additions = (preview.statementOnly || [])
      .filter((s) => selectedAdditions[s.rowId])
      .map((s) => ({
        rowId: s.rowId,
        createKey: `stmt-${preview.filename.slice(0, 20)}-${s.rowId}-${s.date}-${Math.round(s.amount * 100)}`.slice(0, 64),
        amount: s.amount,
        date: s.date,
        direction: s.direction,
        description: s.description,
      }));

    if (verified.length + corrections.length + additions.length === 0) {
      setErrorMsg('Select at least one row to approve and apply.');
      return;
    }

    setApplying(true);
    setErrorMsg('');
    try {
      const res = await applyStatementVerification(token, { verified, corrections, additions });
      await onApplied?.(res);
      onShowToast?.(
        `Statement applied: ${res.verifiedCount} verified, ${res.correctedCount} corrected, ${res.addedCount} added.`,
        'success',
      );
      onClose();
    } catch (err) {
      setErrorMsg(err.message || 'Could not apply statement verification');
    } finally {
      setApplying(false);
    }
  };

  const selectedCount =
    Object.values(selectedVerified).filter(Boolean).length +
    Object.values(selectedCorrections).filter(Boolean).length +
    Object.values(selectedAdditions).filter(Boolean).length;

  return (
    <div id="modal-statement-verify" className="modal-overlay active">
      <div className="modal-card statement-verify-card">
        <div className="modal-header">
          <h3>
            <FileSpreadsheet size={18} style={{ verticalAlign: 'text-bottom', marginRight: '0.4rem' }} />
            Verify Bank Statement (CSV)
          </h3>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
            <X />
          </button>
        </div>

        <p className="statement-limit-note">
          Matches uploaded CSV rows one-to-one against your ledger without auto-editing anything until you approve.
          Max <strong>1 MB</strong> / <strong>2,000 rows</strong> (Vercel serverless limit).
        </p>

        <div className="statement-upload-bar">
          <label className="btn btn-secondary statement-file-label">
            <Upload size={15} />
            <span>{loading ? 'Parsing…' : 'Choose CSV File'}</span>
            <input
              id="input-statement-csv"
              type="file"
              accept=".csv,text/csv"
              disabled={loading || applying}
              onChange={handleFileChange}
              hidden
            />
          </label>
          {demoEnabled && (
            <button
              type="button"
              id="btn-load-demo-csv"
              className="btn btn-primary"
              disabled={loading || applying}
              onClick={handleLoadDemoCsv}
            >
              Load Demo Statement CSV
            </button>
          )}
        </div>

        {errorMsg && (
          <div id="statement-error-banner" className="statement-error-banner" role="alert">
            <AlertTriangle size={15} /> <span>{errorMsg}</span>
          </div>
        )}

        {preview && (
          <div id="statement-preview-body" className="statement-preview-body">
            <div className="statement-summary-strip">
              <span>
                <strong>{preview.rowCount}</strong> parsed rows
              </span>
              <span className="st-pill st-matched">{preview.matched.length} Matched</span>
              <span className="st-pill st-different">{preview.different.length} Different</span>
              <span className="st-pill st-stmt-only">{preview.statementOnly.length} Statement-Only</span>
              <span className="st-pill st-ledger-only">{preview.ledgerOnly.length} Ledger-Only</span>
            </div>

            {preview.parseErrors.length > 0 && (
              <div className="statement-section">
                <h5>Skipped / Unreadable Rows ({preview.parseErrors.length})</h5>
                <ul className="statement-mini-list">
                  {preview.parseErrors.map((err) => (
                    <li key={err.lineNumber}>
                      Line {err.lineNumber}: {err.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {preview.matched.length > 0 && (
              <div className="statement-section">
                <h5>
                  <CheckCircle2 size={14} /> Matched — Mark as Verified ({preview.matched.length})
                </h5>
                {preview.matched.map((item) => {
                  const lid = item.ledgerEntry.ledgerId;
                  return (
                    <label key={lid} className="statement-match-row">
                      <input
                        type="checkbox"
                        checked={Boolean(selectedVerified[lid])}
                        onChange={(e) => setSelectedVerified((p) => ({ ...p, [lid]: e.target.checked }))}
                      />
                      <div className="statement-match-info">
                        <strong>{item.ledgerEntry.note || item.statementRow.description}</strong>
                        <span>
                          ₹{formatNumber(item.statementRow.amount)} · Ledger {formatDate(item.ledgerEntry.date)} vs
                          Statement {formatDate(item.statementRow.date)}
                          {item.dateGapDays > 0 ? ` (${item.dateGapDays}d posting gap)` : ''} · matched by{' '}
                          {item.matchedBy}
                        </span>
                      </div>
                    </label>
                  );
                })}
              </div>
            )}

            {preview.different.length > 0 && (
              <div className="statement-section">
                <h5>
                  <AlertTriangle size={14} /> Different — Approve Correction ({preview.different.length})
                </h5>
                {preview.different.map((item) => {
                  const lid = item.ledgerEntry.ledgerId;
                  return (
                    <label key={lid} className="statement-match-row statement-diff-row">
                      <input
                        type="checkbox"
                        checked={Boolean(selectedCorrections[lid])}
                        onChange={(e) => setSelectedCorrections((p) => ({ ...p, [lid]: e.target.checked }))}
                      />
                      <div className="statement-match-info">
                        <strong>{item.ledgerEntry.note || item.statementRow.description}</strong>
                        <span>
                          Ledger: ₹{formatNumber(item.ledgerEntry.amount)} ({formatDate(item.ledgerEntry.date)}) →
                          Statement: <strong>₹{formatNumber(item.statementRow.amount)}</strong> (
                          {formatDate(item.statementRow.date)}) · Diff: {item.differences.join(', ')}
                        </span>
                      </div>
                    </label>
                  );
                })}
              </div>
            )}

            {preview.statementOnly.length > 0 && (
              <div className="statement-section">
                <h5>Statement-Only — Add to Ledger &amp; Verify ({preview.statementOnly.length})</h5>
                {preview.statementOnly.map((row) => (
                  <label key={row.rowId} className="statement-match-row">
                    <input
                      type="checkbox"
                      checked={Boolean(selectedAdditions[row.rowId])}
                      onChange={(e) => setSelectedAdditions((p) => ({ ...p, [row.rowId]: e.target.checked }))}
                    />
                    <div className="statement-match-info">
                      <strong>{row.description}</strong>
                      <span>
                        {row.direction === 'credit' ? '+' : '-'}₹{formatNumber(row.amount)} on {formatDate(row.date)}
                        {row.reference ? ` · Ref ${row.reference}` : ''}
                      </span>
                    </div>
                  </label>
                ))}
              </div>
            )}

            {preview.ambiguous.length > 0 && (
              <div className="statement-section">
                <h5>Ambiguous Groups ({preview.ambiguous.length}) — Not Auto-Matched</h5>
                <p className="statement-hint">
                  Multiple look-alike entries found. Review manually in Transactions.
                </p>
              </div>
            )}

            {preview.ledgerOnly.length > 0 && (
              <div className="statement-section">
                <h5>Ledger-Only ({preview.ledgerOnly.length}) — Not in CSV</h5>
                <ul className="statement-mini-list">
                  {preview.ledgerOnly.slice(0, 6).map((entry) => (
                    <li key={entry.ledgerId}>
                      {formatDate(entry.date)} · {entry.note || entry.category} · ₹{formatNumber(entry.amount)}
                    </li>
                  ))}
                  {preview.ledgerOnly.length > 6 && (
                    <li>+{preview.ledgerOnly.length - 6} more ledger-only entries</li>
                  )}
                </ul>
              </div>
            )}
          </div>
        )}

        <div className="modal-actions" style={{ marginTop: '1rem' }}>
          <button type="button" className="btn btn-secondary" style={{ flex: 1 }} onClick={onClose}>
            Cancel
          </button>
          {preview && (
            <button
              type="button"
              id="btn-apply-statement"
              className="btn btn-primary"
              style={{ flex: 1.5 }}
              disabled={applying || selectedCount === 0}
              onClick={handleApply}
            >
              {applying ? 'Applying…' : `Approve & Apply (${selectedCount})`}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
