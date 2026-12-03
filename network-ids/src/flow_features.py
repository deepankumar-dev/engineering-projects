"""
Flow aggregation for LIVE packet capture mode.

Groups sniffed packets into bidirectional flows keyed by the 5-tuple
(src_ip, dst_ip, src_port, dst_port, protocol) -- normalized so that
A->B and B->A packets land in the same flow record -- and periodically
"closes" flows that have been idle for longer than FLOW_TIMEOUT, emitting
a feature row that matches FEATURE_COLUMNS in src/feature_schema.py.

This is a simplified, best-effort re-implementation of what a tool like
CICFlowMeter does. It is not a byte-for-byte match of CICFlowMeter's
algorithm, but produces the same named features from the same underlying
packet-level data (lengths, timestamps, TCP flags).
"""
from __future__ import annotations

import time
from collections import defaultdict

import numpy as np

from src.feature_schema import FEATURE_COLUMNS

FLOW_TIMEOUT = 5.0  # seconds of inactivity before a flow is considered finished


def _flow_key(src_ip, dst_ip, sport, dport, proto):
    """Undirected flow key: (ip,ip,port,port,proto) sorted so both directions match."""
    a = (src_ip, sport)
    b = (dst_ip, dport)
    if a <= b:
        return (a[0], a[1], b[0], b[1], proto)
    return (b[0], b[1], a[0], a[1], proto)


class Flow:
    def __init__(self, key, origin_src_ip):
        self.key = key
        self.origin_src_ip = origin_src_ip  # who sent the FIRST packet -> defines "forward"
        self.dst_port = None
        self.fwd_lens = []
        self.bwd_lens = []
        self.fwd_times = []
        self.bwd_times = []
        self.all_times = []
        self.syn = 0
        self.ack = 0
        self.fin = 0
        self.rst = 0
        self.psh_fwd = 0
        self.start_time = None
        self.last_time = None

    def add_packet(self, src_ip, length, ts, flags, dport):
        if self.start_time is None:
            self.start_time = ts
            self.dst_port = dport
        self.last_time = ts
        self.all_times.append(ts)

        is_fwd = src_ip == self.origin_src_ip
        if is_fwd:
            self.fwd_lens.append(length)
            self.fwd_times.append(ts)
            if "P" in flags:
                self.psh_fwd += 1
        else:
            self.bwd_lens.append(length)
            self.bwd_times.append(ts)

        if "S" in flags:
            self.syn += 1
        if "A" in flags:
            self.ack += 1
        if "F" in flags:
            self.fin += 1
        if "R" in flags:
            self.rst += 1

    def is_idle(self, now, timeout=FLOW_TIMEOUT):
        return self.last_time is not None and (now - self.last_time) > timeout

    def to_feature_row(self):
        fwd = np.array(self.fwd_lens, dtype=float)
        bwd = np.array(self.bwd_lens, dtype=float)
        duration = max((self.last_time - self.start_time), 1e-6)

        def stats(arr):
            if len(arr) == 0:
                return 0.0, 0.0, 0.0, 0.0
            return (
                float(arr.max()),
                float(arr.min()),
                float(arr.mean()),
                float(arr.std()) if len(arr) > 1 else 0.0,
            )

        def iat(times):
            if len(times) < 2:
                return 0.0, 0.0, 0.0, 0.0, 0.0
            gaps = np.diff(sorted(times))
            return (
                float(gaps.sum()),
                float(gaps.mean()),
                float(gaps.std()) if len(gaps) > 1 else 0.0,
                float(gaps.max()),
                float(gaps.min()),
            )

        fwd_max, fwd_min, fwd_mean, fwd_std = stats(fwd)
        bwd_max, bwd_min, bwd_mean, bwd_std = stats(bwd)

        total_fwd_bytes = float(fwd.sum())
        total_bwd_bytes = float(bwd.sum())
        total_packets = len(fwd) + len(bwd)
        total_bytes = total_fwd_bytes + total_bwd_bytes

        f_tot, f_mean, f_std, f_max, f_min = iat(self.fwd_times)
        b_tot, b_mean, b_std, b_max, b_min = iat(self.bwd_times)
        flow_gaps = np.diff(sorted(self.all_times)) if len(self.all_times) > 1 else np.array([])

        row = {
            "Destination Port": self.dst_port or 0,
            "Flow Duration": duration,
            "Total Fwd Packets": len(fwd),
            "Total Backward Packets": len(bwd),
            "Total Length of Fwd Packets": total_fwd_bytes,
            "Total Length of Bwd Packets": total_bwd_bytes,
            "Fwd Packet Length Max": fwd_max,
            "Fwd Packet Length Min": fwd_min,
            "Fwd Packet Length Mean": fwd_mean,
            "Fwd Packet Length Std": fwd_std,
            "Bwd Packet Length Max": bwd_max,
            "Bwd Packet Length Min": bwd_min,
            "Bwd Packet Length Mean": bwd_mean,
            "Bwd Packet Length Std": bwd_std,
            "Flow Bytes/s": total_bytes / duration,
            "Flow Packets/s": total_packets / duration,
            "Flow IAT Mean": float(flow_gaps.mean()) if len(flow_gaps) else 0.0,
            "Flow IAT Std": float(flow_gaps.std()) if len(flow_gaps) > 1 else 0.0,
            "Flow IAT Max": float(flow_gaps.max()) if len(flow_gaps) else 0.0,
            "Flow IAT Min": float(flow_gaps.min()) if len(flow_gaps) else 0.0,
            "Fwd IAT Total": f_tot,
            "Fwd IAT Mean": f_mean,
            "Fwd IAT Std": f_std,
            "Fwd IAT Max": f_max,
            "Fwd IAT Min": f_min,
            "Bwd IAT Total": b_tot,
            "Bwd IAT Mean": b_mean,
            "Bwd IAT Std": b_std,
            "Bwd IAT Max": b_max,
            "Bwd IAT Min": b_min,
            "Fwd PSH Flags": self.psh_fwd,
            "SYN Flag Count": self.syn,
            "ACK Flag Count": self.ack,
            "FIN Flag Count": self.fin,
            "RST Flag Count": self.rst,
            "Down/Up Ratio": (len(bwd) / len(fwd)) if len(fwd) else 0.0,
            "Average Packet Size": total_bytes / max(total_packets, 1),
        }
        return {c: row[c] for c in FEATURE_COLUMNS}


