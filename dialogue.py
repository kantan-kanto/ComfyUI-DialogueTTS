"""Dialogue script parsing and joining, shared by all TTS backends."""

import json

import torch


def parse_dialogue_segments_json(dialogue_segments_json, max_utterances, skip_empty_text):
    try:
        data = json.loads(str(dialogue_segments_json or ""))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid dialogue_segments_json: {exc}") from exc

    utterances = data.get("utterances")
    if not isinstance(utterances, list):
        raise ValueError("dialogue_segments_json must contain an utterances list.")

    parsed = []
    limit = max(0, int(max_utterances))
    for fallback_index, item in enumerate(utterances, start=1):
        if limit and len(parsed) >= limit:
            break
        if not isinstance(item, dict):
            raise ValueError(f"utterances[{fallback_index - 1}] must be an object.")

        speaker = str(item.get("speaker", "")).strip()
        text = str(item.get("text", "")).strip()
        if skip_empty_text and not text:
            continue

        parsed.append(
            {
                "index": item.get("index", fallback_index),
                "speaker": speaker,
                "text": text,
                "style": str(item.get("style") or "").strip(),
            }
        )

    return parsed


def resolve_dialogue_voice(speaker, speaker_a_key, speaker_b_key, voice_a, voice_b, unknown_speaker_policy):
    if speaker == speaker_a_key:
        return voice_a
    if speaker == speaker_b_key:
        return voice_b
    if unknown_speaker_policy == "skip":
        return None
    if unknown_speaker_policy == "use_a":
        return voice_a
    if unknown_speaker_policy == "use_b":
        return voice_b
    raise ValueError(f"Unknown dialogue speaker: {speaker!r}")


def _resolve_dialogue_seed(seed, seed_mode, utterance_offset):
    if seed_mode == "fixed":
        return int(seed)
    if seed_mode == "randomize":
        return None
    return int(seed) + int(utterance_offset)


def _apply_edge_fade(audio, sample_rate, fade_ms):
    fade_samples = int(int(sample_rate) * max(0, int(fade_ms)) / 1000)
    if fade_samples <= 0 or audio.shape[-1] <= 1:
        return audio

    fade_samples = min(fade_samples, max(1, int(audio.shape[-1]) // 2))
    if fade_samples <= 0:
        return audio

    faded = audio.clone()
    fade_in = torch.linspace(
        0.0,
        1.0,
        fade_samples,
        dtype=faded.dtype,
        device=faded.device,
    ).view(1, -1)
    fade_out = torch.linspace(
        1.0,
        0.0,
        fade_samples,
        dtype=faded.dtype,
        device=faded.device,
    ).view(1, -1)
    faded[:, :fade_samples] = faded[:, :fade_samples] * fade_in
    faded[:, -fade_samples:] = faded[:, -fade_samples:] * fade_out
    return faded


def synthesize_dialogue(
    utterances,
    *,
    resolve_voice,
    synthesize,
    sample_rate,
    seed,
    seed_mode,
    silence_ms,
    fade_ms,
    label,
):
    """Synthesize the utterances in order and join them into one track.

    ``resolve_voice(speaker)`` returns the voice of a speaker, or None to skip the utterance.
    ``synthesize(utterance, voice, seed)`` returns a result with ``audio`` and ``sample_rate``.
    Returns (ComfyUI audio, timing JSON, log text).
    """
    sample_rate = int(sample_rate)
    silence_samples = int(sample_rate * max(0, int(silence_ms)) / 1000)
    silence = None

    audio_parts = []
    timing_items = []
    log_lines = []
    cursor_samples = 0
    total_utterances = len(utterances)

    def log(message):
        line = f"[{label}] {message}"
        print(line)
        log_lines.append(line)

    for offset, utterance in enumerate(utterances):
        speaker = utterance["speaker"]
        position = f"utterance {offset + 1}/{total_utterances} index={utterance['index']} speaker={speaker}"
        voice = resolve_voice(speaker)
        if voice is None:
            log(f"skip {position}")
            continue

        utterance_seed = _resolve_dialogue_seed(seed, seed_mode, offset)
        log(f"processing {position} seed={utterance_seed}")

        result = synthesize(utterance, voice, utterance_seed)
        if int(result.sample_rate) != sample_rate:
            raise ValueError(
                f"Unexpected sample rate change: {result.sample_rate} != {sample_rate}"
            )

        audio = result.audio
        if audio.dim() == 1:
            audio = audio.unsqueeze(0)
        if audio.dim() != 2:
            raise ValueError(f"Expected utterance audio [channels, samples], got shape {tuple(audio.shape)}")

        audio = _apply_edge_fade(audio, sample_rate=sample_rate, fade_ms=fade_ms)

        if silence_samples > 0 and audio_parts:
            if silence is None or silence.shape[0] != audio.shape[0]:
                silence = torch.zeros(
                    (audio.shape[0], silence_samples),
                    dtype=audio.dtype,
                    device=audio.device,
                )
            audio_parts.append(silence)
            cursor_samples += silence_samples

        start_samples = cursor_samples
        audio_parts.append(audio)
        cursor_samples += int(audio.shape[-1])

        timing_items.append(
            {
                "index": utterance["index"],
                "speaker": speaker,
                "start_sec": start_samples / sample_rate,
                "end_sec": cursor_samples / sample_rate,
                "text": utterance["text"],
            }
        )
        log(f"completed {position} seed={utterance_seed} samples={audio.shape[-1]}")

    if audio_parts:
        combined = torch.cat(audio_parts, dim=-1)
    else:
        combined = torch.zeros((1, 1), dtype=torch.float32)

    out_audio = {"waveform": combined.unsqueeze(0), "sample_rate": sample_rate}
    timing_json = json.dumps(
        {
            "schema": "kantan.dialogue_timing.v1",
            "sample_rate": sample_rate,
            "silence_ms": int(silence_ms),
            "fade_ms": int(fade_ms),
            "utterances": timing_items,
        },
        ensure_ascii=False,
    )
    return out_audio, timing_json, "\n".join(log_lines)
