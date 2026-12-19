#!/usr/bin/env python3

import argparse
import math
import shutil
import sys
import time
from pathlib import Path


def cpu_counters():
    with open("/proc/stat") as source:
        ticks = [int(n) for n in source.readline().split()[1:9]]

    idle = ticks[3] + ticks[4]
    return sum(ticks), idle


def cpu_percent():
    total1, idle1 = cpu_counters()
    time.sleep(1)
    total2, idle2 = cpu_counters()

    if total2 <= total1:
        raise ValueError("CPU counters did not advance")

    return 100 * (1 - (idle2 - idle1) / (total2 - total1))


def memory_percent():
    with open("/proc/meminfo") as source:
        memory = {
            line.split()[0]: int(line.split()[1])
            for line in source
        }

    total = memory["MemTotal:"]
    return 100 * (total - memory["MemAvailable:"]) / total


def running_processes():
    count = 0

    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            state = path.read_bytes().rsplit(b") ", 1)[1].split()[0]

            if state == b"R":
                count += 1

        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue

    return count


def report(args):
    disk = shutil.disk_usage(args.path)

    readings = [
        ("CPU", cpu_percent(), args.cpu_limit, "%"),
        ("Memory", memory_percent(), args.memory_limit, "%"),
        ("Disk", 100 * disk.used / disk.total, args.disk_limit, "%"),
        ("Running processes", running_processes(), args.process_limit, ""),
    ]

    print(time.strftime("%Y-%m-%d %H:%M:%S"))

    exit_code = 0

    for name, value, limit, unit in readings:
        status = "OK"

        if value >= limit:
            status = "ALERT"
            exit_code = 1

        reading = f"{value:.1f}%" if unit else str(value)

        print(f"{status} {name}: {reading} (limit {limit:g}{unit})")

    return exit_code


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--cpu-limit", type=float, default=80)
    parser.add_argument("--memory-limit", type=float, default=85)
    parser.add_argument("--disk-limit", type=float, default=90)
    parser.add_argument("--process-limit", type=int, default=100)
    parser.add_argument("--path", default="/")
    parser.add_argument("--interval", type=float, default=0)

    args = parser.parse_args()

    for limit in (args.cpu_limit, args.memory_limit, args.disk_limit):
        if not 0 <= limit <= 100:
            parser.error("Percentage limits must be between 0 and 100")

    if args.process_limit < 0 or args.interval < 0 or not math.isfinite(args.interval):
        parser.error("Invalid process limit or interval")

    try:
        while True:
            result = report(args)

            if args.interval == 0:
                return result

            time.sleep(args.interval)

    except KeyboardInterrupt:
        return 0

    except (OSError, ValueError, KeyError, IndexError, ArithmeticError) as error:
        print(f"Cannot read system data: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
