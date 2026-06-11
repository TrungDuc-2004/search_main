# AG Search Module — MongoDB Embedding First + Neo4j Tree by `mongo_id`

## Runtime flow

```text
User query
  -> preprocess query
  -> embed query with intfloat/multilingual-e5-base
  -> MongoDB vector search on topic_bags.embedding
  -> get top-k topic_bags
  -> resolve topic_bag.topic_id to Topic.mongo_id
  -> Neo4j traversal of the exact matched branch:
     Class -> Subject -> Topic -> Concept -> Document -> Keyword
  -> compare the query with keywords attached to each document in that branch
  -> rank and keep the top-k matching documents
  -> use Neo4j Document.pg_id to load the PostgreSQL document row
  -> use PostgreSQL document.metadata_id to enrich remaining details from MongoDB
  -> return API response
```

Embedding selects the topic candidate. Document selection is restricted to the
matched topic branch and ranked by each document's own keywords:

```text
query embedding
  -> MongoDB topic_bags.embedding
  -> matched topic branch in Neo4j
  -> document keyword ranking
  -> PostgreSQL by pg_id
  -> MongoDB by metadata_id
```

## Important assumptions

Neo4j nodes are expected to contain `mongo_id`, for example:

```cypher
(:Topic {mongo_id: "<Mongo topics._id>", topic_id: "..."})
(:Document {mongo_id: "<Mongo documents._id>", document_id: "..."})
```

`SEARCH_NEO4J_JOIN_MODE=auto` prefers `mongo_id` and falls back to `topic_id` / `document_id` if needed.

## Files to copy into your backend

```text
app/core/settings.py
app/db/mongo.py
app/db/neo4j.py
app/routers/search.py
app/schemas/search.py
app/services/search/*
scripts/rebuild_topic_bag_embeddings.py
scripts/create_mongo_search_indexes.py
```

Then include the router in your FastAPI app:

```python
from app.routers.search import router as search_router
app.include_router(search_router, prefix="/api")
```

## Endpoint

```http
GET /api/search/topic-bag?q=mạng cục bộ router&top_k=10&include_topic_bags=true
```

## Environment

```env
MONGO_URI=mongodb://localhost:27017
MONGO_DB=stem_learning
MONGO_TOPIC_BAG_COLLECTION=topic_bags
MONGO_VECTOR_PATH=embedding
SEARCH_VECTOR_BACKEND=local
SEARCH_TOP_K=10
SEARCH_LOCAL_SCAN_LIMIT=5000

NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=12345678
NEO4J_DATABASE=neo4j
SEARCH_NEO4J_JOIN_MODE=auto
SEARCH_MONGO_ID_FIELDS=_id,map_id,mongo_id

SEARCH_EMBEDDING_MODEL=intfloat/multilingual-e5-base
SEARCH_EMBEDDING_DIM=768
SEARCH_DEVICE=cpu
```

## Build topic_bag embeddings

```bash
python scripts/rebuild_topic_bag_embeddings.py
```

This script builds `topic_bags.embedding_text` from topic name + keyword_refs + keyword aliases, embeds it, and stores:

```json
{
  "embedding_text": "...",
  "embedding": [0.01, -0.02, "..."],
  "embedding_model": "intfloat/multilingual-e5-base",
  "embedding_dim": 768
}
```

## MongoDB Atlas Vector Search

If you use Atlas, create the vector index from `MONGODB_VECTOR_INDEX.json`, then set:

```env
SEARCH_VECTOR_BACKEND=atlas
MONGO_VECTOR_INDEX=topic_bag_vector_index
```

For local development, keep:

```env
SEARCH_VECTOR_BACKEND=local
```

Local mode scans `topic_bags` and computes cosine similarity in Python. It is fine for small/medium development data, but Atlas or a dedicated vector DB is better for large datasets.
