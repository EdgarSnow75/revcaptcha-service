import argparse
import collections
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from revcaptcha.asr import WhisperTranscriber
from revcaptcha.audio import load_audio
from revcaptcha.challenge import ANSWER_WINDOW, Challenge, is_valid_code
from revcaptcha.scoring import (
    DEFAULT_THRESHOLD,
    build_profile,
    cosine_score,
    speaker_accepts,
)
from revcaptcha.speaker import CamppEmbedder
from revcaptcha.text import lexical_match
from revcaptcha.verify import verify_attempt

TRIAL_TYPES = ["TC", "TW", "IC", "IW"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--trials",
        type=Path,
        help="Parse the location to the trials file",
        required=True,
    )
    parser.add_argument(
        "--results",
        type=Path,
        help="Parse the location to the results file",
        required=True,
    )
    parser.add_argument(
        "--embeddings",
        type=Path,
        help="Parse the location to the embedding files",
        required=True,
    )
    parser.add_argument(
        "--speaker",
        default="ouro",
        help="The user name of the speaker that is to act as the target user",
    )
    parser.add_argument(
        "--per-type",
        default=5,
        type=int,
        help="How many clips per trial type that you want. The default is 5.",
    )
    parser.add_argument(
        "--campp-dir",
        default=Path("models/campplus"),
        type=Path,
        help="Parse the location of the model files that contains avg_model.pt and config.yaml",
    )
    parser.add_argument(
        "--whisper-model",
        default="small",
        help="Select the Whisper model that you want to use. By default, small is used.",
    )
    args = parser.parse_args()
    with open(args.trials, "r", encoding="utf-8") as data_file:
        trial_data = json.load(data_file)
    with open(args.embeddings, "r", encoding="utf-8") as embed_file:
        embed_data = json.load(embed_file)["embeddings"]
    trials = pick_trials(trial_data, args.speaker, args.per_type)
    enrollment_embeddings = give_enrollment_embeddings(
        embed_data, trials[0]["enrollment_ids"]
    )
    with open(args.results, "r", encoding="utf-8") as result_file:
        result_data = json.load(result_file)["results"]
    keyed_results = {r["sample_id"]: r for r in result_data[:]}
    profile = build_profile(enrollment_embeddings)
    transcriber = WhisperTranscriber(model_name=args.whisper_model)
    embedder = CamppEmbedder(args.campp_dir)
    rows = []
    live_profile = build_profile(
        build_live_profile(trials[0]["enrollment_ids"], keyed_results, embedder)
    )
    print(cosine_score(live_profile, profile))
    for trial in trials:
        row = store_decision(trial, keyed_results, embed_data, profile)
        rows.append(row)
        print(row)
    print(collections.Counter(row["type"] for row in rows if row["stored_accept"]))
    for trial, row in zip(trials, rows):
        live_dict = live_decision(
            trial, keyed_results, transcriber, embedder, live_profile
        )
        row.update(live_dict)
        print(format_row(row))
    print(
        "Live accepts:",
        collections.Counter(row["type"] for row in rows if row["live_accept"]),
    )


def build_live_profile(enrollment_ids, results, embedder) -> np.ndarray:
    enrollment_embeddings = []
    for enroll_id in enrollment_ids:
        path = results[enroll_id]["audio_path"]
        samples = load_audio(path)
        enrollment_embeddings.append(embedder.embed(samples))
    return enrollment_embeddings


def pick_trials(data, speaker, per_type) -> list[dict]:
    filtered_data = [
        entry
        for entry in data["eval_trials"][:]
        if entry["claimed_speaker"] == speaker
        if is_valid_code(entry["test_prompt"])
    ]
    final_data = []

    for trial in TRIAL_TYPES:
        count = 0
        for i in range(len(filtered_data)):
            if count == per_type:
                break
            if filtered_data[i]["trial_type"] == trial:
                final_data.append(filtered_data[i])
                count += 1
    return final_data


def give_enrollment_embeddings(embeddings, enrollment_ids):
    enrollment_clips = []
    for name in enrollment_ids:
        enrollment_clips.append(np.array(embeddings[name], dtype=np.float32))
    return enrollment_clips


def store_decision(trial, results, embeddings, profile) -> dict:
    sample_id = trial["test_sample_id"]
    transcript = results[sample_id]["asr_raw_transcript"]
    gate = lexical_match(transcript, trial["test_prompt"])
    embedding = np.array(embeddings[sample_id], dtype=np.float32)
    score = cosine_score(profile, embedding)
    if gate and speaker_accepts(score, DEFAULT_THRESHOLD):
        decision = True
    else:
        decision = False
    return {
        "type": trial["trial_type"],
        "code": trial["test_prompt"],
        "stored_gate": gate,
        "stored_score": score,
        "stored_accept": decision,
    }


def live_decision(trial, results, transcriber, embedder, profile) -> dict:
    sample_id = trial["test_sample_id"]
    samples = load_audio(results[sample_id]["audio_path"])
    now = datetime.now(UTC)
    challenge = Challenge(
        id=sample_id,
        code=trial["test_prompt"],
        issued_at=now,
        expires_at=now + ANSWER_WINDOW,
    )
    verify_result = verify_attempt(
        challenge,
        samples=samples,
        profile=profile,
        transcriber=transcriber,
        embedder=embedder,
        now=now,
        threshold=DEFAULT_THRESHOLD,
    )
    return {
        "live_transcript": verify_result.transcript,
        "live_outcome": verify_result.outcome,
        "live_score": verify_result.score,
        "live_accept": verify_result.accepted,
    }


def format_score(score):
    if score is None:
        return "-"
    return f"{score:.4f}"


def format_row(row):
    return (
        f"{row['type']}  {row['code']}  "
        f"stored: gate={row['stored_gate']!s:<5} "
        f"score={format_score(row['stored_score'])} "
        f"accept={row['stored_accept']!s:<5}  |  "
        f"live: heard={row['live_transcript']!r} "
        f"{row['live_outcome']} "
        f"score={format_score(row['live_score'])} "
        f"accept={row['live_accept']}"
    )


if __name__ == "__main__":
    main()
