"""Run constrained SQL against an isolated, owner-only, in-memory snapshot."""

import re
import sqlite3
from datetime import date, timedelta
from math import isfinite
from time import monotonic

from sqlalchemy import select
from sqlglot import exp, parse
from sqlglot.errors import SqlglotError

from backend.models import SavingsGoal, Subscription, Transaction, UserProfile
from backend.services.chat.category_matching import merchant_label
from backend.services.chat.chat_logic import rupees, safe_label

SCHEMA = {
    "my_transactions": "amount_inr REAL, direction TEXT, bucket TEXT, category TEXT, merchant_label TEXT, "
    "txn_date TEXT, txn_month TEXT, txn_week_start TEXT, txn_year INTEGER, is_recurring INTEGER",
    "my_subscriptions": "name TEXT, cost_inr REAL, billing_day INTEGER, last_used_date TEXT",
    "my_goals": "name TEXT, target_inr REAL, linked_split_percent INTEGER, created_date TEXT",
    "my_budget_profile": "base_income_inr REAL, needs_percent INTEGER, wants_percent INTEGER, savings_percent INTEGER",
}
MAX_ROWS = 20
MAX_SNAPSHOT = 5000
FUNCTIONS = {"count", "sum", "avg", "min", "max", "round", "lower", "upper", "abs", "coalesce", "nullif"}
NODES = {
    exp.Select, exp.From, exp.Table, exp.Identifier, exp.Column, exp.Star, exp.Alias, exp.Where,
    exp.Group, exp.Having, exp.Order, exp.Ordered, exp.Limit, exp.Literal, exp.Null, exp.Distinct,
    exp.And, exp.Or, exp.Not, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Is, exp.Like,
    exp.ILike, exp.In, exp.Between, exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Neg, exp.Paren,
    exp.With, exp.CTE, exp.TableAlias, exp.Case, exp.If,
}


class SqlRejected(ValueError):
    """A fixed rejection code suitable for a model repair prompt or metadata."""


def validate_sql(raw):
    if not isinstance(raw, str) or len(raw) > 2000 or ";" in raw or not raw.strip() or "\x00" in raw:
        raise SqlRejected("invalid_statement")
    try:
        statements = parse(raw, read="postgres")
    except (SqlglotError, RecursionError):
        raise SqlRejected("parse_error") from None
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise SqlRejected("select_required")
    query = statements[0]
    nodes = list(query.walk())
    ctes = list(query.find_all(exp.CTE))
    if len(nodes) > 180 or len(ctes) > 2:
        raise SqlRejected("query_too_complex")
    aliases = {cte.alias for cte in ctes}
    if aliases & SCHEMA.keys() or len(aliases) != len(ctes):
        raise SqlRejected("invalid_cte")
    views = set()
    for node in nodes:
        if node.comments:
            raise SqlRejected("comments_forbidden")
        if isinstance(node, exp.Func) and type(node) not in NODES:
            if node.sql_name().lower() not in FUNCTIONS:
                raise SqlRejected("function_forbidden")
        elif type(node) not in NODES:
            raise SqlRejected("syntax_forbidden")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise SqlRejected("recursive_cte")
        if isinstance(node, exp.Select) and not node.args.get("group"):
            projections = [item.unalias() for item in node.expressions]
            has_aggregate = any(item.find(exp.AggFunc) for item in projections)
            if has_aggregate and any(
                not item.find(exp.AggFunc) and (isinstance(item, exp.Star) or item.find(exp.Column))
                for item in projections
            ):
                raise SqlRejected("group_required")
        if isinstance(node, exp.Identifier) and not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,62}", node.name):
            raise SqlRejected("invalid_identifier")
        if isinstance(node, exp.Table):
            if node.db or node.catalog or not isinstance(node.this, exp.Identifier):
                raise SqlRejected("qualified_table")
            if node.name in SCHEMA:
                views.add(node.name)
            elif node.name not in aliases:
                raise SqlRejected("view_forbidden")
        if isinstance(node, exp.In) and node.args.get("query") is not None:
            raise SqlRejected("subquery_forbidden")
        if isinstance(node, exp.Limit):
            limit = node.expression
            if not isinstance(limit, exp.Literal) or not limit.is_int or not 1 <= int(limit.this) <= MAX_ROWS:
                raise SqlRejected("invalid_limit")
    if not views:
        raise SqlRejected("view_required")
    return query.limit(MAX_ROWS) if query.args.get("limit") is None else query, sorted(views)


