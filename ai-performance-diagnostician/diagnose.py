"""
AI Performance Diagnostician
Gathers system metrics and explains "why is my laptop slow?" in plain
language with ranked fixes. Uses rule-based analysis by default; if
ANTHROPIC_API_KEY is set, sends the gathered metrics to Claude for a more
nuanced natural-language explanation.
"""
import json
import os
import time

import psutil

SAMPLE_SECONDS = 3


def gather_metrics():
    # psutil's per-process cpu_percent(interval=None) always returns 0.0 on
    # the first call for that process — it needs a baseline to diff against.
    # Prime it here, then read it again after the SAMPLE_SECONDS wait below
    # (reusing that wait as the warm-up gap instead of sleeping twice).
    proc_handles = list(psutil.process_iter(["pid", "name"]))
    for p in proc_handles:
        try:
            p.cpu_percent(interval=None)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    # disk/net counters are cumulative since boot — a single reading is
    # useless for "is something bottlenecked right now". Sample before and
    # after the SAMPLE_SECONDS wait (reusing psutil.cpu_percent's blocking
    # call as that wait) to get an actual throughput rate.
    disk_io_before = psutil.disk_io_counters()
    net_io_before = psutil.net_io_counters()

    cpu_percent = psutil.cpu_percent(interval=SAMPLE_SECONDS)

    disk_io_after = psutil.disk_io_counters()
    net_io_after = psutil.net_io_counters()
    disk_read_mbps = (disk_io_after.read_bytes - disk_io_before.read_bytes) / 1e6 / SAMPLE_SECONDS
    disk_write_mbps = (disk_io_after.write_bytes - disk_io_before.write_bytes) / 1e6 / SAMPLE_SECONDS
    net_sent_mbps = (net_io_after.bytes_sent - net_io_before.bytes_sent) / 1e6 / SAMPLE_SECONDS
    net_recv_mbps = (net_io_after.bytes_recv - net_io_before.bytes_recv) / 1e6 / SAMPLE_SECONDS

    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage(os.path.abspath(os.sep))
    battery = psutil.sensors_battery()
    procs = []
    for p in proc_handles:
        try:
            info = {
                "pid": p.info["pid"],
                "name": p.info["name"],
                "cpu_percent": p.cpu_percent(interval=None),
                "memory_percent": p.memory_percent(),
            }
            if info["cpu_percent"] > 0 or info["memory_percent"] > 1:
                procs.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(key=lambda p: (p["cpu_percent"] or 0) + (p["memory_percent"] or 0) * 2, reverse=True)

    return {
        "cpu_percent": cpu_percent,
        "cpu_count": psutil.cpu_count(),
        "load_per_core": round(cpu_percent / max(psutil.cpu_count(), 1), 1),
        "mem_percent": mem.percent,
        "mem_available_gb": round(mem.available / 1e9, 2),
        "swap_percent": swap.percent,
        "disk_percent": disk.percent,
        "disk_free_gb": round(disk.free / 1e9, 2),
        "disk_read_mbps": round(disk_read_mbps, 1),
        "disk_write_mbps": round(disk_write_mbps, 1),
        "net_sent_mbps": round(net_sent_mbps, 1),
        "net_recv_mbps": round(net_recv_mbps, 1),
        "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
        "battery_percent": battery.percent if battery else None,
        "top_processes": procs[:8],
    }


