import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { CategoryEditCard } from '../../components/ChatTab.jsx';

const item = {
  actionId: 'preview-1', ledgerId: 'expense-1', merchant: '<img src=x onerror=alert(1)>',
  amount: 850, date: '2026-12-08', oldBucket: 'Needs', oldCategory: 'Groceries',
  newBucket: 'Wants', newCategory: 'Other Wants', usesDefault: true,
};

function card(kind, active = true) {
  return renderToStaticMarkup(React.createElement(CategoryEditCard, {
    edit: { kind, items: [item] }, active, busy: false, onAction: () => {},
  }));
}

describe('category edit preview', () => {
  it('shows the exact change and keeps merchant text inert', () => {
    const html = card('preview');
    expect(html).toContain('Confirm change');
    expect(html).toContain('Cancel');
    expect(html).toContain('Other Wants');
    expect(html).toContain('default subcategory');
    expect(html).toContain('850.00');
    expect(html).toContain('&lt;img');
    expect(html).not.toContain('<img');
  });

  it('requires selection before confirming and removes old controls', () => {
    expect(card('choose')).toContain('Choose this expense');
    expect(card('choose')).not.toContain('Confirm change');
    expect(card('preview', false)).not.toContain('<button');
  });
});
