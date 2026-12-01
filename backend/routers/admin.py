"""Admin-protected aggregated analytics route (/api/admin/analytics)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Transaction, User, UserProfile
from backend.security import require_admin
from backend.services.budget_503020 import js_round

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/analytics")
def get_admin_analytics(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return platform analytics: totalUsers includes admins; metrics aggregate non-admins only."""
    all_users = db.query(User).all()
    total_users = len(all_users)
    non_admin_users = [u for u in all_users if not u.is_admin]
    non_admin_count = len(non_admin_users)
    admin_count = total_users - non_admin_count

    non_admin_ids = {u.id for u in non_admin_users}

    total_income = 0.0
    profession_counts: dict[str, int] = {}
    total_savings = 0.0
    total_expenses = 0.0
    category_spent: dict[str, float] = {}

    if non_admin_ids:
        profiles = db.query(UserProfile).filter(UserProfile.user_id.in_(non_admin_ids)).all()
        for prof in profiles:
            total_income += float(prof.income or 0)
            p_name = prof.profession or "Salaried"
            profession_counts[p_name] = profession_counts.get(p_name, 0) + 1

        txns = db.query(Transaction).filter(Transaction.user_id.in_(non_admin_ids)).all()
        for txn in txns:
            amt = float(txn.amount or 0)
            if txn.bucket == "Savings":
                total_savings += amt
            else:
                total_expenses += amt
                cat = txn.category or "Uncategorized"
                category_spent[cat] = category_spent.get(cat, 0.0) + amt

    avg_income = js_round(total_income / non_admin_count) if non_admin_count > 0 else 0
    top_categories = sorted(
        ({"category": k, "amount": round(v, 2)} for k, v in category_spent.items()),
        key=lambda item: item["amount"],
        reverse=True,
    )[:5]

    return {
        "totalUsers": total_users,
        "adminCount": admin_count,
        "nonAdminCount": non_admin_count,
        "avgIncome": avg_income,
        "totalExpenses": round(total_expenses, 2),
        "totalSavings": round(total_savings, 2),
        "professionSplit": profession_counts,
        "topCategories": top_categories,
    }
