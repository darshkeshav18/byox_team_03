import React from 'react';

/**
 * Small circular "MW" logo icon matching the AI Assistant mockup tab icon.
 */
export default function MwLogoIcon({ className = 'mw-nav-badge' }) {
  return (
    <span className={className} aria-hidden="true">
      MW
    </span>
  );
}