def rule_based_diagnosis(m):
    causes = []
    if m["cpu_percent"] > 85:
        causes.append(("High overall CPU load", 9,
                        f"CPU is at {m['cpu_percent']}% across {m['cpu_count']} cores.",
                        [f"Close or investigate: {p['name']} (pid {p['pid']})" for p in m["top_processes"][:3]]))
    if m["mem_percent"] > 85:
        causes.append(("Memory pressure", 8,
                        f"RAM usage is {m['mem_percent']}%, only {m['mem_available_gb']}GB available.",
                        ["Close unused browser tabs/apps.", "Consider adding more RAM if this is frequent."]))
    if m["swap_percent"] > 20:
        causes.append(("Swapping to disk", 7,
                        f"Swap usage is {m['swap_percent']}% — RAM is likely insufficient for current load.",
                        ["Reduce concurrently open apps.", "More RAM would help most here."]))
    if m["disk_percent"] > 90:
        causes.append(("Disk nearly full", 6,
                        f"System drive is {m['disk_percent']}% full ({m['disk_free_gb']}GB free).",
                        ["Free up space — Windows and apps slow down significantly below ~10% free."]))
    disk_io_total = m["disk_read_mbps"] + m["disk_write_mbps"]
    if disk_io_total > 50:
        causes.append(("Heavy disk I/O", 6,
                        f"Sustained {m['disk_read_mbps']}MB/s read + {m['disk_write_mbps']}MB/s write — "
                        "something is reading/writing heavily right now (backup, indexing, antivirus scan, "
                        "a large file copy).",
                        [f"Check: {p['name']} (pid {p['pid']})" for p in m["top_processes"][:3]]))
    net_io_total = m["net_sent_mbps"] + m["net_recv_mbps"]
    if net_io_total > 15:
        causes.append(("Heavy network activity", 4,
                        f"Sustained {m['net_recv_mbps']}MB/s down + {m['net_sent_mbps']}MB/s up — "
                        "a large download/upload/sync is likely competing for bandwidth and I/O.",
                        ["If unexpected, check for a stuck cloud-sync (OneDrive/Dropbox) or background update."]))
    if m["uptime_hours"] > 168:
        causes.append(("Long uptime without reboot", 4,
                        f"System has been up {m['uptime_hours']:.0f} hours without a reboot.",
                        ["Reboot to clear accumulated memory leaks / stuck processes."]))
    if not causes:
        causes.append(("No major bottleneck detected", 1,
                        "CPU, memory, swap and disk all look within normal ranges right now.",
                        ["If slowness is intermittent, run this tool again during the slow period."]))
    causes.sort(key=lambda c: c[1], reverse=True)
    return causes


def llm_explanation(metrics, causes):
    try:
        import anthropic
    except ImportError:
        return None
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    client = anthropic.Anthropic(api_key=api_key)
    prompt = (
        "A user asked why their laptop is slow. Here are the gathered metrics and "
        "rule-based candidate causes (as JSON). Explain the likely cause(s) in 3-5 "
        "plain-language sentences a non-technical person can follow, then give a "
        "short ranked list of fixes.\n\n"
        f"METRICS: {json.dumps(metrics, default=str)}\n"
        f"CANDIDATE CAUSES: {json.dumps(causes, default=str)}"
    )
    try:
        resp = client.messages.create(
            model="claude-sonnet-5",
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.content[0].text
    except Exception:
        return None


def main():
    print("AI Performance Diagnostician\n" + "=" * 40)
    print(f"Gathering metrics ({SAMPLE_SECONDS}s sample)...")
    m = gather_metrics()

    print(f"\nCPU: {m['cpu_percent']}%  |  RAM: {m['mem_percent']}% "
          f"({m['mem_available_gb']}GB free)  |  Swap: {m['swap_percent']}%  |  "
          f"Disk: {m['disk_percent']}% used  |  Uptime: {m['uptime_hours']}h")
    print(f"Disk I/O: {m['disk_read_mbps']}MB/s read, {m['disk_write_mbps']}MB/s write  |  "
          f"Network: {m['net_recv_mbps']}MB/s down, {m['net_sent_mbps']}MB/s up")

    causes = rule_based_diagnosis(m)

    explanation = llm_explanation(m, causes)
    if explanation:
        print("\n--- AI explanation ---")
        print(explanation)
    else:
        print("\n--- Diagnosis (rule-based; set ANTHROPIC_API_KEY for a natural-language version) ---")
        for name, severity, detail, fixes in causes:
            print(f"\n[{severity}/10] {name}")
            print(f"  {detail}")
            for f in fixes:
                print(f"  fix: {f}")

    if m["top_processes"]:
        print("\nTop resource-consuming processes:")
        for p in m["top_processes"][:8]:
            print(f"  {p['name']:<25} cpu={p['cpu_percent'] or 0:>5.1f}%  mem={p['memory_percent'] or 0:>5.1f}%")


if __name__ == "__main__":
    main()
