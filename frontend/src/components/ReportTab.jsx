import React, { useMemo, useState } from 'react';
import { Award, Download, Presentation, Printer } from 'lucide-react';
import { buildAbsoluteReportUrl, issueReportDownloadToken } from '../lib/api.js';
import { computeMonthlyAudit, formatNumber } from '../lib/budgetMath.js';
import TourTooltip from './TourTooltip.jsx';

export default function ReportTab({
  profile,
  expenses,
  accounts = [],
  user,
  token,
  onShowToast,
  activeTourStep,
  onDismissTourStep,
}) {
  const [downloadingKind, setDownloadingKind] = useState('');

  const audit = useMemo(() => computeMonthlyAudit(profile, expenses, null, accounts), [profile, expenses, accounts]);
  const monthLabel = useMemo(
    () => new Date().toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }),
    [],
  );

  const stampStyles = useMemo(() => {
    if (audit.status === 'NON-COMPLIANT') {
      return {
        color: 'var(--color-danger)',
        borderColor: 'var(--color-danger)',
        backgroundColor: 'rgba(239, 68, 68, 0.1)',
      };
    }
    if (audit.status === 'WARNING') {
      return {
        color: 'var(--color-warning)',
        borderColor: 'var(--color-warning)',
        backgroundColor: 'rgba(249, 115, 22, 0.1)',
      };
    }
    return {
      color: 'var(--color-success)',
      borderColor: 'var(--color-success)',
      backgroundColor: 'rgba(163, 230, 53, 0.1)',
    };
  }, [audit.status]);

  const handleServerExport = async (kind) => {
    if (user?.isGuest || !token) {
      onShowToast('Sign in to download server PDF/PPTX, or use Print / Save PDF offline.', 'info');
      return;
    }

    setDownloadingKind(kind);
    try {
      const { dl_token: dlToken } = await issueReportDownloadToken(token);
      const absoluteUrl = buildAbsoluteReportUrl(kind, dlToken);
      window.open(absoluteUrl, '_blank');
      onShowToast(
        kind === 'pptx' ? 'Downloading PowerPoint report...' : 'Downloading personal wealth audit PDF...',
        'success',
      );
    } catch (err) {
      onShowToast(err.message || `Failed to export ${kind.toUpperCase()}`, 'danger');
    } finally {
      setDownloadingKind('');
    }
  };

  return (
    <div id="tab-report" className="tab-content active">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
        <h3>Monthly Wealth Audit</h3>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-secondary" onClick={() => window.print()}>
            <Printer style={{ width: '16px' }} /> Print / Save PDF
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={downloadingKind === 'pptx'}
            onClick={() => handleServerExport('pptx')}
          >
            <Presentation style={{ width: '16px' }} /> Export PPTX
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={downloadingKind === 'pdf'}
            onClick={() => handleServerExport('pdf')}
          >
            <Download style={{ width: '16px' }} /> Export PDF
          </button>
        </div>
      </div>

      <div className="report-frame has-tour-tooltip" id="monthly-report-frame">
        <TourTooltip step={8} activeTourStep={activeTourStep} onDismiss={onDismissTourStep} />
        <div className="report-header">
          <div>
            <h2 style={{ fontSize: '1.75rem', color: 'var(--text-primary)', marginBottom: '0.25rem' }}>
              MoneyWise Personal Financial Statement
            </h2>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }} id="report-month-title">
              Audit Period: {monthLabel}
            </p>
          </div>
          <div className="report-stamp" id="report-compliance-stamp" style={stampStyles}>
            {audit.status}
          </div>
        </div>

        <div className="report-summary-boxes">
          <div className="report-box">
            <div className="report-box-title">MONTHLY INCOME</div>
            <div className="report-box-value" id="report-income">
              ₹{formatNumber(audit.effectiveIncome)}
            </div>
          </div>
          <div className="report-box">
            <div className="report-box-title">CONSUMED OUTFLOW (NEEDS+WANTS)</div>
            <div className="report-box-value" id="report-spent" style={{ color: 'var(--color-wants)' }}>
              ₹{formatNumber(audit.totalSpent)}
            </div>
          </div>
          <div className="report-box">
            <div className="report-box-title">SAVED CAPITAL (SAVINGS)</div>
            <div className="report-box-value" id="report-saved" style={{ color: 'var(--color-needs)' }}>
              ₹{formatNumber(audit.totalSaved)}
            </div>
          </div>
        </div>

        <div className="comparison-table-wrapper">
          <h3>Allocation Split Compliance Analysis</h3>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Budget Category</th>
                  <th>Target Split</th>
                  <th>Target Budget</th>
                  <th>Actual Spent</th>
                  <th>Actual Split %</th>
                  <th>Variance Status</th>
                </tr>
              </thead>
              <tbody id="report-comparison-tbody">
                {audit.rows.map((row) => (
                  <tr key={row.bucket}>
                    <td data-label="Budget Category" style={{ fontWeight: 600 }}>
                      {row.bucket}
                    </td>
                    <td data-label="Target Split">{row.targetSplit}%</td>
                    <td data-label="Target Budget">₹{formatNumber(row.targetAmt)}</td>
                    <td data-label="Actual Spent" style={{ fontWeight: 700 }}>
                      ₹{formatNumber(row.actualAmt)}
                    </td>
                    <td data-label="Actual Split %">{row.actualPct}%</td>
                    <td data-label="Variance Status" style={{ color: row.color, fontWeight: 700 }}>
                      {row.statusText}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <h3>Strategic Wealth Recommendation</h3>
          <div
            className="card"
            style={{ background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)', padding: '1.25rem' }}
          >
            <h4
              style={{ marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}
              id="report-rec-title"
            >
              <Award style={{ color: 'var(--color-success)' }} /> Compliance Score: {audit.score}/100
            </h4>
            <p id="report-rec-paragraph" style={{ fontSize: '0.9rem', lineHeight: 1.5, color: 'var(--text-secondary)' }}>
              {audit.recommendation}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
