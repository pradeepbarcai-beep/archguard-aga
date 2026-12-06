"""Shared Neo4j driver lifecycle and connection checks."""

import atexit
import time
from threading import Lock
from typing import Optional

from neo4j import Driver, GraphDatabase
from neo4j.exceptions import ServiceUnavailable

from archguard.config.settings import settings
from .container import ensure_neo4j_container


_driver: Optional[Driver] = None
_driver_lock = Lock()


def get_driver() -> Driver:
    """Return the shared Neo4j driver, creating it on first use."""
    global _driver
    with _driver_lock:
        if _driver is None:
            _driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_username, settings.neo4j_password),
            )
        return _driver


def verify_connection() -> None:
    """Verify connectivity and execute a lightweight query on the configured database."""
    driver = get_driver()
    driver.verify_connectivity()
    with driver.session(database=settings.neo4j_database) as session:
        record = session.run("RETURN 1 AS connection_test").single()
        if record is None or record["connection_test"] != 1:
            raise RuntimeError("Neo4j connection test returned an unexpected result.")


def ensure_ready(attempts: int = 10, delay_seconds: float = 2.0) -> None:
    """Make sure the local Neo4j container is up, then verify the connection."""
    ensure_neo4j_container()
    for attempt in range(1, attempts + 1):
        try:
            verify_connection()
            return
        except ServiceUnavailable:
            if attempt == attempts:
                raise
            time.sleep(delay_seconds)


def is_neo4j_configured() -> bool:
    """Return True if Neo4j connection variables are configured."""
    return bool(
        settings.neo4j_uri
        and settings.neo4j_username
        and settings.neo4j_password
        and settings.neo4j_database
    )


def is_neo4j_reachable() -> bool:
    """Return True if Neo4j is configured and responds to a ping query."""
    if not is_neo4j_configured():
        return False
    try:
        driver = get_driver()
        driver.verify_connectivity()
        with driver.session(database=settings.neo4j_database) as session:
            record = session.run("RETURN 1 AS test").single()
            return record is not None and record["test"] == 1
    except Exception:
        return False


def close_driver() -> None:
    """Close the shared driver if it has been initialized."""
    global _driver
    with _driver_lock:
        driver, _driver = _driver, None
    if driver is not None:
        driver.close()


atexit.register(close_driver)

__all__ = [
    "close_driver",
    "ensure_ready",
    "get_driver",
    "is_neo4j_configured",
    "is_neo4j_reachable",
    "verify_connection",
]
