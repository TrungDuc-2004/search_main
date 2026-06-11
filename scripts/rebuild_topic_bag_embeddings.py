from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.mongo import get_mongo_db  # noqa: E402
from app.services.search.topic_bag_index_service import rebuild_all_topic_bag_embeddings, rebuild_one_topic_bag_embedding  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild MongoDB topic_bag embeddings.")
    parser.add_argument("--topic-id", help="Rebuild only one topic_bag by topic_id")
    parser.add_argument("--topic-bag-id", help="Rebuild only one topic_bag by topic_bag_id")
    parser.add_argument("--limit", type=int, help="Limit number of topic_bags for dev runs")
    args = parser.parse_args()

    db = get_mongo_db()
    if args.topic_id or args.topic_bag_id:
        result = rebuild_one_topic_bag_embedding(db, topic_bag_id=args.topic_bag_id, topic_id=args.topic_id)
        print(result)
    else:
        results = rebuild_all_topic_bag_embeddings(db, limit=args.limit)
        print(f"Rebuilt {len(results)} topic_bag embeddings")
        for item in results[:10]:
            print(item)


if __name__ == "__main__":
    main()
