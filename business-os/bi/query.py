"""Answers a fixed vocabulary of plain-English questions over the business DB
by mapping them to SQL — no LLM required, fully deterministic, and every
answer can be traced back to the exact query that produced it. Add new
patterns to PATTERNS to extend the vocabulary.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass


@dataclass
class QueryResult:
    question: str
    answer: str
    sql: str


def _total_revenue(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    sql = "SELECT COALESCE(SUM(total), 0) AS revenue FROM invoices"
    revenue = conn.execute(sql).fetchone()["revenue"]
    return QueryResult("total revenue", f"Total revenue is Rs {revenue:,.2f}", sql)


def _total_expenses(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    sql = "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses"
    total = conn.execute(sql).fetchone()["total"]
    return QueryResult("total expenses", f"Total expenses are Rs {total:,.2f}", sql)


def _profit(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    revenue = conn.execute("SELECT COALESCE(SUM(total), 0) AS r FROM invoices").fetchone()["r"]
    expenses = conn.execute("SELECT COALESCE(SUM(amount), 0) AS e FROM expenses").fetchone()["e"]
    profit = revenue - expenses
    return QueryResult("profit", f"Profit is Rs {profit:,.2f} (revenue Rs {revenue:,.2f} - expenses Rs {expenses:,.2f})",
                        "SUM(invoices.total) - SUM(expenses.amount)")


def _top_customers(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    n = int(match.group("n")) if match.group("n") else 5
    sql = (
        "SELECT customers.name AS name, SUM(invoices.total) AS revenue FROM invoices "
        "JOIN customers ON customers.id = invoices.customer_id "
        "GROUP BY customers.id ORDER BY revenue DESC LIMIT ?"
    )
    rows = conn.execute(sql, (n,)).fetchall()
    lines = [f"{r['name']}: Rs {r['revenue']:,.2f}" for r in rows]
    return QueryResult(f"top {n} customers", "; ".join(lines) or "No invoices yet", sql)


def _low_stock(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    sql = "SELECT name, stock_qty, reorder_point FROM products WHERE stock_qty <= reorder_point"
    rows = conn.execute(sql).fetchall()
    lines = [f"{r['name']} ({r['stock_qty']} left, reorder at {r['reorder_point']})" for r in rows]
    return QueryResult("low stock products", "; ".join(lines) or "No products below reorder point", sql)


def _best_selling_products(conn: sqlite3.Connection, match: re.Match) -> QueryResult:
    group_name = "n2" if "n2" in match.groupdict() else "n"
    n = int(match.group(group_name)) if match.group(group_name) else 5
    sql = (
        "SELECT products.name AS name, SUM(invoice_items.quantity) AS qty FROM invoice_items "
        "JOIN products ON products.id = invoice_items.product_id "
        "GROUP BY products.id ORDER BY qty DESC LIMIT ?"
    )
    rows = conn.execute(sql, (n,)).fetchall()
    lines = [f"{r['name']}: {r['qty']} units" for r in rows]
    return QueryResult(f"top {n} products", "; ".join(lines) or "No sales yet", sql)


PATTERNS = [
    (re.compile(r"total revenue|how much (revenue|sales)", re.I), _total_revenue),
    (re.compile(r"total expenses", re.I), _total_expenses),
    (re.compile(r"profit", re.I), _profit),
    (re.compile(r"top (?P<n>\d+)? ?customers?", re.I), _top_customers),
    (re.compile(r"low (on )?stock|stock ?outs?|reorder", re.I), _low_stock),
    (re.compile(r"best.?sell(ing)? products?|top (?P<n2>\d+)? ?products?", re.I), _best_selling_products),
]


def ask(conn: sqlite3.Connection, question: str) -> QueryResult:
    for pattern, handler in PATTERNS:
        match = pattern.search(question)
        if match:
            return handler(conn, match)
    raise ValueError(
        f"Don't understand: {question!r}. Try: total revenue, total expenses, profit, "
        f"top N customers, low stock products, best selling products."
    )
