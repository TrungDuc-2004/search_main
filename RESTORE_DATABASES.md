# Restore Databases

The `backups/` directory contains three restorable database backups:

```text
backups/mongodb.archive.gz
backups/postgresql.sql
backups/neo4j.dump
```

Run the commands from the repository root.

## MongoDB

Requires MongoDB Database Tools.

```powershell
mongorestore `
  --uri="mongodb://localhost:27017" `
  --archive="backups/mongodb.archive.gz" `
  --gzip `
  --drop
```

The archive restores the `stem_learning` database.

## PostgreSQL

Requires PostgreSQL client tools.

```powershell
$env:PGPASSWORD = "12345678"
psql --host=localhost --port=5432 --username=postgres --dbname=postgres --file="backups/postgresql.sql"
```

The SQL dump recreates the `stem_learning_pg` database and its data.

## Neo4j

Use a Neo4j version compatible with the dump. Stop the target Neo4j DBMS before
loading because `neo4j-admin database load` requires exclusive access.

```powershell
neo4j stop
neo4j-admin database load neo4j --from-path="backups" --overwrite-destination=true
neo4j start
```

For Neo4j Desktop, open the DBMS terminal and run the `neo4j-admin database
load` command from that DBMS so it uses the correct Neo4j version and data
directory.

