#!/usr/bin/env python3

import argparse
import http.client
import math
import ssl
from contextlib import closing
from urllib.parse import urlsplit


def check(url, timeout=5, ca_file=None):
    try:
        target = urlsplit(url)

        if target.scheme not in ("http", "https") or not target.hostname:
            return False, "Invalid URL"

        host = target.hostname

        if target.scheme == "https":
            trust = ssl.create_default_context(cafile=ca_file)

            client = http.client.HTTPSConnection(
                host, target.port, timeout=timeout, context=trust
            )
        else:
            client = http.client.HTTPConnection(
                host, target.port, timeout=timeout
            )

        path = target.path or "/"

        if target.query:
            path += "?" + target.query

        with closing(client):
            client.request("GET", path)

            with client.getresponse() as response:
                status = response.status

        return 200 <= status < 300, f"HTTP {status}"

    except (OSError, ValueError, OverflowError,
            http.client.HTTPException) as error:
        return False, type(error).__name__


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("url")
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--ca-file")

    args = parser.parse_args()

    if args.timeout <= 0 or not math.isfinite(args.timeout):
        parser.error("Timeout must be a positive number")

    up, message = check(args.url, args.timeout, args.ca_file)

    print("UP" if up else "DOWN", message)

    return 0 if up else 1


if __name__ == "__main__":
    raise SystemExit(main())
