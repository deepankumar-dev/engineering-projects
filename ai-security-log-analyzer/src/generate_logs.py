"""Generate a synthetic SSH auth.log plus a ground-truth labels file.

Produces normal login traffic and three kinds of attack bursts (brute force,
credential stuffing, odd-hour login) so the detectors have something real to
catch and the evaluation script has labels to score against.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

HOSTNAME = "prod-web-01"
NORMAL_USERS = ["deploy", "alice", "bob", "carol", "dave", "svc-backup", "root"]
NORMAL_IPS = [f"10.0.{i}.{j}" for i in range(1, 5) for j in range(1, 20)]
ATTACK_USERS = ["admin", "root", "test", "guest", "oracle", "postgres", "ubuntu", "administrator"]

START = datetime(2026, 9, 1, 0, 0, 0)
TOTAL_NORMAL_LINES = 5200


def fmt(ts: datetime) -> str:
    day = f"{ts.day:2d}"  # syslog pads single-digit days with a space, not zero
    return f"{ts.strftime('%b')} {day} {ts.strftime('%H:%M:%S')}"


def sshd_line(ts: datetime, success: bool, user: str, ip: str, pid: int, invalid_user: bool = False) -> str:
    port = random.randint(30000, 65000)
    if success:
        return f"{fmt(ts)} {HOSTNAME} sshd[{pid}]: Accepted password for {user} from {ip} port {port} ssh2"
    if invalid_user:
        return f"{fmt(ts)} {HOSTNAME} sshd[{pid}]: Failed password for invalid user {user} from {ip} port {port} ssh2"
    return f"{fmt(ts)} {HOSTNAME} sshd[{pid}]: Failed password for {user} from {ip} port {port} ssh2"


def generate_normal_traffic(lines: list[str], count: int):
    """Logins from known internal IPs, mostly successful, confined to 06:00-23:59
    so the 00:00-05:00 odd-hour rule stays a clean signal instead of drowning in noise."""
    t = START
    pid = 10000
    for _ in range(count):
        t += timedelta(seconds=random.randint(20, 240))
        if t.hour < 6:
            t += timedelta(hours=6 - t.hour)
        user = random.choice(NORMAL_USERS)
        ip = random.choice(NORMAL_IPS)
        pid += 1
        success = random.random() < 0.94
        lines.append((t, sshd_line(t, success, user, ip, pid)))


def generate_brute_force(lines: list[str], attacker_ip: str, target_user: str, start: datetime, n_attempts: int):
    """Many rapid failed attempts against ONE username from ONE IP."""
    t = start
    pid = 90000 + random.randint(0, 9999)
    for i in range(n_attempts):
        t += timedelta(seconds=random.uniform(0.5, 3))
        pid += 1
        success = i == n_attempts - 1 and random.random() < 0.3
        lines.append((t, sshd_line(t, success, target_user, attacker_ip, pid)))


def generate_credential_stuffing(lines: list[str], attacker_ip: str, start: datetime, n_users: int):
    """One IP tries many DIFFERENT usernames quickly (low failures-per-user)."""
    t = start
    pid = 80000 + random.randint(0, 9999)
    for i in range(n_users):
        t += timedelta(seconds=random.uniform(1, 5))
        pid += 1
        user = random.choice(ATTACK_USERS + NORMAL_USERS)
        lines.append((t, sshd_line(t, False, user, attacker_ip, pid, invalid_user=user in ATTACK_USERS)))


def generate_odd_hour_login(lines: list[str], ip: str, user: str, hour: int, start_day: datetime):
    """A single successful login at an unusual hour (e.g. 3 AM) from a known-ish IP."""
    t = start_day.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))
    pid = 70000 + random.randint(0, 9999)
    lines.append((t, sshd_line(t, True, user, ip, pid)))


def main(out_dir: str = "data"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    lines: list[tuple[datetime, str]] = []
    generate_normal_traffic(lines, TOTAL_NORMAL_LINES)

    attackers: dict[str, str] = {}  # ip -> attack type

    # Normal traffic spans ~7-8 days at this volume; spread attacks across the
    # WHOLE range (not just the first few days) so a chronological train/test
    # split in evaluate.py has held-out examples of every attack type.
    # --- Brute force bursts ---
    bf_ips = ["203.0.113.5", "198.51.100.23", "203.0.113.77", "192.0.2.44"]
    bf_days = [1, 3, 5, 7]
    for ip, day in zip(bf_ips, bf_days):
        start = START + timedelta(days=day, hours=random.randint(0, 23))
        generate_brute_force(lines, ip, target_user=random.choice(["root", "admin"]), start=start, n_attempts=random.randint(25, 60))
        attackers[ip] = "brute_force"

    # --- Credential stuffing bursts ---
    cs_ips = ["185.220.101.9", "45.155.205.14", "45.155.205.201"]
    cs_days = [2, 4.5, 7]
    for ip, day in zip(cs_ips, cs_days):
        start = START + timedelta(days=day, hours=random.randint(0, 23))
        generate_credential_stuffing(lines, ip, start=start, n_users=random.randint(20, 40))
        attackers[ip] = "credential_stuffing"

    # --- Odd-hour logins ---
    # Use IPs that do NOT also appear in normal traffic, so "IP present in the
    # held-out half" in evaluate.py reflects this specific incident, not
    # unrelated daytime logins from the same address reused for normal traffic.
    oh_events = [
        ("198.51.100.201", "alice", 3, START + timedelta(days=1.5)),
        ("198.51.100.202", "svc-backup", 2, START + timedelta(days=3.5)),
        ("198.51.100.200", "root", 4, START + timedelta(days=5.5)),
        ("203.0.113.201", "carol", 1, START + timedelta(days=7.2)),
    ]
    for ip, user, hour, day in oh_events:
        generate_odd_hour_login(lines, ip, user, hour, day)
        attackers.setdefault(ip, "odd_hour_login")

    lines.sort(key=lambda x: x[0])

    log_path = out / "auth.log"
    with open(log_path, "w", encoding="utf-8") as f:
        for _, line in lines:
            f.write(line + "\n")

    labels = {
        "attackers": attackers,
        "odd_hour_events": [{"ip": ip, "user": user, "hour": hour} for ip, user, hour, _ in oh_events],
        "generated_at": datetime.utcnow().isoformat(),
        "total_lines": len(lines),
    }
    with open(out / "labels.json", "w", encoding="utf-8") as f:
        json.dump(labels, f, indent=2)

    print(f"Wrote {len(lines)} lines to {log_path}")
    print(f"Wrote ground truth for {len(attackers)} attacker IPs to {out / 'labels.json'}")


if __name__ == "__main__":
    main()
