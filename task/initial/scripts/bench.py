#!/usr/bin/env python
"""Stdlib-only latency probe for a running Nest server.

Examples:
    python scripts/bench.py --base http://127.0.0.1:8000 --token <bearer> --path /api/me --samples 20
    python scripts/bench.py --base http://127.0.0.1:8000 --token <bearer> --path /api/feed --json

Warm-up 5 requests, then N samples; every sample uses a fresh cache-buster
query parameter; P50/P95 are linearly interpolated on the sorted sample list.
"""
import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request


def one(url, token, timeout=15):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        r.read()
        code = e.code
    return (time.perf_counter() - t0) * 1000.0, code


def pct(sorted_vals, p):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--token", required=True)
    ap.add_argument("--path", default="/api/me")
    ap.add_argument("--samples", type=int, default=20)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    sep = "&" if "?" in args.path else "?"
    for i in range(args.warmup):
        one(args.base.rstrip("/") + args.path + sep + "bench=w{}".format(i), args.token)
    samples, codes = [], []
    for i in range(args.samples):
        ms, code = one(args.base.rstrip("/") + args.path + sep + "bench=s{}".format(i), args.token)
        samples.append(ms)
        codes.append(code)
    s = sorted(samples)
    out = {
        "path": args.path, "samples": args.samples, "codes": sorted(set(codes)),
        "min_ms": round(min(s), 2), "p50_ms": round(pct(s, 50), 2), "p95_ms": round(pct(s, 95), 2),
        "max_ms": round(max(s), 2), "mean_ms": round(statistics.fmean(s), 2),
        "stdev_ms": round(statistics.pstdev(s), 2) if len(s) > 1 else 0.0,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, sort_keys=True))
    else:
        print("path={path} samples={samples} codes={codes} min={min_ms} p50={p50_ms} p95={p95_ms} max={max_ms}".format(**out))


if __name__ == "__main__":
    sys.exit(main())
