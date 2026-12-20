# revcaptcha-service

A voice authentication system that uses the reverse voice CAPTCHA mechanism to authenticate users. It uses a two-stage sequential design which uses a lexical-matching stage and identity-matching stage to verify an authentication attempt. A user must enroll to the system by providing 5 or 10 voice recordings which are used as an enrollment centroid (vocal profile) of that user. In an authentication attempt, the user first has to read out each letter of a randomized 5-character alphanumeric prompt that the system provides to them. The user must read out this prompt in 10 seconds. The lexical gate checks if the content of the user's audio and the randomized text prompt match exactly. If so, the response audio will move on to the next stage, speaker verification. In speaker verification, a pre-trained speaker embedding model will turn the response audio into a fixed-length embedding. This embedding is scored against the target user's enrollment centroid embedding using cosine similarity. If the score is equal to or higher than the threshold, that attempt is authenticated.

## Setup
### Environment setup
Before you do anything, please change the current directory to the cloned folder:

```
cd .\revcaptcha-service\
```

Firstly, I recommend setting up a virtual environment in order to not clash with your global or other packages since the project needs different versions of packages to work.
You can use a venv virtual environment by typing or pasting this command at the terminal:

```
py -3.11 -m venv .venv
```

You can set any env name in place of ".venv".

If you prefer to use a Conda environment (from Anaconda 3), please use this command to setup:

```
conda create -n myenv python=3.11
```

You can set any env name in place of "myenv".


Please note that you must install and use Python 3.11 in any environment in order for the project to work.

You can activate the created virtual environment from the folder that contains it. The commands below use the name `.venv`; replace it with your own if you chose another name.

For venv:
On Windows Command Prompt
```
.venv\Scripts\activate
```

On Windows PowerShell
```
.venv\Scripts\Activate.ps1
```

On macOS or Unix:
```
source .venv/bin/activate
```

For conda:
```
conda activate myenv
```


### Dependencies
After activating the virtual environment, you must install the necessary requirements (including packages and dependencies) using the following command:

```
pip install .
```

If you also want the development tools:

```
pip install -e ".[dev]"
```
**IMPORTANT:** Please check if both torch and torchaudio are at version 2.8.0 by using
```
pip show torch torchaudio
```
If they are not, please reinstall using:
```
pip install torch==2.8.0 torchaudio==2.8.0
```

## Usage
You must run every command from the repository's root folder, `revcaptcha-service`, because the default `data` and `models` paths are relative to it.

You can use the service by calling `revcaptcha` with one of the two subcommands, `enroll` or `attempt`. The global option `--data` (short `-d`) sets the folder where profiles and the attempt log are stored. It defaults to `data`, and it goes before the subcommand: `revcaptcha --data "data" enroll ...`.

You can check the available options using: `revcaptcha -h`

### Enroll
Enroll builds a user's voice profile from the enrollment clips inside a folder. The subcommand looks like this:
```
revcaptcha --data "data" enroll --user ouro --clips clips\ouro --campp-dir models/campplus
```

You can check the available options using: `revcaptcha enroll -h`
These are the options of the subcommand:
- `--user` (`-u`): The name that you want to save the profile as. You must provide a valid user name of 1 to 32 characters, using only a–z, 0–9, - and _.
- `--clips` (`-c`): The folder that holds the user's enrollment clips. It must hold exactly 5 or 10 `.wav` or `.flac` files, each between 0.5 and 15 seconds long.
- `--campp-dir`: Optional. Defaults to "models/campplus". The folder that holds the CAM++ model files, `avg_model.pt` and `config.yaml`.

After running the subcommand successfully, this message will be printed:
```
Enrolled ouro from 5 clips : data\profiles\ouro.json
```

All built profiles are saved as JSON files in the "profiles" folder inside the `--data` folder.

### Attempt
Attempt verifies a live authentication attempt against an enrolled profile. After the models load, press Enter to see the code, read it aloud, and press Enter again when you finish. You have 10 seconds from the moment the code is shown.

The subcommand looks like this:
```
revcaptcha --data "data" attempt --user ouro --threshold 0.5387 --campp-dir models/campplus --whisper-model small
```

You can check the available options using: `revcaptcha attempt -h`
These are the options of the subcommand:
- `--user` (`-u`): The name of the profile that you want to verify against. You must provide a valid user name of 1 to 32 characters, using only a–z, 0–9, - and _. The profile must exist in the profiles folder of the `--data` folder.
- `--threshold`: Optional. A number from -1 to 1. By default, 0.5387 for a profile made from 5 clips and 0.5669 for one made from 10 clips.
- `--campp-dir`: Optional. Defaults to "models/campplus". The folder that holds the CAM++ model files.
- `--whisper-model`: Optional. Defaults to "small". The name of the Whisper model to use, such as `tiny`, `base` or `small`.

