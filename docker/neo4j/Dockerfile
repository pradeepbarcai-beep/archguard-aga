FROM neo4j:5.26.33-community

COPY --chmod=0755 seed-entrypoint.sh /startup/seed-entrypoint.sh

ENTRYPOINT ["tini", "-g", "--", "/startup/seed-entrypoint.sh"]
CMD ["neo4j"]
