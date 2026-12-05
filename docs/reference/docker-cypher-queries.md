# Count nodes
docker compose exec neo4j cypher-shell -u neo4j -p "$(grep NEO4J_PASSWORD .env | cut -d= -f2)" "MATCH (n) RETURN count(n)"

# Count relationships
docker compose exec neo4j cypher-shell -u neo4j -p "$(grep NEO4J_PASSWORD .env | cut -d= -f2)" "MATCH ()-[r]->() RETURN count(r)"

# List node labels
docker compose exec neo4j cypher-shell -u neo4j -p "$(grep NEO4J_PASSWORD .env | cut -d= -f2)" "CALL db.labels() YIELD label RETURN label"

# Interactive shell
docker compose exec neo4j cypher-shell -u neo4j -p "$(grep NEO4J_PASSWORD .env | cut -d= -f2)"

neo4j@neo4j> MATCH (n) RETURN count(n);
+----------+
| count(n) |
+----------+
| 18       |
+----------+

1 row
ready to start consuming query after 2 ms, results consumed after another 1 ms