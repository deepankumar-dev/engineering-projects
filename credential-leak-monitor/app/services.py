"""Core business logic: watchlist management and breach matching."""
import json

from .db import get_connection, now_iso
from . import hibp


def add_watch_identities(db_path, emails):
    """Add a list of email identities to the watchlist (idempotent).

    Returns list of {"identity": email, "already_watched": bool}.
    """
    conn = get_connection(db_path)
    results = []
    try:
        for email in emails:
            email = email.strip().lower()
            if not email:
                continue
            existing = conn.execute(
                "SELECT id FROM watchlist WHERE identity = ?", (email,)
            ).fetchone()
            if existing:
                results.append({"identity": email, "already_watched": True})
                continue
            conn.execute(
                "INSERT INTO watchlist (identity, source, created_at) VALUES (?, ?, ?)",
                (email, "manual", now_iso()),
            )
            results.append({"identity": email, "already_watched": False})
        conn.commit()
    finally:
        conn.close()
    return results


def expand_domain_to_placeholder_note(domain):
    """We cannot enumerate real employee mailboxes for a domain (that would
    require directory access we don't have). Instead, when a domain is
    registered, we record it as a watch note; real usage would pair this
    with an org's own employee-email export. For the demo, domain watching
    is documented but the working match path is per-email.
    """
    return {
        "domain": domain,
        "note": (
            "Domain-level watching is recorded for reporting purposes. "
            "To check specific mailboxes, add individual email addresses "
            "at that domain via POST /api/watch with 'emails'."
        ),
    }


def check_identity_against_local_db(conn, email):
    """Return list of breach match dicts for one email against the local
    simulated breach database."""
    rows = conn.execute(
        """
        SELECT br.email, br.username, br.password_hash, br.leaked_fields,
               b.id AS breach_id, b.name AS breach_name, b.breach_date,
               b.description
        FROM breach_records br
        JOIN breaches b ON b.id = br.breach_id
        WHERE br.email = ?
        """,
        (email,),
    ).fetchall()

    matches = []
    for row in rows:
        matches.append(
            {
                "breach_id": row["breach_id"],
                "breach_name": row["breach_name"],
                "breach_date": row["breach_date"],
                "description": row["description"],
                "leaked_fields": json.loads(row["leaked_fields"]),
                "username": row["username"],
            }
        )
    return matches


def record_exposure_if_new(conn, watch_id, breach_id, source="local_simulated"):
    """Insert an exposure row if it doesn't already exist. Returns True if
    this call created a NEW row (i.e. this is a newly-detected exposure)."""
    existing = conn.execute(
        "SELECT id FROM exposures WHERE watch_id = ? AND breach_id = ? AND source = ?",
        (watch_id, breach_id, source),
    ).fetchone()
    if existing:
        return False
    conn.execute(
        "INSERT INTO exposures (watch_id, breach_id, source, first_detected_at) "
        "VALUES (?, ?, ?, ?)",
        (watch_id, breach_id, source, now_iso()),
    )
    return True


def check_all_watched(db_path, use_hibp=False):
    """Re-check every watched identity against the local simulated DB (and
    optionally the real HIBP API). Returns a report with a `new_exposures`
    list highlighting anything detected for the first time in this run —
    this is the "alert" signal a polling job would act on.
    """
    conn = get_connection(db_path)
    report = {"checked_at": now_iso(), "results": [], "new_exposures": []}
    try:
        watched = conn.execute("SELECT id, identity FROM watchlist").fetchall()
        for w in watched:
            local_matches = check_identity_against_local_db(conn, w["identity"])

            new_for_this_identity = []
            for m in local_matches:
                is_new = record_exposure_if_new(conn, w["id"], m["breach_id"], "local_simulated")
                m["newly_detected"] = is_new
                if is_new:
                    new_for_this_identity.append(m)

            hibp_result = None
            if use_hibp:
                hibp_result = hibp.check_account(w["identity"])

            identity_report = {
                "identity": w["identity"],
                "exposed": len(local_matches) > 0,
                "breach_count": len(local_matches),
                "breaches": local_matches,
                "hibp": hibp_result,
            }
            report["results"].append(identity_report)

            if new_for_this_identity:
                report["new_exposures"].append(
                    {"identity": w["identity"], "breaches": new_for_this_identity}
                )
        conn.commit()
    finally:
        conn.close()
    return report


def check_single_identity(db_path, email, use_hibp=False):
    conn = get_connection(db_path)
    try:
        w = conn.execute(
            "SELECT id, identity FROM watchlist WHERE identity = ?", (email.lower(),)
        ).fetchone()
        if not w:
            return None
        local_matches = check_identity_against_local_db(conn, w["identity"])
        new_for_this_identity = []
        for m in local_matches:
            is_new = record_exposure_if_new(conn, w["id"], m["breach_id"], "local_simulated")
            m["newly_detected"] = is_new
            if is_new:
                new_for_this_identity.append(m)

        hibp_result = hibp.check_account(w["identity"]) if use_hibp else None

        conn.commit()
        return {
            "identity": w["identity"],
            "exposed": len(local_matches) > 0,
            "breach_count": len(local_matches),
            "breaches": local_matches,
            "newly_detected_breaches": new_for_this_identity,
            "hibp": hibp_result,
        }
    finally:
        conn.close()


def list_watchlist_with_status(db_path):
    conn = get_connection(db_path)
    try:
        watched = conn.execute(
            "SELECT id, identity, created_at FROM watchlist ORDER BY created_at"
        ).fetchall()
        out = []
        for w in watched:
            matches = check_identity_against_local_db(conn, w["identity"])
            out.append(
                {
                    "identity": w["identity"],
                    "created_at": w["created_at"],
                    "exposed": len(matches) > 0,
                    "breach_count": len(matches),
                    "breaches": matches,
                }
            )
        return out
    finally:
        conn.close()


def add_synthetic_breach(db_path, name, breach_date, description, records):
    """Add a new synthetic breach + its records. `records` is a list of
    dicts: {"email":..., "username":..., "password_hash":..., "leaked_fields": [...]}.
    Used both by the seed script and by the demo's "simulate a new leak
    appearing" step (POST /api/admin/add-breach).
    """
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO breaches (name, breach_date, description, is_synthetic, added_at) "
            "VALUES (?, ?, ?, 1, ?)",
            (name, breach_date, description, now_iso()),
        )
        breach_id = cur.lastrowid
        for r in records:
            conn.execute(
                "INSERT INTO breach_records (breach_id, email, username, password_hash, leaked_fields) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    breach_id,
                    r["email"].strip().lower(),
                    r.get("username"),
                    r.get("password_hash"),
                    json.dumps(r.get("leaked_fields", ["email", "password_hash"])),
                ),
            )
        conn.commit()
        return breach_id
    finally:
        conn.close()


def list_breaches(db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT b.id, b.name, b.breach_date, b.description, b.is_synthetic, "
            "COUNT(br.id) AS record_count "
            "FROM breaches b LEFT JOIN breach_records br ON br.breach_id = b.id "
            "GROUP BY b.id ORDER BY b.breach_date"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
