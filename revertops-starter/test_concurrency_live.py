
import json
import threading
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor

BASE_URL = input("Backend URL: ").strip().rstrip("/")
URL = BASE_URL + "/api/change-requests"

with open("concurrency_payload.json", encoding="utf-8-sig") as f:
    payload = json.load(f)

barrier = threading.Barrier(2)


def submit_request(label):
    request = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    barrier.wait()
    start = time.perf_counter()

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            status = response.status
            body = response.read().decode()

    except urllib.error.HTTPError as error:
        status = error.code
        body = error.read().decode()

    except Exception as error:
        status = None
        body = str(error)

    return {
        "request": label,
        "http_status": status,
        "duration_seconds": round(
            time.perf_counter() - start, 3
        ),
        "response": body
    }


print("=" * 60)
print("CON-01: Concurrent Transaction Exclusion")
print("=" * 60)

with ThreadPoolExecutor(max_workers=2) as executor:
    futures = [
        executor.submit(submit_request, "Transaction A"),
        executor.submit(submit_request, "Transaction B")
    ]

    results = [future.result() for future in futures]

for result in results:
    print(json.dumps(result, indent=2))

statuses = [r["http_status"] for r in results]

print("=" * 60)
print("HTTP STATUS RESULTS:", statuses)

if statuses.count(200) == 1 and statuses.count(409) == 1:
    print("HTTP EXCLUSION CHECK: PASSED")
else:
    print("HTTP EXCLUSION CHECK: NOT ESTABLISHED")

print("=" * 60)
