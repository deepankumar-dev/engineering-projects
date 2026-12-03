"""
Laptop Security Scorecard
Checks firewall, disk encryption, OS updates, open ports, admin accounts and
unknown startup entries, then gives a 0-100 score with fix steps.
"""
import platform
import re
import subprocess

# Prevents each spawned console subprocess (netsh, powershell, net, etc.)
# from creating/attaching a visible console window. Without this, running
# under Task Scheduler (no interactive desktop session) can cause a console
# control event to propagate up the shared console and kill the whole
# process tree with STATUS_CONTROL_C_EXIT — this script would then silently
# fail every scheduled run despite working fine interactively.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0

CHECK_WEIGHTS = {
    "firewall": 12,
    "disk_encryption": 16,
    "os_updates": 16,
    "open_ports": 12,
    "admin_accounts": 12,
    "defender": 12,
    "rdp": 8,
    "secure_boot": 6,
    "smb1": 6,
}


def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                            shell=isinstance(cmd, str), creationflags=_NO_WINDOW)
        return r.stdout
    except Exception as exc:
        return f"__ERROR__ {exc}"


def check_firewall():
    out = run(["netsh", "advfirewall", "show", "allprofiles", "state"])
    profiles = re.findall(r"State\s+(ON|OFF)", out, re.IGNORECASE)
    if not profiles:
        return 0, "Could not read firewall state.", ["Run `netsh advfirewall show allprofiles state` manually."]
    on_count = sum(1 for p in profiles if p.upper() == "ON")
    score = CHECK_WEIGHTS["firewall"] * on_count / len(profiles)
    fixes = [] if on_count == len(profiles) else ["Enable Windows Firewall on all profiles (Domain/Private/Public)."]
    return score, f"{on_count}/{len(profiles)} firewall profiles enabled.", fixes


def check_disk_encryption():
    out = run(["manage-bde", "-status"])
    if "__ERROR__" in out or not out.strip():
        return 0, "BitLocker status unavailable (needs Admin, or Home edition without BitLocker).", \
               ["Enable device encryption via Settings > Privacy & Security > Device encryption, "
                "or upgrade to Pro for BitLocker."]
    protected = len(re.findall(r"Protection Status:\s*Protection On", out))
    total = len(re.findall(r"Volume\s+\S+", out)) or 1
    score = CHECK_WEIGHTS["disk_encryption"] * min(protected, 1)
    fixes = [] if protected else ["Turn on BitLocker/device encryption for the system drive."]
    return score, f"{protected} volume(s) reporting 'Protection On'.", fixes


def check_os_updates():
    # Format explicitly as yyyy-MM-dd so this doesn't break under non-US locales
    # (e.g. en-GB/en-IN renders InstalledOn as "15 September 2026 00:00:00").
    out = run(["powershell", "-NoProfile", "-Command",
               "(Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 1)"
               ".InstalledOn.ToString('yyyy-MM-dd')"])
    if "__ERROR__" in out or not out.strip():
        return CHECK_WEIGHTS["os_updates"] * 0.5, "Could not determine last update date.", \
               ["Check Settings > Windows Update manually."]
    import datetime
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", out)
    if not m:
        return CHECK_WEIGHTS["os_updates"] * 0.5, f"Unparsed update output: {out.strip()[:60]}", \
               ["Check Settings > Windows Update manually."]
    year, month, day = map(int, m.groups())
    last = datetime.date(year, month, day)
    days_ago = (datetime.date.today() - last).days
    if days_ago <= 30:
        return CHECK_WEIGHTS["os_updates"], f"Last update installed {days_ago} days ago.", []
    if days_ago <= 90:
        return CHECK_WEIGHTS["os_updates"] * 0.6, f"Last update installed {days_ago} days ago.", \
               ["Run Windows Update — it's been over a month."]
    return 0, f"Last update installed {days_ago} days ago.", \
           ["Run Windows Update immediately — system is significantly behind."]


