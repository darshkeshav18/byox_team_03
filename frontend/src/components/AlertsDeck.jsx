import React from 'react';
import { AlertOctagon, AlertTriangle, Bell, HelpCircle, Info } from 'lucide-react';
import { formatNumber, ordinalSuffixOf } from '../lib/budgetMath.js';

export default function AlertsDeck({ alerts, onUncategorizedClick }) {
  return (
    <div id="alerts-banner-container">
      {alerts.map((alert, idx) => {
        if (alert.kind === 'uncategorized') {
          return (
            <div
              key={`uncat-${idx}`}
              className="alert-card alert-card-warning"
              style={{
                cursor: 'pointer',
                borderColor: 'var(--color-wants)',
                background: 'rgba(244, 63, 94, 0.08)',
              }}
              onClick={onUncategorizedClick}
            >
              <HelpCircle size={20} style={{ color: 'var(--color-wants)' }} />
              <div className="alert-card-content">
                <strong>Uncategorized Spend:</strong> You have {alert.count} transaction(s) requiring allocation. Tap here to categorize.
              </div>
            </div>
          );
        }

        if (alert.kind === 'threshold') {
          const Icon =
            alert.icon === 'alert-octagon'
              ? AlertOctagon
              : alert.icon === 'alert-triangle'
              ? AlertTriangle
              : Info;

          let content;
          if (alert.pct === 100) {
            content = alert.isMidMonth ? (
              <>
                <strong>Critical!</strong> You&apos;ve spent 100% of your {alert.bucket} budget — it&apos;s only the{' '}
                {ordinalSuffixOf(alert.dayOfMonth)}!
              </>
            ) : (
              <>
                <strong>Depleted:</strong> Your monthly budget for {alert.bucket} is fully exhausted.
              </>
            );
          } else if (alert.pct >= 90) {
            content = (
              <>
                <strong>Critical:</strong> Your monthly budget for {alert.bucket} has reached {alert.pct}% capacity.
              </>
            );
          } else if (alert.pct >= 70) {
            content = (
              <>
                <strong>Warning:</strong> Your monthly budget for {alert.bucket} has reached {alert.pct}% capacity.
              </>
            );
          } else if (alert.pct === 50) {
            content = (
              <>
                <strong>Warning:</strong> Your monthly budget for {alert.bucket} is halfway spent (50% capacity).
              </>
            );
          } else {
            content = (
              <>
                <strong>Notice:</strong> Your monthly budget for {alert.bucket} has reached 30% capacity.
              </>
            );
          }

          return (
            <div key={`thresh-${alert.bucket}-${idx}`} className={`alert-card alert-card-${alert.severity}`}>
              <Icon size={20} />
              <div className="alert-card-content">{content}</div>
            </div>
          );
        }

        if (alert.kind === 'renewal') {
          return (
            <div key={`ren-${alert.name}-${idx}`} className="alert-card alert-card-info">
              <Bell size={20} />
              <div className="alert-card-content">
                <strong>Bill Due:</strong> {alert.name} (₹{formatNumber(alert.cost)}) renews in {alert.daysLeft} days.
              </div>
            </div>
          );
        }

        return null;
      })}
    </div>
  );
}
