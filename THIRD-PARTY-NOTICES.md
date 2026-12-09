# Third-party notices

Hemsa itself is MIT (see [LICENSE](LICENSE)). The installed application also
contains components written by other people, under their own licences. This file
lists them.

## Speech model

**Parakeet TDT 0.6B v2** (NVIDIA, int8 conversion by csukuangfj) - **CC-BY-4.0**.
Not bundled: it is downloaded on first run to `%LOCALAPPDATA%\Hemsa\models\`.

## Speech engine

**sherpa-onnx** (k2-fsa) - **Apache-2.0**. Bundled as DLLs.

## Audio capture

- **sounddevice** (Matthias Geier) - MIT, with **PortAudio** - MIT.
- **PyAudioWPatch** (s0d3s) - **Apache-2.0**, a patched PyAudio adding WASAPI
  loopback capture. Used for both channels of a meeting recording - the "them"
  channel needs the loopback patch, and the microphone goes through the same
  library. Dictation does not use it.

## Reading the text field back

**comtypes** (Thomas Heller and contributors) - **MIT**. Talks to Windows' own UI
Automation, so Hemsa can check that a paste arrived and notice a word you corrected
straight afterwards. What it reads stays in memory and is never written to disk or
the log.

## Whisper (optional, meetings only)

`pywhispercpp` (MIT) wraps `whisper.cpp` (MIT) and ships in the installer. The Whisper
model file (OpenAI large-v3-turbo, MIT, ggml Q5_0 conversion) is **not** bundled or
downloaded by Hemsa; the user supplies it. Dictation never uses Whisper.

## Cohere Transcribe 2 Nano (optional, meetings and dictation)

`onnxruntime` (MIT, Microsoft) ships in the installer, with its dependencies
`protobuf` (BSD-3), `flatbuffers` (Apache-2.0) and `packaging` (Apache-2.0/BSD-2). The
model is **not** bundled; Hemsa downloads it only when the user chooses Cohere. It is the
`whisperian/cohere-transcribe-2.0-nano-onnx` conversion (Apache-2.0) of Cohere Labs'
Cohere Transcribe 2 Nano (Apache-2.0), whose decoder is Masterx's Apache-2.0 ONNX
conversion. `hemsa/cohere_engine.py` ports that conversion's `transcribe.py` and
`unpack.py` (Apache-2.0) to numpy, so **that one file is Apache-2.0, not MIT**: its
full licence text ships as `licenses/Apache-2.0.txt`, in the repo and the installer.

## Media import (meetings) - NOT in the installer

The installed app imports `.m4a`, `.mp3`, `.wav` and `.mp4` through **Windows'
own Media Foundation codecs** (`hemsa/mf_decode.py`); nothing is bundled and there
is nothing to license. Formats Windows cannot play need **PyAV**, which is
deliberately **not bundled**. The installer contains no ffmpeg.

PyAV's Python wrapper is BSD-3-Clause, but its wheel also ships around 25
pre-built ffmpeg DLLs, and those are not BSD: ffmpeg itself is LGPL-3.0-or-later
(built `--enable-version3`), libiconv and libmp3lame are LGPL, and **libx264 and
libx265 are GPL-2.0-or-later** in their free builds. GPL libraries inside an MIT
installer would change the licence of the binary people download.

Hemsa only ever demuxes and decodes, never encodes, so those two encoders are
never called - but they cannot be removed one at a time. `avcodec` imports them
through its PE import table, so deleting them fails PyAV at `import av` with
"DLL load failed while importing _core" (measured, not assumed).

So the packaged app ships without it. Recording a meeting, transcribing it and
summarising it all work with no ffmpeg. Importing a format Windows cannot play
(ogg, flac, webm) works when you run Hemsa from source:

```
.venv\Scripts\python.exe -m pip install av
```

Doing that puts GPL libraries on your own machine, which is your business; it is
redistributing them that this project avoids.

## Other Python dependencies

`requests` (Apache-2.0), `numpy` (BSD-3), `Pillow` (MIT-CMU), `pystray` (LGPL-3.0),
`pyperclip` (BSD-3), `keyboard` (MIT), `certifi` (MPL-2.0).

`pystray` is LGPL-3.0 and is used as an unmodified library through its public API.

## Fonts

- **Instrument Serif** (Rodrigo Fuenzalida, Astrid Carolina Valdes) - **SIL Open Font
  Licence 1.1**. Bundled as `hemsa/fonts/InstrumentSerif-*.ttf`, licence text beside
  it (`OFL-InstrumentSerif.txt`).
- **Figtree** (Erik Kennedy) - **SIL Open Font Licence 1.1**. Bundled as
  `hemsa/fonts/Figtree-*.ttf`, licence text beside it (`OFL-Figtree.txt`).

Both are used unmodified and loaded for the Hemsa process only (nothing is installed
on the PC). The OFL reserves the font names; Hemsa does not rename them.