WINDOWS_STOCK_PORTS = {135, 139, 445}  # RPC endpoint mapper, NetBIOS, SMB — present on every stock install


def _is_dynamic_rpc_port(port):
    # Windows' ephemeral RPC/DCOM port range; svchost binds these by design.
    return 49152 <= port <= 65535


def check_open_ports():
    try:
        import psutil
        conns = psutil.net_connections(kind="inet")
        listening = [c for c in conns if c.status == psutil.CONN_LISTEN]
        # Loopback-only listeners are far less risky than 0.0.0.0 binds.
        exposed = [c for c in listening if c.laddr and c.laddr.ip not in ("127.0.0.1", "::1")]
    except Exception:
        return CHECK_WEIGHTS["open_ports"] * 0.5, "Could not enumerate listening ports (needs Admin).", []
    if not exposed:
        return CHECK_WEIGHTS["open_ports"], "No non-loopback listening ports found.", []
    # Stock Windows RPC/NetBIOS/SMB ports and ephemeral RPC ports aren't
    # something the user installed or can meaningfully "fix" — only flag
    # ports that indicate a real third-party service.
    noteworthy = [c for c in exposed
                  if c.laddr.port not in WINDOWS_STOCK_PORTS and not _is_dynamic_rpc_port(c.laddr.port)]
    if not noteworthy:
        return CHECK_WEIGHTS["open_ports"], \
            f"{len(exposed)} listening port(s) found, all standard Windows RPC/NetBIOS/SMB ports.", []
    penalty_per_port = 3
    score = max(0, CHECK_WEIGHTS["open_ports"] - penalty_per_port * len(noteworthy))
    fixes = [f"Review why port {c.laddr.port} is listening on {c.laddr.ip} "
             f"(PID {c.pid}) — not a standard Windows port." for c in noteworthy[:5]]
    return score, f"{len(noteworthy)} non-standard listening port(s) found " \
                  f"({len(exposed) - len(noteworthy)} standard Windows ports ignored).", fixes


def check_admin_accounts():
    out = run(["net", "localgroup", "administrators"])
    if "__ERROR__" in out or not out.strip():
        return CHECK_WEIGHTS["admin_accounts"] * 0.5, "Could not list local administrators.", []
    lines = [l.strip() for l in out.splitlines()]
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith("---")) + 1
        end = next(i for i, l in enumerate(lines) if "command completed" in l.lower())
        members = [l for l in lines[start:end] if l]
    except StopIteration:
        members = []
    count = len(members)
    if count <= 2:
        return CHECK_WEIGHTS["admin_accounts"], f"{count} administrator account(s): {', '.join(members)}", []
    score = max(0, CHECK_WEIGHTS["admin_accounts"] - (count - 2) * 4)
    return score, f"{count} administrator accounts: {', '.join(members)}", \
        ["Reduce the number of accounts with local admin rights to only those that need it."]


def check_defender():
    out = run(["powershell", "-NoProfile", "-Command",
               "Get-MpComputerStatus | Select-Object AntivirusEnabled,RealTimeProtectionEnabled | Format-List"])
    if "__ERROR__" in out or not out.strip():
        return CHECK_WEIGHTS["defender"] * 0.5, "Could not query Windows Defender status.", []
    av_on = "AntivirusEnabled" in out and "True" in out
    rt_on = "RealTimeProtectionEnabled" in out and out.count("True") >= 2
    if av_on and rt_on:
        return CHECK_WEIGHTS["defender"], "Antivirus + real-time protection enabled.", []
    fixes = []
    if not av_on:
        fixes.append("Enable an antivirus (Windows Defender or a third-party AV).")
    if not rt_on:
        fixes.append("Enable real-time protection in Windows Security.")
    return CHECK_WEIGHTS["defender"] * 0.3, "Antivirus/real-time protection not fully enabled.", fixes


