import React from 'react';
import { LayoutDashboard, PieChart, Receipt } from 'lucide-react';
import MwLogoIcon from './MwLogoIcon.jsx';

const MOBILE_TABS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'expenses', label: 'Ledger', icon: Receipt },
  { id: 'insights', label: 'Analytics', icon: PieChart },
  { id: 'chat', label: 'AI Assistant', icon: MwLogoIcon },
];

export default function MobileNavBar({ activeTab, onSelectTab }) {
  return (
    <div className="mobile-nav-bar">
      {MOBILE_TABS.map(({ id, label, icon: Icon }) => (
        <button
          key={id}
          type="button"
          id={`mob-nav-${id}`}
          className={`mobile-nav-item ${activeTab === id ? 'active' : ''}`}
          onClick={() => onSelectTab(id)}
        >
          <Icon />
          <span>{label}</span>
        </button>
      ))}
    </div>
  );
}
