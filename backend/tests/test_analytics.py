import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database import Base, get_db


@pytest.fixture
def client(tmp_path):
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'test_analytics.db'}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    test_session = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()
    test_engine.dispose()


@pytest.fixture
def alice_headers(client):
    response = client.post("/register", json={"username": "alice", "password": "password123"})
    assert response.status_code == 201
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def add_expense(client, headers, category, amount, expense_date, description=None):
    response = client.post(
        "/add-expense",
        json={
            "category": category,
            "amount": amount,
            "date": expense_date,
            "description": description,
        },
        headers=headers,
    )
    assert response.status_code == 200


def test_category_breakdown_sums_and_sorts_by_amount(client, alice_headers):
    add_expense(client, alice_headers, "Food", 10, "2024-01-01")
    add_expense(client, alice_headers, "Food", 15, "2024-01-31")
    add_expense(client, alice_headers, "Travel", 50, "2024-01-15")

    response = client.get(
        "/analytics/category-breakdown?from_date=2024-01-01&to_date=2024-01-31",
        headers=alice_headers,
    )
    result = response.json()
    assert response.status_code == 200
    assert result["total"] == 75
    assert result["categories"] == [
        {"category": "Travel", "total": 50, "percentage": pytest.approx(200 / 3)},
        {"category": "Food", "total": 25, "percentage": pytest.approx(100 / 3)},
    ]