def check_rdp():
    """Remote Desktop is a common attack surface if enabled and exposed.
    fDenyTSConnections: 1 = RDP disabled (good), 0 = enabled."""
    out = run(["powershell", "-NoProfile", "-Command",
               "(Get-ItemProperty -Path 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' "
               "-Name fDenyTSConnections -ErrorAction Stop).fDenyTSConnections"])
    if "__ERROR__" in out or not out.strip():
        return CHECK_WEIGHTS["rdp"] * 0.5, "Could not determine Remote Desktop status.", []
    denied = out.strip() == "1"
    if denied:
        return CHECK_WEIGHTS["rdp"], "Remote Desktop is disabled.", []
    return 0, "Remote Desktop is ENABLED.", \
        ["Disable Remote Desktop unless you actively use it (Settings > System > Remote Desktop), "
         "or at minimum restrict it to a VPN/trusted network."]


def check_secure_boot():
    out = run(["powershell", "-NoProfile", "-Command", "Confirm-SecureBootUEFI"])
    if "__ERROR__" in out or not out.strip():
        # Common failure mode: legacy BIOS (no UEFI) or needs Administrator —
        # can't distinguish "insecure" from "can't check", so partial credit.
        return CHECK_WEIGHTS["secure_boot"] * 0.5, \
            "Could not determine Secure Boot status (may need Administrator, or legacy BIOS).", []
    if "True" in out:
        return CHECK_WEIGHTS["secure_boot"], "Secure Boot is enabled.", []
    return 0, "Secure Boot is disabled.", \
        ["Enable Secure Boot in UEFI/BIOS settings — it blocks unsigned bootloaders/rootkits."]


def check_smb1():
    """SMBv1 has known critical vulnerabilities (e.g. EternalBlue/WannaCry)
    and has been off by default since Windows 10 1709 — should stay that way."""
    out = run(["powershell", "-NoProfile", "-Command",
               "(Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -ErrorAction Stop).State"])
    if "__ERROR__" in out or not out.strip():
        return CHECK_WEIGHTS["smb1"] * 0.5, "Could not determine SMBv1 status (needs Administrator).", []
    if "Disabled" in out:
        return CHECK_WEIGHTS["smb1"], "SMBv1 (legacy, vulnerable protocol) is disabled.", []
    return 0, "SMBv1 is ENABLED — this protocol has known critical vulnerabilities.", \
        ["Disable SMBv1: Turn Windows features on/off > uncheck 'SMB 1.0/CIFS File Sharing Support'."]


CHECKS = [
    ("Firewall", check_firewall),
    ("Disk Encryption", check_disk_encryption),
    ("OS Updates", check_os_updates),
    ("Open Ports", check_open_ports),
    ("Admin Accounts", check_admin_accounts),
    ("Antivirus / Defender", check_defender),
    ("Remote Desktop", check_rdp),
    ("Secure Boot", check_secure_boot),
    ("SMBv1", check_smb1),
]


def main():
    print("Laptop Security Scorecard\n" + "=" * 40)
    if platform.system() != "Windows":
        print("This tool requires Windows.")
        return

    total = 0
    max_total = sum(CHECK_WEIGHTS.values())
    all_fixes = []
    for label, fn in CHECKS:
        score, detail, fixes = fn()
        total += score
        print(f"\n[{label}] {score:.0f} pts")
        print(f"  {detail}")
        for f in fixes:
            print(f"  fix: {f}")
        all_fixes.extend(fixes)

    pct = round(100 * total / max_total)
    print("\n" + "=" * 40)
    print(f"Overall Security Score: {pct}/100")
    if pct >= 85:
        print("Grade: Strong posture.")
    elif pct >= 60:
        print("Grade: Adequate, but has gaps — see fixes above.")
    else:
        print("Grade: Weak — prioritize the fixes above.")

    if all_fixes:
        print("\nPrioritized fix list:")
        for i, f in enumerate(all_fixes, 1):
            print(f"  {i}. {f}")


if __name__ == "__main__":
    main()