After the attempt, the command prints the code and your answer time, what Whisper heard (Stage 1), the speaker score (Stage 2) and the decision, which is one of four outcomes:
- Accepted: both the lexical gate and the speaker verification pass.
- Expired: you pressed Enter more than 10 seconds after the code was shown. Neither stage runs.
- Gate Rejected: the normalized transcript does not match the code exactly. Stage 2 does not run.
- Speaker Rejected: the cosine score is lower than the threshold.

Every attempt is appended to `attempts.jsonl` in the `--data` folder.

### Exit Codes
You may check the exit code of the last command, which helps with scripts and with issues.

On Windows PowerShell:
```
$LASTEXITCODE
```

If the exit code is:
- 0: Enroll saved the profile, or the attempt was accepted.
- 1: The attempt was rejected or expired.
- 2: The input is wrong: invalid arguments or user name, a missing profile, missing model files, no usable microphone, or a clips folder without exactly 5 or 10 readable clips.
- 3: A model failed to load.

## Run the service
### Needed Dependencies
You need to install the dependencies for development by using the comment:
```pip install -e ".[dev]:```

### Root Directory
The service must be run from the root directory, `revcaptcha-service` because the server app, and the routes are relative to it. It needs to read the app path for FastAPI in the pyproject.toml and the model directory, "campp-dir" is also relative to it.
``` cd revcaptcha-service ```

### Start the server
Once you are in the rootdirectory you can start the server for development using:
``` fastapi dev ```
Please wait for around 40 seconds for a cold first start for loading the two models. A usual start only takes about 5 seconds.

### Routes Doc
Once, the server has been started, you may check what routes are available in the FastAPI's autodocumentation at this url: http://127.0.0.1:8000/docs

#### /health
The route ```/health``` shows if the models has been loaded and how long it took for the models to load.

#### /users
The route ```\users``` has various methods that creates a user and how to get that user. 

### /challenges
The route ```\challenges``` issues a challenge code for the specified user and stores that challenge as one of the user's ongoing challenges.

#### /enroll
The route ```\enroll``` finds a user, builds a voice profile of them using the provided/uploaded clips and set their Enrollment to True.

#### /verify
The router ```\verify``` verifies an audio file, with the challenge ID against an enrolled user profile by checking if the trancription of th audio file matches the challenge code word for word and if the embedding of that file has a cosine score close enough to the targeted user profile.

### Calling the API from the PowerShell
You can use the ```Invoke-RESTMethod``` cmdlet in PowerShell to call the API. 
For creating users:
``` Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/users -ContentType "application/json" -Body '{"username": "yourusername"}' ```

For getting a challenge for the user after creating the user:
``` Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/challenges -ContentType "application/json" -Body '{"username": "yourusername"}' ```

### Enrolling a user (Only using DOCs and Timed Client for now)
The FastAPI server must be started and the models must be loaded.
- From the docs page: http://127.0.0.1:8000/docs, create a new user using the POST route ```/users/{username}```.

- After creating the user, you must enroll them using 5 or 10 enrollment clips. Use the POST route ```\enroll```, choosing the created user by using their username, and by providing 5 or 10 audio files using the Choose File and Add String Item (at least 5 times) buttons. 

- At another terminal, from the root directory, run the script: timed_client.py with the username:
``` python scripts/timed_client.py --user <username> ```
- This will output a challenge code for you to read out a lot
- Read the code aloud and press Enter when you are done
- A verify call will be made with your provided audio against the target profile and the outcome will be shown

You may also use ```curl``` to send the audio file directly along with the challenge ID.
- Get a challenge ID from the docs page using the GET route ```\challenges```. Copy that ID.
- Record yourself saying that challenge code and save it as a .wav file.
- You can now use curl to send the verification request:
``` curl.exe -F "challenge_id=<ID>" -F "audio=@your_audio_file.wav" http:127.0.0.1:8000/verify ```

### What verify answers
Sending a challenge ID and an audio file will give you a response with one of the three outcomes: "accepted", "rejected" or "expired"

### Retry Cap
We implied a retry cap of 3 consecutive tries. You may fail 3 times in a row to verify and afterwards, you will be locked out until the server restarts (This will be changed in the upcoming versions). 

## M1 results

### Live attempts from the terminal

