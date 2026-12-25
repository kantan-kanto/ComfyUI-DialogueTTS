"""ComfyUI nodes for Irodori-TTS v5."""

import hashlib
import os
import sys
import tempfile

import folder_paths
import torch
from comfy_api.latest import io

from .dialogue import (
    parse_dialogue_segments_json,
    resolve_dialogue_voice,
    synthesize_dialogue,
)
from .nodes import _available_devices, _resolve_v2_codec_path

# The runtime is imported when a node runs, so that a problem with the v5 dependencies
# does not take the v2 nodes down with it.

IO_IRODORI_V5_MODEL = io.Custom("IRODORI_V5_MODEL")
IO_IRODORI_V5_VOICE = io.Custom("IRODORI_V5_VOICE")

CATEGORY = "DialogueTTS/IrodoriTTS-v5"
NO_REF_AUDIO = "none"
PRECISIONS = ["fp32", "bf16", "fp16"]
REF_AND_CAPTION_ERROR = (
    "ref_audio and voice_caption cannot be used together. "
    "Set ref_audio to 'none' or clear voice_caption."
)


def _available_v5_devices():
    """The v2 devices plus Intel GPUs, which only v5 supports. The preferred one is first."""
    devices = _available_devices()
    if hasattr(torch, "xpu") and torch.xpu.is_available():
        devices.insert(devices.index("cpu"), "xpu")
    return devices


def _sampling_inputs():
    """Sampling widgets shared by the Sampler and Dialogue TTS nodes."""
    return [
        io.Int.Input("num_steps", default=40, min=1, max=120),
        io.Combo.Input("cfg_guidance_mode", options=["independent", "alternating"], default="independent"),
        io.Float.Input("cfg_scale_text", default=3.0, min=0.0, max=10.0, step=0.1),
        io.Float.Input("cfg_scale_speaker", default=5.0, min=0.0, max=10.0, step=0.1, tooltip="Strength of the reference audio"),
        io.Float.Input("cfg_scale_voice", default=3.0, min=0.0, max=10.0, step=0.1, tooltip="Strength of voice_caption"),
        io.Float.Input("cfg_scale_style", default=5.0, min=0.0, max=10.0, step=0.1, tooltip="Strength of style_caption"),
        io.Float.Input("cfg_scale_tag", default=5.0, min=0.0, max=10.0, step=0.1, tooltip="Strength of [...] and <tag>...</tag> in the text"),
        io.Float.Input("duration_scale", default=1.0, min=0.5, max=2.0, step=0.05, tooltip="Multiplies the predicted length. > 1.0 is slower, < 1.0 is faster"),
    ]


def _build_sampling_request(*, text, seed, voice, style=None, seconds=None, **sampling):
    from .irodori_tts_v5.inference_runtime import SamplingRequest

    voice = voice or {}
    normalize = voice.get("normalize_ref_audio", True)
    return SamplingRequest(
        text=text,
        seed=seed,
        seconds=seconds,
        ref_wav=voice.get("ref_wav"),
        ref_normalize_db=-16.0 if normalize else None,
        ref_ensure_max=normalize,
        max_ref_seconds=voice.get("max_ref_seconds"),
        voice_caption=voice.get("voice_caption") or None,
        style_caption=style or voice.get("style_caption") or None,
        **sampling,
    )


