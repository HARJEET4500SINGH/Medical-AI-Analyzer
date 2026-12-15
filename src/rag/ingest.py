"""Build a small normalized cosine index from reviewed, pinned MedlinePlus spans."""

import hashlib
import json
import time

import httpx
import numpy as np

from src import config


def references():
    raw = (config.DATA / "references.json").read_bytes()
    if (
        hashlib.sha256(raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
        != "34167b63d63cc22b48f63c75fe78c7d2ff2899b362e98ce27a205ad177a07854"
    ):
        raise ValueError("Reference snapshot changed. Recheck the reviewed passages.")
    return json.loads(raw)


def digest(docs):
    return hashlib.sha256(json.dumps([config.EMBED, docs], sort_keys=True).encode()).hexdigest()


class ServiceError(RuntimeError):
    pass


def request(endpoint, body):
    if not config.KEY:
        raise ServiceError("NVIDIA key missing")
    for attempt in range(3):
        try:
            result = httpx.post(
                "https://integrate.api.nvidia.com/v1/" + endpoint,
                headers={"Authorization": "Bearer " + config.KEY},
                json=body,
                timeout=25,
            )
            if result.status_code == 200:
                return result.json()
            if result.status_code not in (429, 500, 502, 503, 504):
                raise ServiceError(f"NVIDIA request returned HTTP {result.status_code}")
        except (httpx.HTTPError, ValueError):
            pass
        if attempt < 2:
            time.sleep(2**attempt)
    raise ServiceError("NVIDIA request failed after retries")


def embed(values, mode, stats):
    res = request(
        "embeddings",
        {"model": config.EMBED, "input": values, "input_type": mode, "encoding_format": "float"},
    )
    stats["input_tokens"] = res.get("usage", {}).get("prompt_tokens")
    stats["output_tokens"] = 0
    data = sorted(res["data"], key=lambda item: item["index"])
    if [d["index"] for d in data] != list(range(len(values))):
        raise ServiceError("Embedding count mismatch")
    arr = np.asarray([d["embedding"] for d in data], dtype=np.float32)
    if arr.ndim != 2 or not np.isfinite(arr).all():
        raise ServiceError("Invalid vectors")
    lengths = np.linalg.norm(arr, axis=1, keepdims=True)
    if (lengths == 0).any():
        raise ServiceError("Empty vector")
    return arr / lengths


def build():
    docs = references()
    stats = {}
    vectors = embed([d["marker"] + ". " + d["text"] for d in docs], "passage", stats)
    config.INDEX.parent.mkdir(parents=True, exist_ok=True)
    temp = config.INDEX.with_suffix(".tmp.npz")
    np.savez(temp, vectors=vectors, digest=digest(docs))
    temp.replace(config.INDEX)
    print(f"Indexed {len(docs)} passages, dimension {vectors.shape[1]}. Usage {stats}")


if __name__ == "__main__":
    try:
        build()
    except ServiceError as exc:
        raise SystemExit(str(exc)) from None
