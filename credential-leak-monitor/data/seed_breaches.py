"""Generate a synthetic 'breach dump' dataset and load it into the local
SQLite database.

SAFETY / SCOPE NOTE: Every record here is FAKE. Names, domains, breach
names ("ExampleForum2023Leak", "FakeSaaS2022Leak", ...), emails, and
password hashes are all synthetically generated for demo purposes. This
script does not fetch, scrape, or reference any real breach data, dark web
source, or underground marketplace. See README.md for the full rationale.

Run: python data/seed_breaches.py [--reset]
"""
import argparse
import hashlib
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import get_connection, init_db, now_iso, get_db_path  # noqa: E402

FIRST_NAMES = [
    "alex", "jordan", "taylor", "morgan", "casey", "riley", "sam", "jamie",
    "avery", "peyton", "drew", "quinn", "harper", "rowan", "skyler", "kai",
    "priya", "wei", "fatima", "carlos", "noah", "emma", "liam", "olivia",
    "ravi", "yuki", "elena", "mateo", "sofia", "ibrahim", "grace", "leo",
]
LAST_NAMES = [
    "smith", "johnson", "patel", "chen", "garcia", "khan", "nguyen", "brown",
    "davis", "rodriguez", "kim", "singh", "wilson", "moore", "clark", "lee",
    "walker", "hall", "allen", "young", "king", "wright", "lopez", "hill",
]
WATCH_DEMO_DOMAIN = "examplecorp-demo.com"  # fake company domain used in the demo

FAKE_BREACHES = [
    {
        "name": "ExampleForum2023Leak",
        "breach_date": "2023-06-14",
        "description": (
            "Synthetic demo breach: a fictional hobbyist web forum "
            "('ExampleForum') allegedly had its user table dumped, exposing "
            "emails, usernames, and salted password hashes."
        ),
        "fields": ["email", "username", "password_hash"],
        "count": 140,
    },
    {
        "name": "FakeSaaS2022Leak",
        "breach_date": "2022-11-02",
        "description": (
            "Synthetic demo breach: a fictional B2B SaaS product "
            "('FakeSaaS') suffered a misconfigured-backup exposure leaking "
            "customer emails and password hashes."
        ),
        "fields": ["email", "password_hash"],
        "count": 120,
    },
    {
        "name": "SampleShopMart2021Leak",
        "breach_date": "2021-03-27",
        "description": (
            "Synthetic demo breach: a fictional e-commerce storefront "
            "('SampleShopMart') credential-stuffing incident exposed emails, "
            "usernames, and hashed passwords."
        ),
        "fields": ["email", "username", "password_hash"],
        "count": 110,
    },
    {
        "name": "DemoGameNetwork2020Leak",
        "breach_date": "2020-08-19",
        "description": (
            "Synthetic demo breach: a fictional gaming community platform "
            "('DemoGameNetwork') exposed emails and usernames (no password "
            "hashes recovered in this fictional scenario)."
        ),
        "fields": ["email", "username"],
        "count": 90,
    },
]

FAKE_DOMAINS_FOR_RANDOM_USERS = [
    "mailbox-test.net", "inboxsample.org", "demoemail.io", "testmail-example.com",
    "sampleuser.dev", "fictionalmail.co",
]


def fake_hash(seed):
    # Clearly-labeled fake "password hash" -- deterministic pseudo-hash, not
    # a real credential of any kind.
    return "sha256$" + hashlib.sha256(seed.encode()).hexdigest()[:40]


def make_email(rng, first, last, domain, salt):
    variants = [
        f"{first}.{last}{salt}@{domain}",
        f"{first}{last}{salt}@{domain}",
        f"{first[0]}{last}{salt}@{domain}",
    ]
    return rng.choice(variants).lower()


def generate_records(rng, count, domains):
    records = []
    used_emails = set()
    for i in range(count):
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        domain = rng.choice(domains)
        salt = "" if rng.random() > 0.4 else str(rng.randint(1, 999))
        email = make_email(rng, first, last, domain, salt)
        tries = 0
        while email in used_emails and tries < 5:
            salt = str(rng.randint(1000, 9999))
            email = make_email(rng, first, last, domain, salt)
            tries += 1
        used_emails.add(email)
        username = f"{first}{last}{rng.randint(1,99)}"
        password_hash = fake_hash(email + str(rng.random()))
        records.append(
            {"email": email, "username": username, "password_hash": password_hash}
        )
    return records


def seed(db_path=None, reset=False, seed_value=1337, demo_watch_email=None):
    db_path = db_path or get_db_path()

    if reset and os.path.exists(db_path):
        os.remove(db_path)

    init_db(db_path)
    conn = get_connection(db_path)
    rng = random.Random(seed_value)

    try:
        existing = conn.execute("SELECT COUNT(*) c FROM breaches").fetchone()["c"]
        if existing > 0 and not reset:
            print(f"DB already has {existing} breaches; use --reset to rebuild. Skipping seed.")
            return

        total_records = 0
        for breach in FAKE_BREACHES:
            domains = FAKE_DOMAINS_FOR_RANDOM_USERS + [WATCH_DEMO_DOMAIN]
            records = generate_records(rng, breach["count"], domains)
            cur = conn.execute(
                "INSERT INTO breaches (name, breach_date, description, is_synthetic, added_at) "
                "VALUES (?, ?, ?, 1, ?)",
                (breach["name"], breach["breach_date"], breach["description"], now_iso()),
            )
            breach_id = cur.lastrowid
            for r in records:
                conn.execute(
                    "INSERT INTO breach_records (breach_id, email, username, password_hash, leaked_fields) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        breach_id,
                        r["email"],
                        r["username"] if "username" in breach["fields"] else None,
                        r["password_hash"] if "password_hash" in breach["fields"] else None,
                        json.dumps(breach["fields"]),
                    ),
                )
            total_records += len(records)
            print(f"  seeded breach '{breach['name']}' with {len(records)} records")

        # Deliberately plant one KNOWN record we can use in the demo/tests as
        # the "identity we expect to find exposed".
        known_email = "priya.patel@examplecorp-demo.com"
        cur = conn.execute("SELECT id FROM breaches WHERE name = ?", (FAKE_BREACHES[0]["name"],))
        first_breach_id = cur.fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO breach_records (breach_id, email, username, password_hash, leaked_fields) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                first_breach_id,
                known_email,
                "priyap",
                fake_hash(known_email + "known"),
                json.dumps(["email", "username", "password_hash"]),
            ),
        )
        total_records += 1

        conn.commit()
        print(f"Seed complete: {len(FAKE_BREACHES)} breaches, {total_records} total records.")
        print(f"Known planted exposed demo identity: {known_email}")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed synthetic breach database.")
    parser.add_argument("--reset", action="store_true", help="Drop and rebuild DB.")
    parser.add_argument("--db", default=None, help="Path to sqlite db file.")
    args = parser.parse_args()
    seed(db_path=args.db, reset=args.reset)
