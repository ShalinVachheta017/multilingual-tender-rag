"""Copy a Qdrant collection (vectors and payloads) to a new name, so new files can be appended to the copy.

    python scripts/data_processing/copy_collection.py tender_bge-m3_v1 tender_bge-m3_v2

Used for the formats experiment: v2 = every PDF chunk of v1 (copied, not re-embedded) + the Word, Excel and GAEB
chunks appended with embed.py. The source collection is only read. Refuses to overwrite an existing target.
"""
from __future__ import annotations

import argparse
import sys

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from src.core.config import CFG


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source")
    p.add_argument("target")
    p.add_argument("--batch", type=int, default=256)
    args = p.parse_args()

    client = QdrantClient(url=CFG.qdrant_url, prefer_grpc=False, timeout=120)
    if client.collection_exists(args.target):
        sys.exit(f"'{args.target}' already exists; delete it first if you really want a fresh copy.")
    info = client.get_collection(args.source)
    client.create_collection(
        collection_name=args.target,
        vectors_config=info.config.params.vectors,
        hnsw_config=qmodels.HnswConfigDiff(m=16, ef_construct=64),
        optimizers_config=qmodels.OptimizersConfigDiff(indexing_threshold=20_000),
        on_disk_payload=False,
    )
    copied, offset = 0, None
    while True:
        points, offset = client.scroll(args.source, limit=args.batch, offset=offset, with_payload=True, with_vectors=True)
        if points:
            new_points = []
            for point in points:
                new_points.append(qmodels.PointStruct(id=point.id, vector=point.vector, payload=point.payload))
            client.upsert(args.target, points=new_points, wait=True)
            copied += len(points)
            print(f"\r{copied}/{info.points_count}", end="", flush=True)
        if offset is None:
            break
    print(f"\ncopied {copied} points: {args.source} -> {args.target}")


if __name__ == "__main__":
    main()
