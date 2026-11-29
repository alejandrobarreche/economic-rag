"""Velocidad y memoria de modelos de embeddings con 300 fragmentos reales (MPS).

Uso: python experiments/embeddings/speed.py MODELO [MODELO...]
"""

import random
import sys
import time

import torch
from sentence_transformers import SentenceTransformer

from memoria.config import get_settings, load_sources
from memoria.indexing.chunking import get_chunker
from memoria.indexing.run import load_interim_documents


def main() -> None:
    settings = get_settings()
    patterns = {s.id: s.drop_patterns for s in load_sources(settings.root) if s.drop_patterns}
    chunker = get_chunker(settings.indexing.chunking, patterns)
    chunks = [c for d in load_interim_documents(settings) for c in chunker.split(d)]
    random.seed(0)
    sample = [c.embed_text for c in random.sample(chunks, 300)]
    print(f"{len(chunks)} fragmentos; muestra de {len(sample)}", flush=True)
    for name in sys.argv[1:]:
        t0 = time.perf_counter()
        model = SentenceTransformer(name, device="mps")
        model.max_seq_length = 1024
        load = time.perf_counter() - t0
        model.encode(sample[:8], batch_size=8)  # calentamiento
        t0 = time.perf_counter()
        model.encode(sample, batch_size=16, normalize_embeddings=True)
        sec = time.perf_counter() - t0
        rate = len(sample) / sec
        mem = torch.mps.driver_allocated_memory() / 1e9
        print(
            f"{name}: carga {load:.0f} s · {rate:.1f} fragmentos/s · "
            f"índice completo ≈ {len(chunks) / rate / 60:.1f} min · memoria MPS {mem:.1f} GB",
            flush=True,
        )
        del model
        torch.mps.empty_cache()


if __name__ == "__main__":
    main()