# ===============================================
# Irodori v5 Model Loader
# ===============================================
class IrodoriTTS_v5ModelLoader(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        devices = _available_v5_devices()
        return io.Schema(
            node_id="IrodoriTTS-v5ModelLoader",
            display_name="IrodoriTTS-v5 Model Loader",
            category=CATEGORY,
            inputs=[
                io.Combo.Input("model_name", options=folder_paths.get_filename_list("checkpoints")),
                io.Combo.Input("model_device", options=devices),
                io.Combo.Input("model_precision", options=PRECISIONS, tooltip="bf16 requires CUDA or XPU, fp16 requires CUDA"),
                io.Combo.Input("codec_device", options=devices),
                io.Combo.Input("codec_precision", options=PRECISIONS, tooltip="bf16 requires CUDA or XPU, fp16 requires CUDA"),
                io.Boolean.Input("enable_watermark", default=False, tooltip="Requires the optional silentcipher package"),
            ],
            outputs=[IO_IRODORI_V5_MODEL.Output(display_name="irodori_v5_model")],
        )

    @classmethod
    def execute(cls, model_name, model_device, model_precision, codec_device, codec_precision, enable_watermark):
        from .irodori_tts_v5.inference_runtime import RuntimeKey, get_cached_runtime

        runtime, _ = get_cached_runtime(
            RuntimeKey(
                checkpoint=folder_paths.get_full_path_or_raise("checkpoints", model_name),
                model_device=model_device,
                model_precision=model_precision,
                # v5 uses the same codec as v2.
                codec_repo=_resolve_v2_codec_path(),
                codec_device=codec_device,
                codec_precision=codec_precision,
                enable_watermark=enable_watermark,
            )
        )
        return io.NodeOutput(runtime)


# ===============================================
# Irodori v5 Voice
# ===============================================
class IrodoriTTS_v5Voice(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        input_dir = folder_paths.get_input_directory()
        files = folder_paths.filter_files_content_types(os.listdir(input_dir), ["audio", "video"])

        return io.Schema(
            node_id="IrodoriTTS-v5Voice",
            display_name="IrodoriTTS-v5 Voice",
            category=CATEGORY,
            inputs=[
                io.Combo.Input("ref_audio", options=[NO_REF_AUDIO, *files], tooltip="Voice to clone. Use either this or voice_caption"),
                io.Boolean.Input("normalize_ref_audio", default=True),
                io.Float.Input("max_ref_seconds", default=120.0, min=1.0, max=120.0, step=1.0),
                io.String.Input("voice_caption", multiline=True, default="", placeholder="voice_caption: who speaks (without ref_audio)"),
                io.String.Input("style_caption", multiline=True, default="", placeholder="style_caption: how it is spoken"),
            ],
            outputs=[IO_IRODORI_V5_VOICE.Output(display_name="voice")],
        )

    @classmethod
    def execute(cls, ref_audio, normalize_ref_audio, max_ref_seconds, voice_caption, style_caption):
        voice_caption = voice_caption.strip()
        ref_wav = None if ref_audio == NO_REF_AUDIO else folder_paths.get_annotated_filepath(ref_audio)
        if ref_wav and voice_caption:
            raise ValueError(REF_AND_CAPTION_ERROR)
        return io.NodeOutput(
            {
                "ref_wav": ref_wav,
                "normalize_ref_audio": normalize_ref_audio,
                "max_ref_seconds": max_ref_seconds,
                "voice_caption": voice_caption,
                "style_caption": style_caption.strip(),
            }
        )

    @classmethod
    def fingerprint_inputs(cls, ref_audio, **kwargs):
        if ref_audio == NO_REF_AUDIO:
            return ""
        with open(folder_paths.get_annotated_filepath(ref_audio), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    @classmethod
    def validate_inputs(cls, ref_audio, voice_caption=None):
        if ref_audio == NO_REF_AUDIO:
            return True
        if not folder_paths.exists_annotated_filepath(ref_audio):
            return "Invalid audio file: {}".format(ref_audio)
        if (voice_caption or "").strip():
            return REF_AND_CAPTION_ERROR
        return True


# ===============================================
# Irodori v5 Sampler
# ===============================================
class IrodoriTTS_v5Sampler(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="IrodoriTTS-v5Sampler",
            display_name="IrodoriTTS-v5 Sampler",
            category=CATEGORY,
            inputs=[
                IO_IRODORI_V5_MODEL.Input("model", display_name="irodori_v5_model"),
                io.String.Input("text", multiline=True),
                io.Int.Input("seed", default=0, min=0, max=sys.maxsize),
                *_sampling_inputs(),
                io.Float.Input("seconds", default=0.0, min=0.0, max=60.0, step=0.1, tooltip="0 = predict the length from the text"),
                IO_IRODORI_V5_VOICE.Input("voice", optional=True),
            ],
            outputs=[io.Audio.Output()],
        )

    @classmethod
    def execute(cls, model, text, seed, seconds, voice=None, **sampling):
        req = _build_sampling_request(
            text=text,
            seed=seed,
            voice=voice,
            seconds=seconds if seconds > 0 else None,
            **sampling,
        )
        result = model.synthesize(req, log_fn=print)
        return io.NodeOutput({"waveform": result.audio.unsqueeze(0), "sample_rate": result.sample_rate})


# ===============================================
# Irodori v5 Dialogue TTS
# ===============================================
class IrodoriTTS_v5DialogueTTS(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="IrodoriTTS-v5DialogueTTS",
            display_name="IrodoriTTS-v5 Dialogue TTS",
            category=CATEGORY,
            inputs=[
                IO_IRODORI_V5_MODEL.Input("model", display_name="irodori_v5_model"),
                io.String.Input("dialogue_segments_json", multiline=True),
                io.String.Input("speaker_a_key", default="A"),
                io.String.Input("speaker_b_key", default="B"),
                io.Int.Input("seed", default=0, min=0, max=sys.maxsize),
                io.Combo.Input(
                    "seed_mode",
                    options=["increment_per_utterance", "fixed", "randomize"],
                    default="increment_per_utterance",
                ),
                *_sampling_inputs(),
                io.Int.Input("silence_ms", default=300, min=0, max=10000, step=10),
                io.Int.Input("fade_ms", default=10, min=0, max=200, step=1),
                io.Int.Input("max_utterances", default=100, min=0, max=1000, step=1),
                io.Boolean.Input("skip_empty_text", default=True),
                io.Combo.Input(
                    "unknown_speaker_policy",
                    options=["error", "skip", "use_a", "use_b"],
                    default="error",
                ),
                IO_IRODORI_V5_VOICE.Input("voice_a", optional=True),
                IO_IRODORI_V5_VOICE.Input("voice_b", optional=True),
            ],
            outputs=[
                io.Audio.Output(display_name="combined_audio"),
                io.String.Output(display_name="dialogue_timing_json"),
                io.String.Output(display_name="log_text"),
            ],
        )

    @classmethod
    def execute(
        cls,
        model,
        dialogue_segments_json,
        speaker_a_key,
        speaker_b_key,
        seed,
        seed_mode,
        silence_ms,
        fade_ms,
        max_utterances,
        skip_empty_text,
        unknown_speaker_policy,
        voice_a=None,
        voice_b=None,
        **sampling,
    ):
        from .irodori_tts_v5.inference_runtime import save_wav

        utterances = parse_dialogue_segments_json(
            dialogue_segments_json,
            max_utterances=max_utterances,
            skip_empty_text=skip_empty_text,
        )
        # Copies, because a voice without reference audio is completed below.
        voice_a = dict(voice_a or {})
        voice_b = dict(voice_b or {})
        speaker_a_key = str(speaker_a_key or "A").strip()
        speaker_b_key = str(speaker_b_key or "B").strip()

        def resolve_voice(speaker):
            return resolve_dialogue_voice(
                speaker=speaker,
                speaker_a_key=speaker_a_key,
                speaker_b_key=speaker_b_key,
                voice_a=voice_a,
                voice_b=voice_b,
                unknown_speaker_policy=unknown_speaker_policy,
            )

        temp_root = folder_paths.get_temp_directory()
        os.makedirs(temp_root, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp_root, ignore_cleanup_errors=True) as temp_dir:

            def synthesize(utterance, voice, utterance_seed):
                req = _build_sampling_request(
                    text=utterance["text"],
                    seed=utterance_seed,
                    voice=voice,
                    style=utterance["style"],
                    **sampling,
                )
                result = model.synthesize(req, log_fn=print)
                if not voice.get("ref_wav"):
                    # Without reference audio every seed gives another voice, even with the
                    # same caption. Keep the voice of the speaker's first utterance.
                    name = "voice_a.wav" if voice is voice_a else "voice_b.wav"
                    path = os.path.join(temp_dir, name)
                    save_wav(path, result.audio, result.sample_rate)
                    voice.update(ref_wav=path, voice_caption="")
                return result

            out_audio, timing_json, log_text = synthesize_dialogue(
                utterances,
                resolve_voice=resolve_voice,
                synthesize=synthesize,
                sample_rate=model.codec.decode_sample_rate,
                seed=seed,
                seed_mode=seed_mode,
                silence_ms=silence_ms,
                fade_ms=fade_ms,
                label="IrodoriTTS-v5 Dialogue TTS",
            )
        return io.NodeOutput(out_audio, timing_json, log_text)
