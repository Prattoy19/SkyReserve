"""Integration check: exactly one of two concurrent requests can claim one free seat.

Example environment variables:
  API_URL=http://127.0.0.1:5000
  ACCESS_TOKEN=...
  FLIGHT_ID=1 PASSENGER_ID=1 SEAT_ID=181
"""

import concurrent.futures
import json
import os
import sys
import urllib.error
import urllib.request

API_URL = os.getenv("API_URL", "http://127.0.0.1:5000").rstrip("/")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "")
FLIGHT_ID = os.getenv("FLIGHT_ID", "")
PASSENGER_ID = os.getenv("PASSENGER_ID", "")
SEAT_ID = os.getenv("SEAT_ID", "")


def book_once():
    body = json.dumps(
        {
            "flight_id": int(FLIGHT_ID),
            "passenger_id": int(PASSENGER_ID),
            "seat_id": int(SEAT_ID),
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{API_URL}/api/bookings",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {ACCESS_TOKEN}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def main():
    if not all((ACCESS_TOKEN, FLIGHT_ID, PASSENGER_ID, SEAT_ID)):
        print(
            "Set ACCESS_TOKEN, FLIGHT_ID, PASSENGER_ID, and SEAT_ID.", file=sys.stderr
        )
        return 2
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: book_once(), range(2)))
    for status, body in results:
        print(f"HTTP {status}: {body}")
    success_count = sum(status == 201 for status, _ in results)
    conflict_count = sum(status == 409 for status, _ in results)
    if success_count != 1 or conflict_count != 1:
        print("FAIL: expected one 201 success and one 409 conflict.", file=sys.stderr)
        return 1
    print("PASS: one booking succeeded; the competing request was rejected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
