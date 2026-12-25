"""Reading and writing audio files without requiring torchcodec."""

import torch
import torchaudio


def load_audio(path):
    """Read an audio file as (waveform (channels, samples) float32, sample rate in Hz)."""
    path = str(path)
    try:
        return torchaudio.load(path)
    except (ImportError, RuntimeError):
        # Newer torchaudio needs a torchcodec that matches torch. ComfyUI always has PyAV.
        return _load_with_av(path)


def _load_with_av(path):
    import av

    with av.open(path) as container:
        if not container.streams.audio:
            raise ValueError(f"No audio found in: {path}")
        stream = container.streams.audio[0]
        sample_rate = stream.rate
        resampler = av.AudioResampler(format="fltp", rate=sample_rate)
        chunks = []
        for frame in container.decode(stream):
            chunks += [torch.from_numpy(f.to_ndarray()) for f in resampler.resample(frame)]
        chunks += [torch.from_numpy(f.to_ndarray()) for f in resampler.resample(None)]
    if not chunks:
        raise ValueError(f"No audio found in: {path}")
    return torch.cat(chunks, dim=1), sample_rate


def save_audio(path, audio, sample_rate):
    """Write a waveform (channels, samples) to a file."""
    audio = audio.detach().to(device="cpu", dtype=torch.float32)
    try:
        torchaudio.save(str(path), audio, sample_rate)
    except (ImportError, RuntimeError):
        import soundfile as sf

        sf.write(str(path), audio.T.numpy(), sample_rate)
