"""Fetch the pinned bytes, or validate the distributed copies without network access."""
import hashlib
import sys
import urllib.request
from pathlib import Path

files = {
    "azure-source.csv": ("2f1e5b666d4e3055fdbba98598ce2ec307767b9064e03e2fa46676dbcc7d0bf8", [
      "https://raw.githubusercontent.com/Azure/AzurePublicDataset/77ed9f007086c68a9780a2091a1259523fef508d/data/AzureLLMInferenceTrace_conv.csv",
      "https://cdn.jsdelivr.net/gh/Azure/AzurePublicDataset@77ed9f007086c68a9780a2091a1259523fef508d/data/AzureLLMInferenceTrace_conv.csv"]),
    "stories260K.bin": ("b0a507e7ad0f626624f17112325e66691f9076d622e1d3274d103d00299f2696", [
      "https://huggingface.co/karpathy/tinyllamas/resolve/0bd21da7698eaf29a0d7de3992de8a46ef624add/stories260K/stories260K.bin"])}
for name,(sha, urls) in files.items():
    dest=Path(__file__).resolve().parent/name
    if not dest.is_file():
        for url in urls:
            try:
                data=urllib.request.urlopen(url,timeout=60).read()
                if hashlib.sha256(data).hexdigest()!=sha:
                    raise ValueError("checksum mismatch")
                dest.write_bytes(data)
                break
            except Exception as exc:
                print(url, str(exc),file=sys.stderr)
    if not dest.is_file() or hashlib.sha256(dest.read_bytes()).hexdigest()!=sha:
        raise SystemExit(f"Missing or unexpected bytes for {name}. See the pinned source links in data/README.md.")
    print(sha, name)