def _owner_rows(db, model, owner):
    query = select(model).where(model.user_id == owner).limit(MAX_SNAPSHOT + 1)
    if model is Transaction:
        query = query.where(Transaction.is_investment.is_(False))
    rows = db.scalars(query).all()
    if len(rows) > MAX_SNAPSHOT:
        raise SqlRejected("snapshot_limit")
    return rows


def _transactions(db, owner, today):
    for row in _owner_rows(db, Transaction, owner):
        try:
            day = date.fromisoformat(row.txn_date)
        except ValueError:
            continue
        if day > today or row.txn_type not in {"credit", "debit"}:
            continue
        label = merchant_label(row)
        yield (row.amount, row.txn_type, safe_label(row.bucket), safe_label(row.category),
               safe_label(label) if label else None, day.isoformat(), day.isoformat()[:7],
               (day - timedelta(days=day.weekday())).isoformat(), day.year, int(row.is_recurring))


def _snapshot_rows(db, owner, view, today):
    if view == "my_transactions":
        yield from _transactions(db, owner, today)
    elif view == "my_subscriptions":
        for row in _owner_rows(db, Subscription, owner):
            yield safe_label(row.name), row.cost, row.billing_date, row.last_used_date
    elif view == "my_goals":
        for row in _owner_rows(db, SavingsGoal, owner):
            yield safe_label(row.name), row.target, row.linked_split_percent, row.created_date
    elif view == "my_budget_profile":
        for row in _owner_rows(db, UserProfile, owner):
            yield row.income, row.needs_split, row.wants_split, row.savings_split


def execute_sql(db, owner, raw, today, deadline, *, disclose=False):
    query, views = validate_sql(raw)
    sql = query.sql(dialect="sqlite")
    connection = sqlite3.connect(":memory:")
    try:
        connection.enable_load_extension(False)
        connection.execute("PRAGMA trusted_schema = OFF")
        for view in views:
            schema = SCHEMA[view]
            connection.execute(f"CREATE TABLE {view} ({schema})")
            params = ", ".join("?" for _ in schema.split(","))
            connection.executemany(f"INSERT INTO {view} VALUES ({params})", _snapshot_rows(db, owner, view, today))
        connection.execute("PRAGMA query_only = ON")

        def authorize(action, name, detail, database, source):
            allowed = (action == sqlite3.SQLITE_SELECT
                       or action == sqlite3.SQLITE_READ and name in views and database in {"main", None}
                       or action == sqlite3.SQLITE_FUNCTION and detail in FUNCTIONS)
            return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

        connection.set_authorizer(authorize)
        cutoff = min(deadline, monotonic() + 0.25)
        if monotonic() >= cutoff:
            raise SqlRejected("query_timeout")
        connection.set_progress_handler(lambda: int(monotonic() >= cutoff), 1000)
        cursor = connection.execute(sql)
        rows = cursor.fetchmany(MAX_ROWS)
        columns = [item[0] for item in cursor.description]
        total = len(rows)
        if len(rows) == int(query.args["limit"].expression.this):
            uncapped = query.copy()
            uncapped.set("limit", None)
            total = connection.execute(
                f'SELECT COUNT(*) FROM ({uncapped.sql(dialect="sqlite")}) AS result_rows'
            ).fetchone()[0]
    except (sqlite3.Error, SqlglotError, OverflowError):
        raise SqlRejected("execution_failed") from None
    finally:
        connection.close()
    return render_sql(columns, rows, views, sql if disclose else None, total=total)


def render_sql(columns, rows, views, disclosure, *, total=None):
    def display(column, value):
        if value is None:
            return "—"
        money = re.search(r"\b(?:amount_inr|cost_inr|target_inr|base_income_inr)\b|_inr$", column)
        if isinstance(value, (float, int)) and not isfinite(value):
            return "—"
        if money and isinstance(value, (float, int)):
            return rupees(value)
        return str(value)[:100]

    result = [[display(column, value) for column, value in zip(columns, row, strict=True)] for row in rows]
    if not result or result == [["—"]]:
        reply = "I found no matching data."
    elif len(result) == 1 and len(columns) == 1 and total in (None, 1):
        reply = f"The result is {result[0][0]}."
    else:
        reply = f"Showing {len(result)} of {len(result) if total is None else total} rows."
    if "my_transactions" in views:
        reply += " Merchant coverage may be partial."
    response = {"reply": reply, "toolsUsed": ["sql"], "_row_count": len(rows)}
    if result and (len(result) > 1 or len(columns) > 1 or total not in (None, 1)):
        response["sqlResult"] = {"columns": columns, "rows": result}
    if disclosure:
        response["sqlDisclosure"] = {"query": disclosure, "views": views}
    return response
