# Cuts Maker AI

Cuts Maker AI turns long-form podcast and video recordings into short, standalone highlight clips through local transcription, highlight discovery, optional human curation, and media cutting.

## Language

### Media & Jobs

**Source Media**:
An original long-form audio or video recording submitted for highlight extraction. When an audio recording has a matching video recording with the same base name, both represent the same **Source Media** episode.
_Avoid_: Input file, raw file, upload

**Job**:
A single processing run of **Source Media** through the four **Stages** (`ingest`, `transcribe`, `analyze`, `cut`), either in **Auto-Cut Mode** or **Review Mode**.
_Avoid_: Task, pipeline task, process

**Stage**:
One of the four ordered phases of a **Job**: `ingest`, `transcribe`, `analyze`, or `cut`.
_Avoid_: Step, phase

**Auto-Cut Mode**:
A **Job** execution mode that runs all four **Stages** continuously to produce **Rendered Clips** without pausing for human curation.
_Avoid_: Direct mode, fast mode

**Review Mode**:
A **Job** execution mode that pauses after the `analyze` **Stage** (`awaiting_review`) so a curator can inspect, adjust timestamps or titles, and approve **Candidate Cuts** before running the `cut` **Stage**.
_Avoid_: Manual mode, pause mode

### Transcription & Curation

**Transcript**:
The complete timestamped text and word-level timing extracted from **Source Media**, composed of ordered **Transcript Segments**.
_Avoid_: Captions, text dump

**Transcript Segment**:
A contiguous spoken phrase within a **Transcript** bounded by start and end timestamps in seconds.
_Avoid_: Line, utterance, chunk

**Candidate Cut**:
A highlight time range proposed during the `analyze` **Stage** from a **Transcript**, scored from 1 to 10 with a category label (`funny`, `insightful`, `story`, `controversial`, `highlight`), title, and editorial reason.
_Avoid_: Raw cut, suggestion, snippet

**Curated Cut**:
A **Candidate Cut** reviewed by a human (or auto-approved in **Auto-Cut Mode**) with an approval decision and optional adjusted start/end timestamps, title, and notes.
_Avoid_: Feedback item, edited cut

**Rendered Clip**:
A standalone exported video or audio file produced during the `cut` **Stage** from an approved **Curated Cut**, optionally with burned subtitles.
_Avoid_: Output file, cut file, export

### Formats, Framing & Editorial Intelligence

**Cut Format**:
The target editorial format of a **Candidate Cut**, **Curated Cut**, or **Rendered Clip**: either `video_cut` (horizontal 16:9 long-form highlight, typically 5 to 25 minutes) or `short` (vertical 9:16 short-form clip, 30 to 179 seconds for YouTube Shorts).
_Avoid_: Clip type, aspect mode

**Output Mode**:
The format selection configured on a **Job**: `video_cut`, `short`, or `both`.
_Avoid_: Generation mode, format flag

**Framing Mode**:
How horizontal **Source Media** is reframed into vertical 9:16 for a `short` **Rendered Clip**: `center_crop` (full-bleed center crop) or `blur_background` (centered 16:9 frame over a blurred vertical canvas).
_Avoid_: Crop style, vertical layout

**Editorial Profile**:
A reusable document describing the channel's tone, audience humor, retention hooks, and positive/negative curation examples used to guide highlight discovery during the `analyze` **Stage**.
_Avoid_: Prompt file, system template

**Child Job**:
A **Job** derived from an existing `video_cut` **Rendered Clip** to discover and render `short` clips from that clip's time range, reusing the parent's **Transcript** without re-transcribing.
_Avoid_: Sub-job, follow-up task
