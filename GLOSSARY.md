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
