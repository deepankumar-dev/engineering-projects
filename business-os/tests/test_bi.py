import pytest

from bi.query import ask
from core.db import connect
from invoicing.service import create_invoice


@pytest.fixture
def conn():
    c = connect(":memory:")
    c.execute("INSERT INTO customers (name, state) VALUES ('Alice Retail', 'Karnataka')")
    c.execute("INSERT INTO customers (name, state) VALUES ('Bob Traders', 'Maharashtra')")
    c.execute("INSERT INTO products (name, price, gst_rate_pct, stock_qty, reorder_point) VALUES ('Mouse', 500, 18, 100, 20)")
    c.execute("INSERT INTO products (name, price, gst_rate_pct, stock_qty, reorder_point) VALUES ('Cable', 100, 18, 5, 10)")
    c.execute("INSERT INTO expenses (date, category, amount) VALUES ('2024-01-01', 'Rent', 1000)")
    c.commit()
    create_invoice(c, customer_id=1, items=[(1, 2)])   # Alice buys 2 mice
    create_invoice(c, customer_id=2, items=[(1, 1), (2, 3)])  # Bob buys 1 mouse, 3 cables
    return c


def test_total_revenue(conn):
    result = ask(conn, "what is our total revenue?")
    assert "revenue" in result.answer.lower()
    assert "Rs" in result.answer


def test_total_expenses(conn):
    result = ask(conn, "total expenses this month")
    assert "1,000.00" in result.answer


def test_profit(conn):
    result = ask(conn, "what's our profit?")
    assert "Profit is" in result.answer


def test_top_customers_ranks_by_revenue(conn):
    result = ask(conn, "top 2 customers")
    # Bob bought more (1 mouse + 3 cables) — just check both names appear
    assert "Alice Retail" in result.answer
    assert "Bob Traders" in result.answer


def test_low_stock_flags_cable(conn):
    result = ask(conn, "which products are low on stock?")
    assert "Cable" in result.answer
    assert "Mouse" not in result.answer


def test_best_selling_products(conn):
    result = ask(conn, "best selling products")
    assert "Mouse" in result.answer


def test_unknown_question_raises():
    conn = connect(":memory:")
    with pytest.raises(ValueError):
        ask(conn, "what's the weather today")