class FlowTracker:
    """Aggregates a stream of scapy packets into flow feature rows."""

    def __init__(self, timeout=FLOW_TIMEOUT):
        self.timeout = timeout
        self.flows: dict = {}

    def process_packet(self, pkt):
        """Feed one scapy packet in. Returns a finished flow's feature dict if
        this packet closed an old flow that was replaced, else None."""
        try:
            from scapy.layers.inet import IP, TCP, UDP
        except ImportError:
            return None

        if IP not in pkt:
            return None
        ip = pkt[IP]
        proto = "TCP" if TCP in pkt else ("UDP" if UDP in pkt else "OTHER")
        if TCP in pkt:
            sport, dport = pkt[TCP].sport, pkt[TCP].dport
            flags = str(pkt[TCP].flags)
        elif UDP in pkt:
            sport, dport = pkt[UDP].sport, pkt[UDP].dport
            flags = ""
        else:
            return None

        key = _flow_key(ip.src, ip.dst, sport, dport, proto)
        now = float(pkt.time) if hasattr(pkt, "time") else time.time()
        length = len(pkt)

        finished = None
        if key in self.flows:
            fl = self.flows[key]
            if fl.is_idle(now, self.timeout):
                finished = fl.to_feature_row()
                fl = Flow(key, ip.src)
                self.flows[key] = fl
        else:
            fl = Flow(key, ip.src)
            self.flows[key] = fl

        fl.add_packet(ip.src, length, now, flags, dport)
        return finished

    def sweep_idle(self, now=None):
        """Return and remove all flows idle longer than timeout (call periodically)."""
        now = now if now is not None else time.time()
        done = []
        for key in list(self.flows.keys()):
            fl = self.flows[key]
            if fl.is_idle(now, self.timeout):
                done.append(fl.to_feature_row())
                del self.flows[key]
        return done

    def flush_all(self):
        """Force-close every remaining flow (call at shutdown)."""
        done = [fl.to_feature_row() for fl in self.flows.values() if fl.start_time is not None]
        self.flows.clear()
        return done