I enrolled myself with five clips recorded through the project's own microphone code, then ran `revcaptcha attempt --user edgar` twelve times on 30 November 2026, in a quiet room, on an AMD Ryzen 7 5700X CPU. Every run used the default threshold for a five-clip profile, 0.5387, except run 12.

| # | Code | Kind of run | Whisper heard | Outcome | Exit code | Score | Answer (s) |
|---:|---|---|---|---|---:|---:|---:|
| 1 | IQELF | Right code | `I U E L F` | gate_rejected | 1 | – | 5.0 |
| 2 | EQTZ1 | Right code | *(nothing)* | gate_rejected | 1 | – | 5.3 |
| 3 | XHE7S | Right code | `X E 7` | gate_rejected | 1 | – | 4.9 |
| 4 | PL9S5 | Right code | `P. L. I. S. I.` | gate_rejected | 1 | – | 5.1 |
| 5 | DMHKC | Right code | `T-M-H-K-C.` | gate_rejected | 1 | – | 6.2 |
| 6 | 3ZCPI | Right code | `3, 2, 1, go!` | gate_rejected | 1 | – | 6.2 |
| 7 | GMHIH | Right code | `G M H I H` | accepted | 0 | 0.8023 | 6.6 |
| 8 | JA0CI | Right code | `J A 0 C I` | accepted | 0 | 0.7892 | 7.0 |
| 9 | DS7UG | Right code | `D S 7 U G` | accepted | 0 | 0.7676 | 6.3 |
| 10 | 8Y6W4 | Wrong code | `8, 1, 6, 7, 4.` | gate_rejected | 1 | – | 6.2 |
| 11 | F0LY4 | Too late | *(not run)* | expired | 1 | – | 13.9 |
| 12 | VSFAH | Right code, `--threshold 0.99` | `V S F A H` | speaker_rejected | 1 | 0.7675 | 6.2 |

- 4 of my 10 right-code readings passed the gate (runs 1 to 9 and 12). On the thesis's Track H data, Whisper small passed 73.6%. The failures are Whisper mishearing a character (Q as U, D as T), dropping characters, or hearing nothing at all.
- Every right-code reading that passed the gate also passed the voice check, with scores from 0.77 to 0.80 against 0.5387.
- My answers took 4.9 to 7.0 seconds, median 6.2, inside the 10-second window.
- Stage 1 (Whisper) took about 4.7 seconds per live attempt, and Stage 2 (CAM++) about 0.13 seconds.

### Replay of 20 Track H trials

`scripts/replay_track_h.py` replays 20 trials from the thesis's Track H evaluation set (claimed speaker `ouro`, five-clip enrollment, fold 1, five trials of each type) through `verify_attempt`, with both models running live. It compares each decision with the one computed from the thesis's stored Whisper transcripts and CAM++ embeddings.

| Trial type | Stored accepts | Live accepts | Decisions that agree |
|---|---:|---:|---:|
| TC: target, right code | 5 | 5 | 5 of 5 |
| TW: target, wrong code | 0 | 0 | 5 of 5 |
| IC: impostor, right code | 0 | 0 | 5 of 5 |
| IW: impostor, wrong code | 0 | 0 | 5 of 5 |

- All 20 decisions agree.
- Where both sides produced a score, the scores are identical to four decimals.
- The live profile, built from the five enrollment recordings, scores 1.0000 against the stored one.
- Live Whisper heard the same text as the stored transcripts in 19 of 20 trials. In the other, it wrote `a y l a h` where the stored transcript has `a-y-l-a-h`, and the normalization reads both as `AYLAH`.

The thesis data is not part of this repository. With it on your machine, run:

```
python scripts/replay_track_h.py --trials <path to trials.json> --results <path to stage1_results_H.json> --embeddings <path to embeddings_H_campp.json>
```

## M2 results

Measured on 18 Dec 2026 with my own voice and microphone, through `scripts/timed_client.py` against `fastapi dev`, with Whisper `small` and CAM++. I enrolled with 5 clips, so the speaker threshold was 0.5387. "Issue → arrival" is measured by the server, from issuing the challenge to the moment the full upload arrived. The client columns come from the timed client: the time until I pressed Enter, and the whole run including the models.

