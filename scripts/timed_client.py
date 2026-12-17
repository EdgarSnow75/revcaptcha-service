import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import soundfile as sf

from revcaptcha.mic import MicError, check_microphone, record_answer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="Enter the username")
    parser.add_argument(
        "--url", default="http://127.0.0.1:8000", help="The url of the server"
    )
    args = parser.parse_args()
    try:
        check_microphone()
    except MicError as err:
        print(f"Mic Error: {err}")
        sys.exit(1)
    started = datetime.now(UTC)
    run_start = time.perf_counter()
    response = httpx2.post(f"{args.url}/challenges", json={"username": args.user})
    response_body = response.json()
    if response.status_code != 201:
        print("Response Code: ", response.status_code)
        print("Details: ", response_body["detail"])
        sys.exit(1)
    code = " ".join(response_body["code"])
    print(code)
    samples, arrived_at = record_answer()
    parent_folder = Path("data/attempts")
    parent_folder.mkdir(parents=True, exist_ok=True)
    path = parent_folder / f"{response_body['challenge_id']}.wav"
    sf.write(path, samples, 16000)
    verify_response = httpx2.post(
        f"{args.url}/verify",
        data={"challenge_id": response_body["challenge_id"]},
        files={"audio": (path.name, path.read_bytes(), "audio/wav")},
        timeout=60,
    )
    run_seconds = time.perf_counter() - run_start
    print(f"Time elapsed: {(arrived_at - started).total_seconds()}")
    if verify_response.status_code != 200:
        print(verify_response.status_code)
        print(verify_response.json()["detail"])
        sys.exit(1)
    else:
        outcome = verify_response.json()["outcome"]
        print(outcome)
        print(response_body["challenge_id"])
        print(run_seconds)
        if outcome == "accepted":
            sys.exit(0)
        else:
            sys.exit(1)


if __name__ == "__main__":
    main()
