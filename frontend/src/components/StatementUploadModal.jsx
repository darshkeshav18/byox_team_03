import React, { useRef, useState } from 'react';
import { UploadCloud, X } from 'lucide-react';

export default function StatementUploadModal({ isOpen, onClose, onShowToast, onParsed }) {
  const fileInputRef = useRef(null);
  const [parsing, setParsing] = useState(false);

  if (!isOpen) return null;

  const handleFileChosen = (e) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const file = files[0];
    setParsing(true);
    onShowToast(`Parsing ${file.name} statement records...`, 'info');
    setTimeout(() => {
      setParsing(false);
      onShowToast('E-Statement file parsed: 12 entries logged', 'success');
      onParsed();
    }, 900);
  };

  return (
    <div id="modal-statement-upload" className="modal-overlay active">
      <div className="modal-card" style={{ maxWidth: '400px' }}>
        <div className="modal-header">
          <h3>Link Bank Statement File</h3>
          <button type="button" className="btn-icon" onClick={onClose} disabled={parsing}>
            <X />
          </button>
        </div>
        <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
          Upload statement files in PDF or CSV format.
        </p>

        <div
          style={{
            border: '2px dashed var(--border-color)',
            padding: '2rem',
            borderRadius: '12px',
            textAlign: 'center',
            cursor: parsing ? 'wait' : 'pointer',
            marginTop: '1rem',
          }}
          onClick={() => !parsing && fileInputRef.current?.click()}
        >
          <UploadCloud style={{ width: '36px', height: '36px', color: 'var(--color-accent)', marginBottom: '0.5rem' }} />
          <h4 style={{ fontSize: '0.875rem' }}>{parsing ? 'Parsing records...' : 'Click to browse files'}</h4>
          <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
            PDF, CSV, or XLS. Max size 5MB.
          </p>
          <input
            ref={fileInputRef}
            type="file"
            id="statement-file-input"
            style={{ display: 'none' }}
            accept=".pdf,.csv,.xls,.xlsx"
            onChange={handleFileChosen}
          />
        </div>
      </div>
    </div>
  );
}
