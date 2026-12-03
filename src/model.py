"""FP64 CPU inference for the legacy, tied-weight llama2.c Stories260K checkpoint."""
import struct
from pathlib import Path

import numpy as np


class Model:
    def __init__(self, path=Path("data/stories260K.bin")):
        with open(path, "rb") as f:
            d, h, layers, heads, kv_heads, vocab, limit = struct.unpack("<7i", f.read(28))
            weights = np.fromfile(f, "<f4").astype("float64")
        assert (d, h, layers, heads, kv_heads, vocab, limit) == (64, 172, 5, 8, 4, 512, 512)
        self.layers, self.limit = layers, limit
        i = 0

        def take(*shape):
            nonlocal i
            size = int(np.prod(shape))
            out = weights[i:i + size].reshape(shape)
            i += size
            return out

        self.embed = take(vocab, d)
        self.att = take(layers, d)
        self.q, self.k, self.v = take(layers, d, d), take(layers, 32, d), take(layers, 32, d)
        self.o, self.ffn = take(layers, d, d), take(layers, d)
        self.w1, self.w2, self.w3 = take(layers, h, d), take(layers, d, h), take(layers, h, d)
        self.final = take(d)
        # Legacy export stores RoPE tables after the classifier norm.
        self.cos, self.sin = take(limit, 4), take(limit, 4)
        assert i == len(weights)

    @staticmethod
    def norm(x, w):
        return x * (1 / np.sqrt(np.mean(x * x, axis=1, keepdims=True) + 1e-5)) * w

    def rope(self, x, pos, heads):
        a = x.reshape(-1, heads, 8)
        ev, od = a[:, :, 0::2].copy(), a[:, :, 1::2].copy()
        co, si = self.cos[pos, None, :], self.sin[pos, None, :]
        a[:, :, 0::2], a[:, :, 1::2] = ev * co - od * si, ev * si + od * co
        return a

    def forward(self, pool, groups):
        """groups contain (physical-slot prefix, fresh input IDs). Return next greedy IDs."""
        positions, slots, segment = [], [], []
        offset = 0
        for history, ids in groups:
            n, end = len(ids), len(history)
            assert 0 < n <= end <= self.limit
            start = end - n
            positions.extend(range(start, end))
            slots.extend(history[start:])
            mask = np.arange(end)[None, :] > np.arange(start, end)[:, None]
            segment.append((slice(offset, offset + n), np.asarray(history), mask))
            offset += n
        pos, dest = np.asarray(positions), np.asarray(slots)
        x = self.embed[np.concatenate([ids for _, ids in groups])]
        for layer in range(self.layers):
            z = self.norm(x, self.att[layer])
            q = self.rope(z @ self.q[layer].T, pos, 8)
            pool.k[layer, dest] = self.rope(z @ self.k[layer].T, pos, 4)
            pool.v[layer, dest] = (z @ self.v[layer].T).reshape(-1, 4, 8)
            att = np.empty_like(x)
            for sl, history, mask in segment:
                qg = q[sl].reshape(-1, 4, 2, 8)
                scores = np.einsum("qhgd,khd->qhgk", qg, pool.k[layer, history]) / np.sqrt(8)
                scores = np.where(mask[:, None, None, :], -np.inf, scores)
                probs = np.exp(scores - scores.max(axis=-1, keepdims=True))
                probs /= probs.sum(axis=-1, keepdims=True)
                att[sl] = np.einsum("qhgk,khd->qhgd", probs, pool.v[layer, history]).reshape(-1, 64)
            x = x + att @ self.o[layer].T
            z = self.norm(x, self.ffn[layer])
            gate = z @ self.w1[layer].T
            x = x + ((gate / (1 + np.exp(-gate))) * (z @ self.w3[layer].T)) @ self.w2[layer].T
        last = x[[sl.stop - 1 for sl, _, _ in segment]]
        return np.argmax(self.norm(last, self.final) @ self.embed.T, axis=1).tolist()


class Pool:
    def __init__(self, blocks, width, model=None):
        self.width, self.capacity = width, blocks
        self.available = list(reversed(range(blocks)))
        self.tables = {}
        if model is not None:
            self.k = np.empty((model.layers, blocks * width, 4, 8), dtype="float64")
            self.v = np.empty_like(self.k)

    def grow(self, rid, length):
        table = self.tables.setdefault(rid, [])
        wanted = (length + self.width - 1) // self.width - len(table)
        assert 0 <= wanted <= len(self.available)
        for _ in range(wanted):
            table.append(self.available.pop())

    def slots(self, rid, length):
        b = self.width
        return [page * b + i for page in self.tables[rid] for i in range(b)][:length]

    def release(self, rid):
        self.available.extend(self.tables.pop(rid, []))

