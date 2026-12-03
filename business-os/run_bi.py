"""python run_bi.py "total revenue" """
from __future__ import annotations

import argparse

from bi.query import ask
from core.db import connect


def main():
    parser = argparse.ArgumentParser(description="Ask a plain-English question about your business data")
    parser.add_argument("question")
    parser.add_argument("--db", default="business.db")
    args = parser.parse_args()

    conn = connect(args.db)
    result = ask(conn, args.question)
    print(result.answer)


if __name__ == "__main__":
    main()
