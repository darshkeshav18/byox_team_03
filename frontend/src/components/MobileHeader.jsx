import React from 'react';
import { Bell, Menu } from 'lucide-react';

export default function MobileHeader({ onOpenSidebar, onBellClick, username, onOpenSettings }) {
  const initials = username ? username.substring(0, 2).toUpperCase() : 'MW';

  return (
    <header className="mobile-top-header">
      <button type="button" className="btn-icon hamburger-menu-btn" onClick={onOpenSidebar}>
        <Menu size={20} />
      </button>
      <div className="mobile-brand">
        <div className="brand-icon">MW</div>
        <h2>MoneyWise</h2>
      </div>
      <div className="mobile-profile-actions">
        <button type="button" className="btn-icon notification-bell-btn" onClick={onBellClick}>
          <Bell size={20} />
        </button>
        <div className="mobile-avatar-circle" id="mobile-avatar-initials" onClick={onOpenSettings}>
          {initials}
        </div>
      </div>
    </header>
  );
}
