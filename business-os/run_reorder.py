"""python run_reorder.py --product-id 3 --lead-time-days 7"""
from __future__ import annotations

import argparse
import random

from core.db import connect
from inventory.forecasting import forecast_reorder


def main():
    parser = argparse.ArgumentParser(description="Forecast reorder point and suggested order quantity")
    parser.add_argument("--db", default="business.db")
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--lead-time-days", type=int, default=7)
    parser.add_argument("--service-level", type=float, default=0.95)
    args = parser.parse_args()

    conn = connect(args.db)
    product = conn.execute("SELECT * FROM products WHERE id = ?", (args.product_id,)).fetchone()
    if product is None:
        raise SystemExit(f"No product with id {args.product_id}")

    movements = conn.execute(
        "SELECT quantity_change FROM stock_movements WHERE product_id = ? AND quantity_change < 0",
        (args.product_id,),
    ).fetchall()
    daily_demand = [abs(m["quantity_change"]) for m in movements]

    if not daily_demand:
        # no sales history yet: synthesize a plausible demand series so the CLI is usable out of the box
        random.seed(args.product_id)
        daily_demand = [max(0, round(random.gauss(5, 2))) for _ in range(30)]
        print("(no sales history found — using a synthetic 30-day demand series for this demo)")

    rec = forecast_reorder(daily_demand, current_stock=product["stock_qty"],
                            lead_time_days=args.lead_time_days, service_level=args.service_level)

    print(f"\n{product['name']}  (current stock: {product['stock_qty']})")
    print(f"  Avg daily demand: {rec.avg_daily_demand}  (std dev {rec.demand_std_dev})")
    print(f"  Safety stock: {rec.safety_stock}")
    print(f"  Reorder point: {rec.reorder_point}")
    print(f"  Days of stock left: {rec.days_of_stock_left}")
    print(f"  Suggested order quantity: {rec.suggested_order_qty}")
    print(f"  Stockout risk: {'YES — reorder now' if rec.stockout_risk else 'no'}")


if __name__ == "__main__":
    main()
