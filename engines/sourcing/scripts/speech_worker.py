# -*- coding: utf-8 -*-
"""独立语音 worker：跑在仓库内 voice 环境（engines/sourcing/voice/.venv）下，stdout 只输出一行 JSON。

转写走 onnxruntime 的 Whisper ONNX 管线（torch-free）：
  av 解码 -> numpy log-mel -> encoder -> decoder 循环(KV 缓存 + suppress) -> tokenizers 解码。
不 import sourcing 任何模块；依赖全部装进 voice venv。
子命令：transcribe / speak / probe；失败不 print JSON，靠 returncode/stderr 说话。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_MODEL_DIR = str(Path(__file__).resolve().parents[1] / "voice" / "models" / "whisper-ort")


# ---------------------------------------------------------------- STT（onnxruntime Whisper）
def _load_audio_16k(path: str):
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            for f in resampler.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
    if not chunks:
        return None
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def _log_mel(audio, mel_npz: str):
    import numpy as np

    n_fft, hop = 400, 160
    n_samples = 16000 * 30
    audio = np.pad(audio, (0, n_samples - len(audio))) if len(audio) < n_samples else audio[:n_samples]
    mel = np.load(mel_npz)["mel_80"].astype(np.float32)
    pad = n_fft // 2
    x = np.pad(audio, (pad, pad), mode="reflect")
    n_frames = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n_frames)[:, None]
    frames = x[idx].astype(np.float32) * np.hanning(n_fft).astype(np.float32)
    spectrum = np.fft.rfft(frames, n=n_fft, axis=1)
    mag = (np.abs(spectrum) ** 2).astype(np.float32)
    mel_spec = mel @ mag[:-1].T
    log_spec = np.maximum(mel_spec, 1e-10)
    log_spec = np.log10(log_spec)
    log_spec = np.maximum(log_spec, log_spec.max() - 8.0)
    return ((log_spec + 4.0) / 4.0)[None, :, :]


def _transcribe_onnx(audio_path: str, model_dir: str) -> dict:
    import json as _json
    import os

    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    gen = _json.load(open(os.path.join(model_dir, "generation_config.json"), encoding="utf-8"))
    suppress = set(gen["suppress_tokens"])
    begin_suppress = set(gen.get("begin_suppress_tokens", []))
    sot = gen["decoder_start_token_id"]
    eos = gen["eos_token_id"]
    nt = gen["no_timestamps_token_id"]
    forced = [sot, nt]

    audio = _load_audio_16k(audio_path)
    if audio is None:
        raise RuntimeError("音频解码为空")
    duration = round(len(audio) / 16000.0, 2)
    mel = _log_mel(audio, os.path.join(model_dir, "mel_filters.npz"))

    encoder = ort.InferenceSession(os.path.join(model_dir, "encoder_model.onnx"), providers=["CPUExecutionProvider"])
    enc_out = encoder.run(None, {"input_features": mel})[0]
    decoder = ort.InferenceSession(os.path.join(model_dir, "decoder_model.onnx"), providers=["CPUExecutionProvider"])

    layers = 4
    past = {}
    for i in range(layers):
        past[f"past_key_values.{i}.decoder.key"] = np.zeros((1, 6, 448, 64), np.float32)
        past[f"past_key_values.{i}.decoder.value"] = np.zeros((1, 6, 448, 64), np.float32)
        past[f"past_key_values.{i}.encoder.key"] = np.zeros((1, 6, 1500, 64), np.float32)
        past[f"past_key_values.{i}.encoder.value"] = np.zeros((1, 6, 1500, 64), np.float32)
    attn = np.zeros((1, 448), np.int64)
    token = forced[0]
    result: list[int] = []
    for step in range(448):
        pos = step
        attn[0, pos] = 1
        inputs = {
            "decoder_input_ids": np.array([[token]], np.int64),
            "decoder_attention_mask": attn,
            "encoder_outputs": enc_out,
            "position_ids": np.array([[pos]], np.int64),
        }
        for i in range(layers):
            for k in ("decoder.key", "decoder.value", "encoder.key", "encoder.value"):
                inputs[f"past_key_values.{i}.{k}"] = past[f"past_key_values.{i}.{k}"]
        out = decoder.run(None, inputs)
        logits = out[0][0, -1].astype(np.float32)
        for i in range(layers):
            past[f"past_key_values.{i}.decoder.key"] = out[1 + 4 * i]
            past[f"past_key_values.{i}.decoder.value"] = out[2 + 4 * i]
            if pos == 0:
                past[f"past_key_values.{i}.encoder.key"] = out[3 + 4 * i]
                past[f"past_key_values.{i}.encoder.value"] = out[4 + 4 * i]
        if step + 1 < len(forced):
            token = forced[step + 1]
            continue
        block = suppress | (begin_suppress if pos < 3 else set())
        for b in block:
            logits[b] = -1e9
        token = int(np.argmax(logits))
        if token == eos:
            break
        result.append(token)

    tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    text = tok.decode(result, skip_special_tokens=True).strip()
    return {
        "language": "en",
        "duration": duration,
        "text": text,
        "segments": [{"start": 0.0, "end": duration, "text": text}],
    }


# ---------------------------------------------------------------- 子命令
def cmd_transcribe(args: argparse.Namespace) -> None:
    data = _transcribe_onnx(args.audio, args.model_dir)
    print(json.dumps(data, ensure_ascii=False))


def cmd_speak(args: argparse.Namespace) -> None:
    import asyncio

    import edge_tts

    async def run() -> bytes:
        communicate = edge_tts.Communicate(args.text, args.voice)
        buf = bytearray()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    audio = asyncio.run(run())
    if args.out:
        with open(args.out, "wb") as fp:
            fp.write(audio)
    print(json.dumps({"bytes": len(audio), "out": args.out}, ensure_ascii=False))


def cmd_probe(args: argparse.Namespace) -> None:
    import os

    result = {"onnxruntime": False, "edge_tts": False, "onnx_whisper": False}
    try:
        import onnxruntime  # noqa: F401
        result["onnxruntime"] = True
    except Exception:
        pass
    try:
        import edge_tts  # noqa: F401
        result["edge_tts"] = True
    except Exception:
        pass
    if result["onnxruntime"] and os.path.exists(os.path.join(DEFAULT_MODEL_DIR, "encoder_model.onnx")):
        result["onnx_whisper"] = True
    print(json.dumps(result, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(prog="speech_worker")
    sub = parser.add_subparsers(dest="mode", required=True)

    sub.add_parser("probe")

    t = sub.add_parser("transcribe")
    t.add_argument("--audio", required=True)
    t.add_argument("--model-dir", default=DEFAULT_MODEL_DIR)
    t.add_argument("--language", default="auto")  # 当前 ONNX 导出为英语配置，参数保留以兼容旧调用

    s = sub.add_parser("speak")
    s.add_argument("--text", required=True)
    s.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    s.add_argument("--out", default=None)

    args = parser.parse_args()
    {"transcribe": cmd_transcribe, "speak": cmd_speak, "probe": cmd_probe}[args.mode](args)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - 异常只进 stderr，由父进程判断
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
