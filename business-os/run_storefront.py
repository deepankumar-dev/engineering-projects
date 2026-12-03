"""python run_storefront.py --shop-name "Aarav Electronics" --out storefront.html"""
from __future__ import annotations

import argparse

from core.db import connect
from storefront.generator import generate_storefront


def main():
    parser = argparse.ArgumentParser(description="Generate a static storefront page from your product catalog")
    parser.add_argument("--db", default="business.db")
    parser.add_argument("--shop-name", default="My Shop")
    parser.add_argument("--out", default="storefront.html")
    args = parser.parse_args()

    conn = connect(args.db)
    html_page = generate_storefront(conn, args.shop_name)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_page)
    print(f"Storefront written to {args.out}")


if __name__ == "__main__":
    main()
