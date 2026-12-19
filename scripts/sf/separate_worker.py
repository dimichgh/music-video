"""htdemucs four-stem separation, saved with soundfile (newer torchaudio needs torchcodec to save).

    python separate_worker.py <song> <out_dir> <device>
Runs in its own process so the model's memory is freed when it exits.
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from demucs.apply import apply_model
from demucs.pretrained import get_model
from julius import resample_frac


def main(song: str, out: str, device: str) -> None:
    model = get_model("htdemucs")
    model.eval()
    y, sr = sf.read(song, always_2d=True, dtype="float32")            # (n, ch)
    wav = torch.from_numpy(y.T.copy())
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    wav = wav[:2]
    if sr != model.samplerate:
        wav = resample_frac(wav, sr, model.samplerate)
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        sources = apply_model(model, ((wav - mean) / std)[None], device=device, split=True, overlap=0.25,
                              progress=False)[0]
    sources = sources * std + mean
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, src in zip(model.sources, sources):
        x = src.cpu()
        if sr != model.samplerate:                                     # back to the song's own rate
            x = resample_frac(x, model.samplerate, sr)
        sf.write(out_dir / f"{name}.wav", np.clip(x.numpy().T, -1, 1), sr, subtype="PCM_16")
    print("ok", ",".join(model.sources), sr)


if __name__ == "__main__":
    main(*sys.argv[1:4])
