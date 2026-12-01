import React from 'react';
import { AlertTriangle, CheckCircle, Info, XCircle } from 'lucide-react';

export default function ToastContainer({ toasts }) {
  return (
    <div id="toast-container">
      {toasts.map((t) => {
        let Icon = Info;
        if (t.type === 'success') Icon = CheckCircle;
        else if (t.type === 'warning') Icon = AlertTriangle;
        else if (t.type === 'danger') Icon = XCircle;

        return (
          <div key={t.id} className={`toast toast-${t.type}`}>
            <Icon size={18} />
            <span>{t.message}</span>
          </div>
        );
      })}
    </div>
  );
}
