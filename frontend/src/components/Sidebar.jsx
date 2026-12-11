import React from 'react';
import {
  Award,
  Bug,
  CalendarRange,
  Landmark,
  LayoutDashboard,
  LogOut,
  Moon,
  PieChart,
  Receipt,
  Settings,
  Sun,
  Target,
  TrendingUp,
  X,
} from 'lucide-react';
import MwLogoIcon from './MwLogoIcon.jsx';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'expenses', label: 'Transactions', icon: Receipt },
  { id: 'accounts', label: 'Accounts', icon: Landmark },
  { id: 'subscriptions', label: 'Subscriptions', icon: CalendarRange },
  { id: 'goals', label: 'Savings Goals', icon: Target },
  { id: 'investments', label: 'Investments', icon: TrendingUp },
  { id: 'insights', label: 'Spend Analytics', icon: PieChart },
  { id: 'report', label: 'Monthly Audit', icon: Award },
  { id: 'chat', label: 'AI Assistant', icon: MwLogoIcon },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({
  activeTab,
  onSelectTab,
  isOpen,
  onClose,
  username,
  profession,
  darkMode,
  onToggleTheme,
  onLogout,
  onOpenBugReport,
  onNavigate,
}) {
  const initials = username ? username.substring(0, 2).toUpperCase() : 'MW';

  return (
    <aside id="app-sidebar" className={`sidebar ${isOpen ? 'active' : ''}`}>
      <div className="sidebar-header">
        <div className="brand-section">
          <div className="brand-icon">MW</div>
          <h2>MoneyWise</h2>
        </div>
        <button type="button" className="btn-icon mobile-close-btn" onClick={onClose}>
          <X />
        </button>
      </div>

      <nav className="sidebar-nav">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
          <a
            key={id}
            id={`nav-${id}`}
            className={`sidebar-link ${activeTab === id ? 'active' : ''}`}
            onClick={() => onSelectTab(id)}
          >
            <Icon />
            <span>{label}</span>
          </a>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="user-profile-badge">
          <div className="user-avatar-circle" id="sidebar-avatar-initials">
            {initials}
          </div>
          <div className="user-info-text">
            <span className="user-display-name" id="sidebar-user-name">
              {username || 'Guest User'}
            </span>
            <span className="user-display-profession" id="sidebar-user-profession">
              {profession || 'Salaried'}
            </span>
          </div>
        </div>
        <div className="footer-actions">
          <button type="button" className="btn-icon" onClick={onToggleTheme} title="Toggle Theme">
            {darkMode ? <Sun id="theme-toggle-icon-sidebar" /> : <Moon id="theme-toggle-icon-sidebar" />}
          </button>
          {onOpenBugReport && (
            <button
              type="button"
              id="btn-sidebar-bug-report"
              className="btn-icon"
              onClick={onOpenBugReport}
              title="Report a Bug"
              aria-label="Report a Bug"
            >
              <Bug />
            </button>
          )}
          <button type="button" className="btn-icon" onClick={onLogout} title="Logout">
            <LogOut />
          </button>
        </div>
        {onNavigate && (
          <div className="sidebar-legal-links">
            <a
              href="/privacy"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/privacy');
              }}
            >
              Privacy
            </a>
            <span>·</span>
            <a
              href="/terms"
              onClick={(e) => {
                e.preventDefault();
                onNavigate('/terms');
              }}
            >
              Terms
            </a>
          </div>
        )}
      </div>
    </aside>
  );
}
