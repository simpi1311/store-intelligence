import json
import httpx
import argparse
import sys


def ingest_file(jsonl_file: str, api_url: str = "http://localhost:8000"):
    events = []
    with open(jsonl_file, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))

    print(f"Loaded {len(events)} events from {jsonl_file}")

    # Send in batches of 500
    batch_size = 500
    total_accepted = 0
    total_rejected = 0

    for i in range(0, len(events), batch_size):
        batch = events[i:i + batch_size]
        response = httpx.post(
            f"{api_url}/events/ingest",
            json={"events": batch},
            timeout=30
        )
        result = response.json()
        total_accepted += result.get("accepted", 0)
        total_rejected += result.get("rejected", 0)
        print(f"Batch {i//batch_size + 1}: accepted={result['accepted']}, rejected={result['rejected']}")

    print(f"\nTotal: accepted={total_accepted}, rejected={total_rejected}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True, help="Path to .jsonl events file")
    parser.add_argument("--api", default="http://localhost:8000", help="API base URL")
    args = parser.parse_args()
    ingest_file(args.file, args.api)