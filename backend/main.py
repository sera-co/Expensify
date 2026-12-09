import calendar
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from datetime import date as DateType
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import create_access_token, get_current_user, hash_password, verify_password
from database import Base, ExpenseRecord, UserRecord, engine, get_db


class Expense(BaseModel):
    category: str = Field(min_length=1)
    amount: float = Field(gt=0)  # reject 0 and negative amounts
    description: Optional[str] = None
    date: Optional[DateType] = None


class DateRequest(BaseModel):
    target_date: Optional[DateType] = None


def _clean_username(value: str) -> str:
    return value.strip().lower()


class RegisterRequest(BaseModel):
    username: str = Field(max_length=50)
    # bcrypt only uses the first 72 bytes, so cap the length
    password: str = Field(min_length=6, max_length=72)

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str) -> str:
        v = _clean_username(v)
        if len(v) < 3:
            raise ValueError("Username must be at least 3 characters")
        return v


class LoginRequest(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def clean(cls, v: str) -> str:
        return _clean_username(v)


app = FastAPI(title="Smart Expense Tracker")

# Create tables on startup if they don't exist yet
Base.metadata.create_all(bind=engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------ HELPERS ------------------

def category_totals(db: Session, user_id: int, start: date, end: date) -> dict:
    """Sum of this user's amounts per category for start <= date <= end."""
    rows = db.execute(
        select(ExpenseRecord.category, func.sum(ExpenseRecord.amount))
        .where(
            ExpenseRecord.user_id == user_id,
            ExpenseRecord.date >= start,
            ExpenseRecord.date <= end,
        )
        .group_by(ExpenseRecord.category)
    ).all()
    totals = defaultdict(float)
    for category, amount in rows:
        totals[category] = amount or 0.0
    return totals


def _expense_total(db: Session, user_id: int, start: date, end: date) -> float:
    return db.scalar(
        select(func.coalesce(func.sum(ExpenseRecord.amount), 0.0)).where(
            ExpenseRecord.user_id == user_id,
            ExpenseRecord.date >= start,
            ExpenseRecord.date <= end,
        )
    ) or 0.0


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def token_response(user: UserRecord) -> dict:
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "username": user.username,
    }


# ------------------ AUTH ROUTES ------------------

@app.post("/register", status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.scalar(select(UserRecord).where(UserRecord.username == data.username)):
        raise HTTPException(status_code=409, detail="That username is already taken")
    user = UserRecord(username=data.username, password_hash=hash_password(data.password))
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="That username is already taken")
    return token_response(user)


@app.post("/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(UserRecord).where(UserRecord.username == data.username))
    # Same message for unknown user and wrong password so usernames can't be probed
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return token_response(user)


@app.get("/me")
def me(user: UserRecord = Depends(get_current_user)):
    return {"id": user.id, "username": user.username}


# ------------------ EXPENSE ROUTES (all require login) ------------------

@app.post("/add-expense")
def add_expense(
    expense: Expense,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    try:
        record = ExpenseRecord(
            user_id=user.id,
            category=expense.category,
            amount=expense.amount,
            description=expense.description,
            date=expense.date or date.today(),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return {"message": "Expense added successfully!", "data": record.to_dict()}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error adding expense: {str(e)}")


@app.post("/daily-expenses")
def get_daily_expenses(
    request: DateRequest,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    try:
        target_date = request.target_date or date.today()
        records = db.scalars(
            select(ExpenseRecord)
            .where(ExpenseRecord.user_id == user.id, ExpenseRecord.date == target_date)
            .order_by(ExpenseRecord.created_at)
        ).all()
        total = sum(r.amount for r in records)
        return {
            "date": target_date,
            "total": total,
            "expenses": [r.to_dict() for r in records],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving daily expenses: {str(e)}")


@app.post("/weekly-expenses")
def get_weekly_expenses(
    request: DateRequest,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    try:
        target_date = request.target_date or date.today()
        start_week = target_date - timedelta(days=target_date.weekday())  # Monday
        end_week = start_week + timedelta(days=6)  # Sunday

        totals = category_totals(db, user.id, start_week, end_week)
        return {
            "week_start": start_week,
            "week_end": end_week,
            "total": sum(totals.values()),
            "totals_by_category": totals,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving weekly expenses: {str(e)}")


@app.post("/monthly-expenses")
def get_monthly_expenses(
    request: DateRequest,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    try:
        target_date = request.target_date or date.today()
        month_start = target_date.replace(day=1)
        # First day of next month minus one day = last day of this month
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        month_end = next_month - timedelta(days=1)

        totals = category_totals(db, user.id, month_start, month_end)
        return {
            "month": target_date.strftime("%B %Y"),
            "total": sum(totals.values()),
            "totals_by_category": totals,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving monthly expenses: {str(e)}")


@app.get("/analytics/category-breakdown")
def get_category_breakdown(
    from_date: DateType,
    to_date: DateType,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    if from_date > to_date:
        raise HTTPException(status_code=422, detail="from_date must be on or before to_date")

    rows = db.execute(
        select(ExpenseRecord.category, func.sum(ExpenseRecord.amount).label("total"))
        .where(
            ExpenseRecord.user_id == user.id,
            ExpenseRecord.date >= from_date,
            ExpenseRecord.date <= to_date,
        )
        .group_by(ExpenseRecord.category)
        .order_by(func.sum(ExpenseRecord.amount).desc(), ExpenseRecord.category.asc())
    ).all()
    total = sum(float(row.total) for row in rows)
    return {
        "from_date": from_date,
        "to_date": to_date,
        "total": total,
        "categories": [
            {
                "category": row.category,
                "total": float(row.total),
                "percentage": float(row.total) / total * 100 if total else 0.0,
            }
            for row in rows
        ],
    }


@app.get("/analytics/monthly-totals")
def get_monthly_totals(
    year: int,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    if not 1 <= year <= 9999:
        raise HTTPException(status_code=422, detail="year must be between 1 and 9999")

    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)
    rows = db.execute(
        select(
            func.strftime("%m", ExpenseRecord.date).label("month"),
            func.sum(ExpenseRecord.amount).label("total"),
        )
        .where(
            ExpenseRecord.user_id == user.id,
            ExpenseRecord.date >= year_start,
            ExpenseRecord.date <= year_end,
        )
        .group_by(func.strftime("%m", ExpenseRecord.date))
    ).all()
    totals_by_month = {int(row.month): float(row.total) for row in rows}
    months = [{"month": month, "total": totals_by_month.get(month, 0.0)} for month in range(1, 13)]
    return {"year": year, "total": sum(item["total"] for item in months), "months": months}


@app.get("/analytics/daily-totals")
def get_daily_totals(
    month: str,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise HTTPException(status_code=422, detail="month must use YYYY-MM format")
    try:
        parsed_month = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        raise HTTPException(status_code=422, detail="month must be a valid calendar month in YYYY-MM format")

    month_start, month_end = _month_bounds(parsed_month.year, parsed_month.month)
    rows = db.execute(
        select(ExpenseRecord.date, func.sum(ExpenseRecord.amount).label("total"))
        .where(
            ExpenseRecord.user_id == user.id,
            ExpenseRecord.date >= month_start,
            ExpenseRecord.date <= month_end,
        )
        .group_by(ExpenseRecord.date)
    ).all()
    totals_by_day = {row.date.day: float(row.total) for row in rows}
    days = [
        {"date": date(parsed_month.year, parsed_month.month, day), "total": totals_by_day.get(day, 0.0)}
        for day in range(1, month_end.day + 1)
    ]
    return {"month": month, "total": sum(item["total"] for item in days), "days": days}


@app.get("/analytics/compare")
def compare_periods(
    period: str,
    target_date: DateType = Query(alias="date"),
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    if period not in {"week", "month", "year"}:
        raise HTTPException(status_code=422, detail="period must be one of: week, month, year")

    if period == "week":
        current_start = target_date - timedelta(days=target_date.weekday())
        current_end = current_start + timedelta(days=6)
        previous_start = current_start - timedelta(days=7)
        previous_end = current_start - timedelta(days=1)
    elif period == "month":
        current_start, current_end = _month_bounds(target_date.year, target_date.month)
        previous_month = current_start - timedelta(days=1)
        previous_start, previous_end = _month_bounds(previous_month.year, previous_month.month)
    else:
        if target_date.year == 1:
            raise HTTPException(status_code=422, detail="year comparison requires a date in year 2 or later")
        current_start = date(target_date.year, 1, 1)
        current_end = date(target_date.year, 12, 31)
        previous_start = date(target_date.year - 1, 1, 1)
        previous_end = date(target_date.year - 1, 12, 31)

    current_total = _expense_total(db, user.id, current_start, current_end)
    previous_total = _expense_total(db, user.id, previous_start, previous_end)
    difference = current_total - previous_total
    percent_change = difference / previous_total * 100 if previous_total else None
    return {
        "period": period,
        "current_period": {"start": current_start, "end": current_end, "total": current_total},
        "previous_period": {"start": previous_start, "end": previous_end, "total": previous_total},
        "difference": difference,
        "percent_change": percent_change,
    }


@app.get("/")
def root():
    return {"message": "Welcome to Expensify API"}


# Debug endpoint: now only returns the logged-in user's own expenses
@app.get("/all-expenses")
def get_all_expenses(
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    records = db.scalars(
        select(ExpenseRecord).where(ExpenseRecord.user_id == user.id).order_by(ExpenseRecord.id)
    ).all()
    return {"expenses": [r.to_dict() for r in records]}


@app.get("/expenses")
def get_expenses(
    category: Optional[str] = None,
    from_date: Optional[DateType] = None,
    to_date: Optional[DateType] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    search: Optional[str] = None,
    sort_by: str = "date",
    sort_order: str = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(status_code=422, detail="from_date must be on or before to_date")
    if min_amount is not None and max_amount is not None and min_amount > max_amount:
        raise HTTPException(status_code=422, detail="min_amount must be less than or equal to max_amount")
    if sort_by not in {"date", "amount", "category"}:
        raise HTTPException(status_code=422, detail="sort_by must be one of: date, amount, category")
    if sort_order not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="sort_order must be one of: asc, desc")

    filters = [ExpenseRecord.user_id == user.id]
    if category:
        filters.append(ExpenseRecord.category == category)
    if from_date is not None:
        filters.append(ExpenseRecord.date >= from_date)
    if to_date is not None:
        filters.append(ExpenseRecord.date <= to_date)
    if min_amount is not None:
        filters.append(ExpenseRecord.amount >= min_amount)
    if max_amount is not None:
        filters.append(ExpenseRecord.amount <= max_amount)
    if search and search.strip():
        filters.append(ExpenseRecord.description.ilike(f"%{search.strip()}%"))

    total = db.scalar(select(func.count()).select_from(ExpenseRecord).where(*filters)) or 0
    sort_column = {
        "date": ExpenseRecord.date,
        "amount": ExpenseRecord.amount,
        "category": ExpenseRecord.category,
    }[sort_by]
    ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    statement = (
        select(ExpenseRecord)
        .where(*filters)
        .order_by(ordering, ExpenseRecord.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    records = db.scalars(statement).all()

    return {
        "items": [record.to_dict() for record in records],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


# ------------------ EDIT / DELETE (owner only) ------------------

def _get_owned_expense(db: Session, expense_id: int, user: UserRecord) -> ExpenseRecord:
    record = db.get(ExpenseRecord, expense_id)
    # 404 (not 403) for other people's expenses so ids can't be probed
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=404, detail="Expense not found")
    return record


@app.put("/expenses/{expense_id}")
def update_expense(
    expense_id: int,
    expense: Expense,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    record = _get_owned_expense(db, expense_id, user)
    try:
        record.category = expense.category
        record.amount = expense.amount
        record.description = expense.description
        if expense.date is not None:  # keep the existing date unless a new one is sent
            record.date = expense.date
        db.commit()
        db.refresh(record)
        return {"message": "Expense updated successfully!", "data": record.to_dict()}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating expense: {str(e)}")


@app.delete("/expenses/{expense_id}")
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    user: UserRecord = Depends(get_current_user),
):
    record = _get_owned_expense(db, expense_id, user)
    try:
        db.delete(record)
        db.commit()
        return {"message": "Expense deleted successfully!", "id": expense_id}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting expense: {str(e)}")