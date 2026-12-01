import React from 'react';
import { LayoutDashboard, PieChart, Receipt, Settings } from 'lucide-react';

const MOBILE_TABS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'expenses', label: 'Ledger', icon: Receipt },
  { id: 'insights', label: 'Analytics', icon: PieChart },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function MobileNavBar({ activeTab, onSelectTab }) {
  return (
    <div className="mobile-nav-bar">
      {MOBILE_TABS.map(({ id, label, icon: Icon }) => (
        <a
          key={id}
          id={`mob-nav-${id}`}
          className={`mobile-nav-item ${activeTab === id ? 'active' : ''}`}
          onClick={() => onSelectTab(id)}
        >
          <Icon size={20} />
          <span>{label}</span>
        </a>
      ))}
    </div>
  );
}
