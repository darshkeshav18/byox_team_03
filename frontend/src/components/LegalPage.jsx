import React from 'react';
import { ArrowLeft, FileText, Shield } from 'lucide-react';

export default function LegalPage({ type = 'privacy', onBack }) {
  const isPrivacy = type !== 'terms';

  return (
    <div className="legal-page-shell">
      <div className="card legal-card">
        <div className="legal-header">
          <div className="legal-brand">
            <div className="brand-icon">MW</div>
            <div>
              <h1>{isPrivacy ? 'Privacy Policy' : 'Terms & Conditions'}</h1>
              <p>MoneyWise Personal Wealth Engine · Effective December 2026</p>
            </div>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onBack}>
            <ArrowLeft size={16} /> Back to MoneyWise
          </button>
        </div>

        {isPrivacy ? (
          <div className="legal-body">
            <section>
              <h3>
                <Shield size={16} /> 1. Data We Process
              </h3>
              <p>
                MoneyWise stores the profile, accounts, budget allocations, transactions, subscriptions, goals, merchant
                memory, and bug reports you explicitly submit. In Guest Mode, all financial records stay locally inside
                your browser&apos;s <code>localStorage</code> with no server uploads.
              </p>
            </section>
            <section>
              <h3>2. Bank Captures &amp; Masked Account Identifiers</h3>
              <p>
                If you enable the optional Android companion SMS/notification listener, capture text is parsed on the
                MoneyWise backend solely to log transactions and resolve your accounts using only bank keywords and masked
                last-4 digits. Full card or bank account numbers are never stored or sent to external LLM providers.
              </p>
            </section>
            <section>
              <h3>3. Optional AI Assistant</h3>
              <p>
                Signed-in AI Assistant usage requires explicit consent and never shares account balances, last-4 digits,
                or raw SMS text with third-party model providers.
              </p>
            </section>
            <section>
              <h3>4. Cookies, Authentication &amp; Deletion</h3>
              <p>
                MoneyWise does not set third-party advertising or cross-site tracking cookies. Signed-in sessions use an
                encrypted Bearer JWT. You can clear your account records anytime via Settings → Clear All Data.
              </p>
            </section>
          </div>
        ) : (
          <div className="legal-body">
            <section>
              <h3>
                <FileText size={16} /> 1. Informational Use Only
              </h3>
              <p>
                MoneyWise provides personal budgeting allocations, Financial Health Scores, and multi-account ledger
                tracking for informational and educational use only. Nothing inside the app constitutes certified
                financial, tax, or investment advice.
              </p>
            </section>
            <section>
              <h3>2. Account Security &amp; Acceptable Use</h3>
              <p>
                You are responsible for keeping your password private and using only data you are authorized to access.
                Automated credential stuffing, scraping, or abusing rate-limited endpoints is prohibited.
              </p>
            </section>
            <section>
              <h3>3. Availability &amp; Exports</h3>
              <p>
                MoneyWise is provided as-is. You retain ownership of your transaction data and can export monthly PDF or
                PPTX summaries at any time.
              </p>
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