| # | What I did | Expected | Got | Score | Issue → arrival (s) | Client: answer (s) | Client: whole run (s) |
|---|---|---|---|---|---|---|---|
| 1 | Honest read, E B A 5 L | 200 accepted | 200 rejected (gate) | | 7.21 | 6.95 | 12.13 |
| 2 | Honest read, F 7 S 0 C | 200 accepted | 200 rejected (gate) | | 5.02 | 4.66 | 9.55 |
| 3 | Honest read, N F D J I | 200 accepted | 200 accepted | 0.779 | 5.78 | 5.41 | 14.98 |
| 4 | Honest read, Y D Y Q A | 200 accepted | 200 accepted | 0.771 | 5.79 | 5.44 | 10.59 |
| 5 | Honest read, Z 8 Z C K | 200 accepted | 200 accepted | 0.643 | 6.61 | 6.24 | 11.36 |
| 6 | Replayed run 3's recording with its own ID (curl.exe) | 404 | 404 "unknown or already used challenge" | | | | |
| 7 | Text file renamed `note.wav` | 422 | 422 | | | | |
| 8 | Waited before pressing Enter, K S 1 S 7 | 200 expired | 200 expired | | 23.48 | 23.13 | 23.55 |
| 9 | Read a wrong code (D Q 5 L 3) | 200 rejected | 200 rejected (gate) | | 3.54 | 3.23 | 8.23 |
| 10 | Read a wrong code (R 7 Z P X) | 200 rejected | 200 rejected (gate) | | 2.70 | 2.63 | 31.91 |
| 11 | Read a wrong code (F R 9 D Z) | 200 rejected | 200 rejected (gate) | | 2.53 | 2.20 | 6.96 |
| 12 | Timed client once more | 403 at `POST /challenges` | 403 "user edgar has exceeded their retry limit" | | | | |



## Limits

- **The threshold was not tuned for live use.** The default thresholds, 0.5387 for a five-clip profile and 0.5669 for ten, were chosen on the thesis's Track H data: 12 speakers, recorded through the thesis's web app and trimmed before scoring. The live command records through a different microphone and does not trim, which neither threshold has seen.
- **Data in memory:** Data currently lives in memory only and is not persisted. This will be changed with a Postgresql database later on.
- **Lockout in session:** Lockouts last until a server restart so they lockout a user until then. This will be changed.
- **Anyone can use any user:** User's profiles are easily usable by other users. 
- **Storage is plain files.** Profiles are JSON files in `data/profiles/`, and every attempt is appended to `data/attempts.jsonl`. There is no database and no locking, so it is meant for one person on one machine.
- **The models run on CPU only.** On a Ryzen 7 5700X, loading both models takes about 13 seconds, and a live attempt spends about 4.7 seconds in Whisper and 0.13 seconds in CAM++.
- **English only.** Whisper is run with `language="en"`.

## What works so far

