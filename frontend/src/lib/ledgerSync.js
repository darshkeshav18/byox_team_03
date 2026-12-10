const EDITABLE_FIELDS = [
  'amount', 'type', 'kind', 'accountId', 'bucket', 'category', 'date', 'note',
  'isRecurring', 'isInvestment', 'assetType',
];

export function canSyncLedger(user, token) {
  return Boolean(token && user && !user.isGuest);
}

export function ledgerRows(rows = []) {
  return rows.map((row) => ({ ...row, id: row.ledgerId || row.id }));
}

export function ledgerChanges(before, after) {
  if (before.some((row) => !row.ledgerId || !row.rowVersion)) {
    throw Object.assign(new Error('Please refresh MoneyWise before saving ledger changes.'), { status: 409 });
  }
  const current = new Map(before.map((row) => [row.ledgerId, row]));
  const remaining = new Set(after.map((row) => row.ledgerId));
  const rowRef = ({ ledgerId, rowVersion }) => ({ ledgerId, rowVersion });
  const creates = [];
  const edits = [];
  for (const row of after) {
    const original = current.get(row.ledgerId);
    if (!row.ledgerId) {
      creates.push({ key: row.id, expense: row });
    } else if (original && EDITABLE_FIELDS.some((field) => original[field] !== row[field])) {
      edits.push({ ...rowRef(original), expense: row });
    }
  }
  const deletes = before.filter((row) => !remaining.has(row.ledgerId)).map(rowRef);
  return { creates, edits, deletes };
}
