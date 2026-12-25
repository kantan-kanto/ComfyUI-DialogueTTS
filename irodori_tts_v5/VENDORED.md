# Vendored Irodori-TTS v5 inference code

- Source: https://github.com/Aratako/Irodori-TTS
- Commit: `7f0f5ff6230574677b7cdfe6152fce781a02e3f4` (2026-12-24)
- License: MIT, see `LICENSE` in this folder

## Not included

- Training: `training/`, `optim.py`, `initialization.py`, and the dataset classes of
  `dataset.py` (only `pad_latents` is kept)
- Triton and CuTe DSL kernels for NVIDIA GPUs: `kernels/triton`, `kernels/cutedsl`,
  `kernels/tuning`, `kernels/f16_dispatcher.py`, `kernels/blas.py`,
  `conditioning_graphs.py`, `dacvae_f16.py`

## Changes

Apply these again when updating to a newer upstream commit.

- `config.py`: no type parameter syntax, so that Python 3.10 can import it
- `encoders.py`: `no_init_weights` is also found in transformers 4, and ModernBERT is
  imported with `torch.compile` switched off (its import fails on Windows with cp932)
- `tokenizer.py`: reads the bundled `tokenizer.json` directly, because the tokenizer class
  named in `tokenizer_config.json` exists only in transformers 5; never downloads
- `devices.py`: `supports_triton_kernels` returns False
- `inference_runtime.py`: `RuntimeKey.enable_watermark`
- `audio_io.py`: audio files go through `../audio_files.py`, which works without torchcodec
- `attention.py`, `kernels/`: no `IRODORI_ATTENTION_BACKEND` and `IRODORI_SDPA_CUDNN`
  environment variables
- `velocity_graphs.py`, `rf.py`, `meanflow.py`: `bind` of the velocity graphs is named
  `prepare`, because the Comfy Registry scan takes a `bind` call for network code