- **Enrollment:** `revcaptcha enroll` builds a voice profile from 5 or 10 `.wav` or `.flac` clips and saves it to `data/profiles/<user>.json`, together with the model name and the clip names.
- **Live attempts:** `revcaptcha attempt` shows a fresh code, records your answer from the microphone, and verifies it within the 10-second window. It prints what Whisper heard, the speaker score and the decision, appends the attempt to `data/attempts.jsonl`, and exits with 0 when accepted and 1 when not.
- **Codes:** a code is 5 characters from A to Z (without O) and 0 to 9, with no character repeated next to itself and no two digits side by side. Each code expires 10 seconds after it is issued, and times must carry a time zone.
- **Lexical gate:** the transcript is upper-cased, punctuation becomes spaces, and spoken forms such as "ZED" are mapped to characters through the normalization map. The result must match the code exactly.
- **Audio loading:** any readable file between 0.5 and 15 seconds becomes a mono, 16 kHz, `float32` array, with a clear error for missing, unreadable, too short or too long files.
- **Speaker check:** CAM++ turns audio into a 512-number embedding. A profile is the normalized mean of the enrollment embeddings, and an attempt passes when its cosine score reaches the threshold for that profile's clip count.
- **Profile store:** it rejects invalid user names, profiles made by a different model, and profiles that are not unit length.
- **Replay check:** `scripts/replay_track_h.py` checks the whole decision against the thesis's stored results (see M1 results).
- **Web service:** `fastapi dev` starts the service from the repository root. Users, voice profiles, challenges, attempt records and failure counts are all kept in memory, so they are lost when the server restarts.
- **Users:** `POST /users` takes a JSON body with only `username` and answers 201 with `username`, `created_at` and `enrolled`. A name that already exists gets 409, and an invalid name or any extra field gets 422. `GET /users/{username}` answers 200 with the same fields, with `enrolled` true once the user has a voice profile, or 404 for an unknown user.
- **Enroll:** `POST /enroll` takes a form with `username` and exactly 5 or 10 audio files under `clips`, and answers 201 with `username` and `clips`. Each clip may be at most 8 MB (413 above that) and must be readable audio between 0.5 and 15 seconds (422 otherwise). Errors name the clip, such as "clip 3 out of 5". Every clip is read before any is embedded, so nothing is stored unless all of them load. The wrong number of clips gets 422, an unknown user 404, and enrolling a second time 409.
- **Challenges:** `POST /challenges` takes only `username` and answers 201 with `challenge_id`, a fresh 5-character `code` and `expires_at`, 10 seconds after it was issued. Any extra field gets 422, so the caller cannot choose the code's length or the window. An unknown user gets 404, a user with no voice profile 409, and a locked-out user 403.
- **Verify:** `POST /verify` takes a form with `challenge_id` and the answer under `audio`. It answers 200 with only `outcome`: `accepted`, `expired` or `rejected`. The score, and which stage said no, stay in the service's records and logs. The arrival time is read as soon as the request arrives, before the models run. The speaker threshold follows the profile's clip count: 0.5387 for 5 and 0.5669 for 10. A malformed challenge ID gets 422, an upload over 8 MB 413, and a file that is not readable audio 422.
- **Single use:** a challenge is taken and removed in one locked step, so a second answer to the same challenge gets 404 "unknown or already used challenge". The audio is checked before the challenge is taken, so an unreadable upload (422) does not use up the challenge.
- **Attempt records:** every judged or expired attempt is stored with its time, user, challenge ID, outcome (`accepted`, `expired`, `gate_rejected` or `speaker_rejected`), transcript, score and the time each model took. Each one also writes an info line to the terminal. An unknown or used challenge and a locked-out attempt write a warning line instead.
- **Retry cap:** three gate or speaker rejections in a row lock a user out. After that, both `POST /challenges` and `POST /verify` answer 403, while `GET /users/{username}` still works. An attempt is counted before the models run, so answers sent at the same moment cannot get past the cap. An expired attempt gives its count back, and a success resets the count to 0. A lockout lasts until the server restarts.
- **Timed client:** `python scripts/timed_client.py --user <name>` asks for a challenge, shows the code, records your answer from the microphone, saves it to `data/attempts/<challenge_id>.wav`, sends it to `/verify` and prints the outcome and its timings.
- **Models at startup:** Whisper and CAM++ load once, before the first request, and every request reuses them. `GET /health` reports `status`, `models_loaded` and `models_load_seconds`. Loading the models can make a cold start take up to 50 seconds.
- **Tests:** a plain `pytest` runs the fast tests with fake models, and the API tests also use a fixed clock and a seeded random source. `pytest -m slow` loads both real models and uses the microphone, and includes one enroll-and-verify run through the API with real speech.


## Models
Currently, we are using openai-whisper's Whisper Small model for our transcribing tasks and an English variant of CAM++ from the Hugging Face repository: `Wespeaker/wespeaker-voxceleb-campplus`. The CAM++ model lives inside `models/campplus/`.

## Lexical Gate pass rates on Track H
### Before Map Improvement
#### Dev
Pass Rate: 73.5%
239 out of 325 passes

#### Check
Pass Rate: 72.8%
118 out of 162 passes

### After Map Improvement
#### Dev
Pass Rate: 75.1%
244 out of 325 passes

#### Check
Pass Rate: 75.9%
123 out of 162 passes

## Performance on My Machine
**CPU**: AMD Ryzen 7 5700X 8-Core Processor

| Model | Input | Memory before (MB) | Memory after load (MB) | Load (s) | First call (s) | Average of next 10 (s) |
|---|---|---:|---:|---:|---:|---:|
| Whisper Small | 1 s | 36 | 1599 | 3.71 | 1.265 | 1.067 |
| Whisper Small | 4 s | 36 | 1599 | 3.71 | 1.135 | 1.135 |
| CAM++ | 1 s | 36 | 553 | 9.30 | 0.046 | 0.041 |
| CAM++ | 4 s | 36 | 553 | 9.30 | 0.095 | 0.090 |

## Test Clips
Inside `src\revcaptcha\tests\data`, we have included clips that are under the license [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.en). You can check the README.md file inside the folder for more details.

## Running the tests
This is only for installations with development tools. Once you have completed the installation and setup, run the tests from the repository's root folder:

```
pytest
```
All tests should pass in a few seconds.

You can also test the Whisper and CAM++ models and the microphone using the slow tests, which a plain `pytest` call deselects by default:
```
pytest -m slow
```
All slow tests should pass.

**IMPORTANT:** Please note that a slow test may sometimes fail because the transcription can differ between runs. In that case, please rerun the tests.