def test_category_breakdown_empty_data(client, alice_headers):
    response = client.get(
        "/analytics/category-breakdown?from_date=2024-01-01&to_date=2024-01-31",
        headers=alice_headers,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["categories"] == []


def test_category_breakdown_includes_both_boundary_dates(client, alice_headers):
    add_expense(client, alice_headers, "First", 12, "2024-03-01")
    add_expense(client, alice_headers, "Last", 18, "2024-03-31")
    add_expense(client, alice_headers, "Outside", 99, "2024-04-01")

    result = client.get(
        "/analytics/category-breakdown?from_date=2024-03-01&to_date=2024-03-31",
        headers=alice_headers,
    ).json()
    assert result["total"] == 30
    assert {item["category"] for item in result["categories"]} == {"First", "Last"}


def test_monthly_totals_returns_all_months_including_empty_months(client, alice_headers):
    add_expense(client, alice_headers, "Food", 10, "2024-01-01")
    add_expense(client, alice_headers, "Food", 20, "2024-12-31")

    response = client.get("/analytics/monthly-totals?year=2024", headers=alice_headers)
    result = response.json()
    assert response.status_code == 200
    assert result["total"] == 30
    assert len(result["months"]) == 12
    assert result["months"][0] == {"month": 1, "total": 10}
    assert result["months"][1] == {"month": 2, "total": 0}
    assert result["months"][-1] == {"month": 12, "total": 20}


def test_monthly_totals_empty_year(client, alice_headers):
    result = client.get("/analytics/monthly-totals?year=2024", headers=alice_headers).json()
    assert result["total"] == 0
    assert all(month["total"] == 0 for month in result["months"])


@pytest.mark.parametrize("year", [0, 10000])
def test_monthly_totals_rejects_year_out_of_range(client, alice_headers, year):
    response = client.get(f"/analytics/monthly-totals?year={year}", headers=alice_headers)
    assert response.status_code == 422
    assert response.json()["detail"] == "year must be between 1 and 9999"


def test_daily_totals_includes_zero_days_and_leap_day(client, alice_headers):
    add_expense(client, alice_headers, "Food", 10, "2024-02-01")
    add_expense(client, alice_headers, "Travel", 30, "2024-02-29")

    response = client.get("/analytics/daily-totals?month=2024-02", headers=alice_headers)
    result = response.json()
    assert response.status_code == 200
    assert result["total"] == 40
    assert len(result["days"]) == 29
    assert result["days"][0] == {"date": "2024-02-01", "total": 10}
    assert result["days"][1] == {"date": "2024-02-02", "total": 0}
    assert result["days"][-1] == {"date": "2024-02-29", "total": 30}


def test_daily_totals_empty_month_has_zero_for_each_day(client, alice_headers):
    result = client.get("/analytics/daily-totals?month=2023-02", headers=alice_headers).json()
    assert result["total"] == 0
    assert len(result["days"]) == 28
    assert all(day["total"] == 0 for day in result["days"])


@pytest.mark.parametrize(
    ("month", "message"),
    [
        ("2024-2", "month must use YYYY-MM format"),
        ("2024-13", "month must be a valid calendar month in YYYY-MM format"),
        ("abcd-01", "month must use YYYY-MM format"),
    ],
)
def test_daily_totals_validates_month(client, alice_headers, month, message):
    response = client.get(f"/analytics/daily-totals?month={month}", headers=alice_headers)
    assert response.status_code == 422
    assert response.json()["detail"] == message


def test_week_comparison_uses_monday_to_sunday_boundaries(client, alice_headers):
    add_expense(client, alice_headers, "Food", 10, "2024-01-08")
    add_expense(client, alice_headers, "Food", 20, "2024-01-14")
    add_expense(client, alice_headers, "Food", 100, "2024-01-07")

    response = client.get(
        "/analytics/compare?period=week&date=2024-01-10",
        headers=alice_headers,
    )
    result = response.json()
    assert response.status_code == 200
    assert result["current_period"] == {
        "start": "2024-01-08",
        "end": "2024-01-14",
        "total": 30,
    }
    assert result["previous_period"] == {
        "start": "2024-01-01",
        "end": "2024-01-07",
        "total": 100,
    }
    assert result["difference"] == -70
    assert result["percent_change"] == -70


def test_month_comparison_handles_first_and_last_day(client, alice_headers):
    add_expense(client, alice_headers, "Food", 7, "2024-02-01")
    add_expense(client, alice_headers, "Food", 9, "2024-02-29")
    add_expense(client, alice_headers, "Food", 6, "2024-01-31")

    for selected_date in ("2024-02-01", "2024-02-29"):
        response = client.get(
            f"/analytics/compare?period=month&date={selected_date}",
            headers=alice_headers,
        )
        result = response.json()
        assert response.status_code == 200
        assert result["current_period"]["total"] == 16
        assert result["previous_period"]["total"] == 6


def test_year_comparison_uses_year_boundaries(client, alice_headers):
    add_expense(client, alice_headers, "Food", 10, "2023-01-01")
    add_expense(client, alice_headers, "Food", 15, "2023-12-31")
    add_expense(client, alice_headers, "Food", 40, "2024-01-01")

    result = client.get(
        "/analytics/compare?period=year&date=2024-06-15",
        headers=alice_headers,
    ).json()
    assert result["current_period"] == {"start": "2024-01-01", "end": "2024-12-31", "total": 40}
    assert result["previous_period"] == {"start": "2023-01-01", "end": "2023-12-31", "total": 25}
    assert result["difference"] == 15
    assert result["percent_change"] == 60


def test_comparison_returns_null_percent_when_previous_total_is_zero(client, alice_headers):
    add_expense(client, alice_headers, "Food", 25, "2024-02-01")
    result = client.get(
        "/analytics/compare?period=month&date=2024-02-29",
        headers=alice_headers,
    ).json()
    assert result["current_period"]["total"] == 25
    assert result["previous_period"]["total"] == 0
    assert result["percent_change"] is None


def test_comparison_empty_periods(client, alice_headers):
    result = client.get(
        "/analytics/compare?period=week&date=2024-01-10",
        headers=alice_headers,
    ).json()
    assert result["current_period"]["total"] == 0
    assert result["previous_period"]["total"] == 0
    assert result["difference"] == 0
    assert result["percent_change"] is None


def test_comparison_rejects_invalid_period(client, alice_headers):
    response = client.get(
        "/analytics/compare?period=day&date=2024-01-10",
        headers=alice_headers,
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "period must be one of: week, month, year"


@pytest.mark.parametrize(
    "path",
    [
        "/analytics/category-breakdown?from_date=2024-01-01&to_date=2024-01-31",
        "/analytics/monthly-totals?year=2024",
        "/analytics/daily-totals?month=2024-01",
        "/analytics/compare?period=month&date=2024-01-01",
    ],
)
def test_analytics_requires_authentication(client, path):
    response = client.get(path)
    assert response.status_code == 401


def test_analytics_are_scoped_to_current_user(client, alice_headers):
    add_expense(client, alice_headers, "Alice", 10, "2024-01-01")
    bob_response = client.post("/register", json={"username": "bob", "password": "password123"})
    bob_headers = {"Authorization": f"Bearer {bob_response.json()['access_token']}"}
    add_expense(client, bob_headers, "Bob", 999, "2024-01-01")

    alice_year = client.get("/analytics/monthly-totals?year=2024", headers=alice_headers).json()
    bob_year = client.get("/analytics/monthly-totals?year=2024", headers=bob_headers).json()
    alice_categories = client.get(
        "/analytics/category-breakdown?from_date=2024-01-01&to_date=2024-12-31",
        headers=alice_headers,
    ).json()
    bob_categories = client.get(
        "/analytics/category-breakdown?from_date=2024-01-01&to_date=2024-12-31",
        headers=bob_headers,
    ).json()
    alice_days = client.get("/analytics/daily-totals?month=2024-01", headers=alice_headers).json()
    bob_days = client.get("/analytics/daily-totals?month=2024-01", headers=bob_headers).json()
    alice_compare = client.get(
        "/analytics/compare?period=month&date=2024-01-01",
        headers=alice_headers,
    ).json()
    bob_compare = client.get(
        "/analytics/compare?period=month&date=2024-01-01",
        headers=bob_headers,
    ).json()

    assert alice_year["total"] == 10
    assert bob_year["total"] == 999
    assert alice_categories["categories"][0]["category"] == "Alice"
    assert bob_categories["categories"][0]["category"] == "Bob"
    assert alice_days["total"] == 10
    assert bob_days["total"] == 999
    assert alice_compare["current_period"]["total"] == 10
    assert bob_compare["current_period"]["total"] == 999
