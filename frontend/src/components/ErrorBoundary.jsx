import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, message: error?.message || 'An unexpected rendering error occurred.' };
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    return (
      <div id="app-error-boundary" className="legal-page-shell">
        <div className="card status-page-card" role="alert">
          <div className="status-page-icon error" aria-hidden="true">
            <AlertTriangle size={28} />
          </div>
          <span className="status-code-pill">Something went wrong</span>
          <h2>MoneyWise hit an unexpected display error</h2>
          <p>{this.state.message}</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => window.location.assign('/')}
          >
            <RotateCcw size={16} /> Reload MoneyWise
          </button>
        </div>
      </div>
    );
  }
}
