"""Build synthetic ledger create operations for integration fixtures."""


def ledger_creates(expenses):
    return {
        "creates": [
            {"key": f"fixture-{index}", "expense": expense}
            for index, expense in enumerate(expenses)
        ],
    }


def seed_user_data(client, path, *, json, headers):
    payload = {**json}
    if "expenses" in payload:
        payload["ledgerChanges"] = ledger_creates(payload.pop("expenses"))
    return client.post(path, json=payload, headers=headers)
