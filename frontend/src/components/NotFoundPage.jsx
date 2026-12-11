import React from 'react';
import { ArrowLeft, Compass } from 'lucide-react';

export default function NotFoundPage({ pathname = '/', onGoHome }) {
  return (
    <div id="not-found-page" className="legal-page-shell">
      <div className="card status-page-card">
        <div className="status-page-icon" aria-hidden="true">
          <Compass size={28} />
        </div>
        <span className="status-code-pill">404 · Page Not Found</span>
        <h2>We couldn&apos;t find <code>{pathname}</code></h2>
        <p>
          The page you requested may have moved or does not exist in MoneyWise. Return to your dashboard or sign-in
          screen safely.
        </p>
        <button type="button" id="btn-404-home" className="btn btn-primary" onClick={onGoHome}>
          <ArrowLeft size={16} /> Return to Dashboard
        </button>
      </div>
    </div>
  );
}
