import os
from flask import Blueprint, current_app, jsonify, request, render_template

from . import services, hibp

bp = Blueprint("api", __name__)


def _db_path():
    return current_app.config["DB_PATH"]


def _use_hibp():
    # Only attempt real HIBP calls if the caller opts in AND we have a key.
    return bool(hibp.get_api_key())


@bp.route("/")
def dashboard():
    watchlist = services.list_watchlist_with_status(_db_path())
    breaches = services.list_breaches(_db_path())
    return render_template("dashboard.html", watchlist=watchlist, breaches=breaches)


@bp.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@bp.route("/api/hibp-status", methods=["GET"])
def hibp_status():
    """Reports whether the real HIBP API is reachable and whether an API
    key is configured for account-level lookups."""
    reach = hibp.check_internet_access()
    return jsonify(
        {
            "internet_reachable": reach["reachable"],
            "detail": reach["note"],
            "hibp_api_key_configured": bool(hibp.get_api_key()),
        }
    )


@bp.route("/api/watch", methods=["POST"])
def add_watch():
    """Register a domain and/or list of emails to monitor.

    Body JSON:
      {"emails": ["a@x.com", "b@x.com"], "domain": "x.com"}
    Immediately runs a check against the local simulated breach DB (and
    HIBP if a key is configured) and returns per-identity exposure results.
    """
    payload = request.get_json(silent=True) or {}
    emails = payload.get("emails") or []
    domain = payload.get("domain")

    if not emails and not domain:
        return jsonify({"error": "Provide 'emails' (list) and/or 'domain' (string)."}), 400

    domain_note = None
    if domain:
        domain_note = services.expand_domain_to_placeholder_note(domain)

    if not isinstance(emails, list):
        return jsonify({"error": "'emails' must be a list of strings."}), 400

    add_result = services.add_watch_identities(_db_path(), emails)

    use_hibp = _use_hibp()
    check_results = []
    for entry in add_result:
        result = services.check_single_identity(_db_path(), entry["identity"], use_hibp=use_hibp)
        check_results.append(result)

    return jsonify(
        {
            "added": add_result,
            "domain_note": domain_note,
            "initial_check": check_results,
        }
    ), 201


@bp.route("/api/watch", methods=["GET"])
def get_watchlist():
    return jsonify({"watchlist": services.list_watchlist_with_status(_db_path())})


@bp.route("/api/check", methods=["POST"])
def check_all():
    """On-demand re-check of every watched identity. This is the endpoint a
    polling job would call periodically. Returns `new_exposures`: anything
    detected for the first time in this run (i.e. what should trigger an
    alert/notification)."""
    use_hibp = _use_hibp()
    report = services.check_all_watched(_db_path(), use_hibp=use_hibp)
    return jsonify(report)


@bp.route("/api/check/<identity>", methods=["POST"])
def check_one(identity):
    use_hibp = _use_hibp()
    result = services.check_single_identity(_db_path(), identity, use_hibp=use_hibp)
    if result is None:
        return jsonify({"error": f"{identity} is not on the watchlist."}), 404
    return jsonify(result)


@bp.route("/api/breaches", methods=["GET"])
def get_breaches():
    return jsonify({"breaches": services.list_breaches(_db_path())})


@bp.route("/api/admin/add-breach", methods=["POST"])
def admin_add_breach():
    """Add a new SYNTHETIC breach + records. Used to demo the alerting flow:
    add a new fake breach containing a previously-clean watched email, then
    call POST /api/check to see it get flagged as a new exposure.

    Body JSON:
      {
        "name": "NewFakeService2024Leak",
        "breach_date": "2024-05-01",
        "description": "...",
        "records": [
          {"email": "...", "username": "...", "password_hash": "...",
           "leaked_fields": ["email","password_hash","username"]}
        ]
      }
    """
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    breach_date = payload.get("breach_date")
    description = payload.get("description", "")
    records = payload.get("records") or []

    if not name or not breach_date or not records:
        return jsonify({"error": "Require 'name', 'breach_date', and non-empty 'records'."}), 400

    breach_id = services.add_synthetic_breach(_db_path(), name, breach_date, description, records)
    return jsonify({"breach_id": breach_id, "name": name, "record_count": len(records)}), 201
