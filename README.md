# Hemsa

*(hemsa = "whisper" in Arabic)*

Push-to-talk dictation for Windows. Hold a key (or click the floating orb), talk,
release, and clean text is typed at your cursor in whatever app you are in.

**Everything runs on your PC.** Your voice is never uploaded, there is no account,
no API key and no subscription. After the one-time model download, Hemsa works with
the internet switched off.

Free and open source (MIT). Built by Ahmed Al-Obaidi.

![Hemsa dictating into Notepad: hold the key, speak, the text appears at the cursor](docs/screenshots/demo.gif)

## Install

1. Download `HemsaSetup-x.y.z.exe` from the [latest release](https://github.com/ahmedco88/hemsa-STT/releases).
2. Run it. **Windows will warn you** - see [below](#windows-warnings).
3. On first launch Hemsa downloads the speech model (about 660 MB, once) and asks
   you to pick a microphone and a push-to-talk key. That is the whole setup.

Then: hold **Ctrl+Win**, speak, let go. Everything else lives in one window,
opened from the tray icon or by double-clicking the orb: Home, Meetings, Word list
and Settings down the side.

### Windows warnings

Hemsa is not code-signed, because a certificate that satisfies SmartScreen costs
several hundred dollars a year and this is a free app. Windows therefore shows two
warnings, and you should know what they look like before you meet them:

- **In your browser:** "HemsaSetup.exe isn't commonly downloaded." Choose Keep.
- **On launch:** a blue "Windows protected your PC" screen. Click **More info**,
  then **Run anyway**.

Both appear for any unsigned app regardless of what it does. If you would rather
not trust a binary from a stranger on the internet, that is the correct instinct:
run it from source instead (below) - it is the same code.

## What it looks like

Everything except the orb lives in one window. **Home** opens on your counters and
everything you have dictated recently, newest first. Hover a line to copy it back,
delete just that one, or star it to keep it past the 24 hours.

![Hemsa Home: words per minute, words dictated, typing saved, and today's dictations](docs/screenshots/home.png)

The floating orb sits above whatever you are working in and never takes your text
cursor. Click it to dictate, right-click it for the last transcript and the rest.

![The orb over Notepad after a dictation, with the text at the cursor](docs/screenshots/orb.png)

A finished meeting, summary and actions on the left, the labelled transcript on the
right. On a two-channel recording, **Me** is your microphone and **Them** is
everything else on the call. A microphone-only recording is not split that way -
see below.

![A finished meeting in Hemsa: summary and actions beside the labelled transcript](docs/screenshots/meetings.png)

Settings. The push-to-talk key, the microphone, four themes, and cleanup, which is
off unless you turn it on.

![Hemsa settings: push-to-talk key, microphone, theme, start with Windows, update check, cleanup](docs/screenshots/settings.png)

The **Word list** page is the one thing worth setting up. Type a name, place or term
the way it should be typed, one per line, and close spellings get corrected to it.
You never have to record what the model got wrong.

## Meetings

Hemsa can also record a meeting and write it up afterwards. It captures two
channels: your microphone, and whatever is coming out of your speakers, so both
sides of a call are transcribed and labelled.

The dropdown beside the recording dot switches that to **Microphone only** - for a
conversation in the room, a phone on speaker, or a PC whose speakers have no
loopback device. A mic-only recording has no second channel, so its transcript is
not split into Me and Them: everything reached the one microphone, and labelling
all of it "Me" would put the other person's words in your mouth.

Like dictation, all of it happens on your PC. Nothing is uploaded.

**Importing a file you already have** (`.m4a`, `.mp3`, `.wav`, `.mp4`) works in the
installed app, including phone voice recordings. It uses the audio codecs built into
Windows, so nothing extra is bundled. Other formats (`.ogg`, `.flac`, `.webm`) need
Hemsa run from source with `pip install av`. Details in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

**Optional Whisper for meetings.** Settings > Meetings can switch the transcription
engine from Parakeet to Whisper large-v3-turbo, with a language choice (English,
Arabic, auto-detect; Arabic is untested). It is for meetings and imported files only; Whisper is too
slow to dictate with. Whisper takes roughly as long as the recording on a CPU, and you supply
the model file (`ggml-large-v3-turbo-q5_0.bin`, in a `whisper-large-v3-turbo` folder
beside the Parakeet model folder). Hemsa never downloads it.

**Optional Cohere Transcribe 2 Nano for meetings and dictation.** A third meetings engine,
and the second dictation engine (Settings, Dictation), for 14 languages including Arabic.
Arabic dictation keeps the model's own words: the word list, cleanup, digit rules and spoken
commands are English only, so they are skipped (only the spacing is fitted to the cursor). It ran about 15-20x faster than
real time on a CPU-only test PC. Choosing it downloads the model once (about 270 MB) from
[whisperian/cohere-transcribe-2.0-nano-onnx](https://huggingface.co/whisperian/cohere-transcribe-2.0-nano-onnx),
pinned to one revision, then checks every file's checksum and unpacks it beside the
Parakeet model folder. Nothing is downloaded unless you choose Cohere. Like any model that writes
words one at a time, it can occasionally add a word nobody said, so check names and numbers.

**Three things to be clear about before you use it.**

- **Consent is your responsibility.** Hemsa records silently, and nobody around
  you has any way of knowing. Microphone-only mode makes that easy to forget: a
  microphone in a room records **everyone within earshot**, including people who
  never joined the conversation and were never asked. In several Australian
  states, and in many other places, recording a private conversation without
  every party's consent is an offence, whether or not you are part of that
  conversation. Get consent first, from everyone who can be heard.
- **A recorded consultation is a health record, and Hemsa is not a records
  system.** From the moment you press Record, the audio, the transcript and the
  summary are health information about an identified patient, and that is true
  whether or not the summary turns out to be any good. Hemsa stores all three
  **unencrypted** in `%LOCALAPPDATA%\Hemsa\`, on whatever PC you recorded on,
  behind nothing but your Windows login. Meetings are kept until you delete them
  by hand: there is no retention period, no audit trail, and no way to export or
  produce a recording in response to a patient request. Whether to record a
  consultation at all, what you tell the patient, how long you keep it, and how
  it relates to the record in your clinical software are decisions for you and
  your practice. Hemsa makes none of them and supports none of them.
- **The summary is machine-generated and unverified.** The transcript comes from a
  speech model and the summary and action list come from a small local language
  model. Both make mistakes: mishearings, missed points, and statements that are
  subtly wrong about who said what or what was decided. Action items carry no owner
  on purpose, because the model cannot reliably work out whose job something is.
  **Read the transcript before you rely on any of it.** It is a draft to check,
  never a record, and it is not suitable as a clinical or legal document.

## Ollama (optional, for cleanup and summaries)

Two features call a small language model on your PC through
[Ollama](https://ollama.com): the **AI cleanup** mode for dictation, and the
**summary and action list** for meetings. Everything else works without it.
Dictation, the word list and meeting *transcripts* never touch Ollama.

If Hemsa says *"Ollama is not running"*, nothing is broken and nothing is lost.
A meeting still records and still transcribes. Only the summary is skipped.

**Set it up once**

1. Install Ollama from [ollama.com/download](https://ollama.com/download).
2. Pull the model Hemsa uses:

   ```
   ollama pull qwen3.5:2b
   ```

**Start it**

Easiest: open **Meetings** in Hemsa. If Ollama is down it says so, and gives you a
**Start Ollama** button and a **Check again** button right under the warning. That
is the whole job, and you do not need the rest of this section.

Otherwise, Ollama has to be *running* before Hemsa can reach it. Either:

- Open the **Ollama** app from the Start menu. It sits in the system tray and
  starts itself with Windows from then on. This is the one to use if you want to
  stop thinking about it.
- Or run this in a terminal and leave the window open:

  ```
  ollama serve
  ```

**Check it is up**

Open <http://localhost:11434> in a browser. "Ollama is running" means you are
set. In Hemsa, the Settings page shows the same thing, and the Meetings page
warns you *before* you record rather than after.

Started it outside Hemsa while the warning was up? Press **Check again**. Hemsa
only re-checks at the moments that matter, so it will not notice on its own.

**Using a different model or machine**

**Settings > Ollama model** lists the models Ollama has on this PC, so you pick from
what is installed instead of typing a name. Your current model stays in the list even
when Ollama is stopped, so the setting is never rewritten behind your back, and the
status line underneath names the model if it cannot find it.

To add one, fetch it with Ollama first and it appears in the list:

```
ollama pull qwen3.5:2b
```

Hemsa does not download **Ollama** models for you (the speech model on first run is
the one thing it does fetch). An Ollama pull is a multi-gigabyte download with its own
progress output, and it belongs in a terminal where you can see it. **Models kept in
LM Studio, GPT4All or llama.cpp are not visible to Hemsa**: it speaks Ollama's API, so
a model has to be in Ollama.

🔴 **Before you trust a new model, dictate a question at it.** A small model will often
**answer** a dictated question rather than tidy it, which on a clinical note means
inventing a dose. Every 1B-class model tested here has done it, and so has `gemma3:4b`.

Hemsa rejects a reply carrying a number that was not in what you said, whether the model
writes it in digits or in words, and pastes what you actually said instead. Three things
follow, and all three matter:

- **It is a backstop, not a filter.** It cannot catch an answer that contains no number
  at all: "what is first line for hypertension" answered with a drug name goes through.
- **A refusal says so.** A small notice appears beside the orb, naming the number the
  model tried to add, and you get your own words instead. That matters because the
  alternative outcomes look identical on screen: a stopped Ollama also leaves you
  reading your own words, and without the notice you could not tell "it tried to hand
  me a dose" from "the model never ran". `%LOCALAPPDATA%\Hemsa\hemsa.log` keeps the
  same detail if you miss it.
- **"Checked" is not "safe".** `qwen3.5:2b` is the only model put through this and
  passed, and that is one dictated sentence, one run: a test case, not an evaluation.
  Settings says in amber when you choose a model that has not had even that.

`ollama_url` in
`%LOCALAPPDATA%\Hemsa\config.json` is editable too, if your Ollama is on another
machine on your network. Be careful swapping in something smaller than `qwen3.5:2b`: every 1B
model tested answered a dictated *question* instead of transcribing it, which for
a medical question means inventing a dose.


## How it works

- **Speech-to-text:** [Parakeet TDT 0.6B v2](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8)
  (int8, English) via [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), CPU only,
  around 40x real time. Model licence: CC-BY-4.0.
- **Optional second engine:** [Cohere Transcribe 2 Nano](https://huggingface.co/whisperian/cohere-transcribe-2.0-nano-onnx)
  via onnxruntime, for Arabic and 12 more languages (auto-detect included). Downloaded only
  if you choose it. Model licence: Apache-2.0.
- **Cleanup, in two flavours, off by default.** *Fast* is rules only: it drops
  "um" and "uh", fixes spacing and capitals, and writes numbers and units the way
  a note does, so "eighty kilograms" lands as "80 kg" and "sixteen" as "16". It is
  a lookup table, so it cannot invent a number that was never said. *Full* adds a
  small local model (`qwen3.5:2b`) via [Ollama](https://ollama.com), which also
  fixes real mishearings, and gets the same numbers-and-units pass afterwards;
  still entirely on-device.
- **Word list:** one column of names and jargon the model keeps getting wrong. An
  exact pass fixes spelling and case, then a local fuzzy pass (difflib, about 0.3 ms,
  no AI) catches the near-misses. It is built to refuse: an entry for "Claude" will
  not touch the ordinary word "cloud".
- **Meetings:** system audio is captured with WASAPI loopback (PyAudioWPatch)
  unless the source is set to microphone only, in which case no loopback device is
  opened at all;
  long recordings are cut on silence into chunks before transcription, and the
  summary uses the same local `qwen3.5:2b` as cleanup. Imported files are decoded
  with Windows' own codecs (PyAV too, when run from source). Meetings are stored in `%LOCALAPPDATA%\Hemsa\`, like everything else.
- **Live words:** while you hold the key, the pill shows a rough draft of what you
  have said so far (the last few seconds, re-read by the same dictation engine) and
  the icon of the app the text will land in. Turn it off in Settings when sharing
  your screen.
- **Voice commands:** say "new line", "new paragraph", "comma", "full stop" or
  "question mark" and the mark is written. "Period" and "colon" stay as words,
  because notes use them. An optional send phrase ("send it"), said last, presses
  Enter after typing. Any app can have its own cleanup mode.
- **Did it arrive?** Hemsa reads the text box back through Windows UI Automation
  (comtypes) after pasting, so the Copy text button appears when a paste really went
  missing. If you then retype a misheard word, it offers to add your spelling to the
  word list; it never adds one by itself. What it reads stays in memory, is never
  logged, and a password box is never read.
- **Offer to record calls (off by default):** when Teams, Zoom, Webex, Slack, Skype
  or WhatsApp opens the microphone, Hemsa asks whether to record the meeting. It never
  starts on its own, and calls in a browser are not noticed.
- Python 3.12, tkinter, pystray, packaged with PyInstaller.

### What touches the network

Four things, all optional and all visible:

| When | What | Goes where |
|---|---|---|
| First run | Downloads the speech model from Hugging Face | out to the internet, sends nothing about you |
| If you choose Cohere (meetings or dictation) | Downloads that model once from Hugging Face | out to the internet, sends nothing about you |
| If you tick "check for updates" | Asks GitHub for the latest version number | out to the internet, sends nothing about you |
| AI cleanup, or a meeting summary | Sends the text to Ollama | `localhost` only, unless you repoint `ollama_url` yourself |

The update check is **off by default**, and so is AI cleanup. There is no
telemetry, no analytics and no crash reporting.

To be exact about the third row, because it is the one that carries your words:
cleanup and summaries POST your dictated text or your meeting transcript to
whatever `ollama_url` in your config points at. **Out of the box that is
`http://localhost:11434`, a server on your own PC**, which is why Hemsa still
works with the internet switched off. If you edit `ollama_url` to reach an Ollama
on another machine, your text goes to that machine. Nothing else Hemsa does
transmits anything: your dictations, history, meetings, word list and settings
sit in `%LOCALAPPDATA%\Hemsa\` and are never sent anywhere.

## Run from source

```
git clone https://github.com/ahmedco88/hemsa-STT
cd hemsa-STT
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m hemsa
```

First launch runs the same setup and downloads the model to
`%LOCALAPPDATA%\Hemsa\models\parakeet-v2`. Already have the files? Point
`HEMSA_MODELS_DIR` at the folder and Hemsa will use them instead of downloading.

Other commands:

```
.venv\Scripts\python.exe -m hemsa --selftest
.venv\Scripts\python.exe -m pytest tests -q
```

## Build the installer

```
.venv\Scripts\pyinstaller.exe hemsa.spec --noconfirm
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\hemsa.iss
```

`dist\Hemsa\Hemsa.exe` is the packaged app; the installer lands in `installer\out\`.
The speech model is deliberately **not** bundled, which keeps the installer small
and lets the model live outside Program Files.

## Notes

- Windows shows the microphone-in-use indicator the whole time Hemsa runs. The mic
  stream is opened once and gated, because opening a device per keypress cost
  150-250 ms of lag on every single press.
- Uninstalling leaves your settings and the downloaded model in place unless you
  say otherwise, so reinstalling does not mean downloading 660 MB again.

## Licence

MIT - see [LICENSE](LICENSE). The speech model is licensed separately (CC-BY-4.0),
and the installed app bundles other people's libraries under their own licences:
see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md), which also explains why
the installer ships no ffmpeg at all (file import uses Windows' own codecs).
