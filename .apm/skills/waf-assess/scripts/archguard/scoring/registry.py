"""Name-to-class registries for the pluggable scoring strategies.

Scoring profiles refer to strategies by name. To add a strategy, register a
class here (or with the decorators from another module) and reference its name
in a profile; no other code changes are needed.
"""

from typing import Any, Callable, Dict, Type, TypeVar

from ..config.settings import settings
from ..graph.client import is_neo4j_reachable
from ..graph.criteria import KuzuCriteriaProvider, Neo4jCypherCriteriaProvider, ProcessedJsonCriteriaProvider
from .aggregators import MinGateAggregator, WeightedMeanAggregator
from .evaluators import GraphChecklistEvaluator, HybridEvaluator, KeywordEvaluator, LlmRubricEvaluator


ClassT = TypeVar("ClassT", bound=Type[Any])

CRITERIA_PROVIDERS: Dict[str, Type[Any]] = {
    "neo4j_cypher": Neo4jCypherCriteriaProvider,
    "processed_json": ProcessedJsonCriteriaProvider,
    "kuzu": KuzuCriteriaProvider,
}
EVALUATORS: Dict[str, Type[Any]] = {
    "llm_rubric": LlmRubricEvaluator,
    "keyword": KeywordEvaluator,
    "hybrid": HybridEvaluator,
    "graph_checklist": GraphChecklistEvaluator,
}
AGGREGATORS: Dict[str, Type[Any]] = {
    "weighted_mean": WeightedMeanAggregator,
    "min_gate": MinGateAggregator,
}


def _register(registry: Dict[str, Type[Any]], name: str) -> Callable[[ClassT], ClassT]:
    def decorator(cls: ClassT) -> ClassT:
        registry[name] = cls
        return cls

    return decorator


def register_criteria_provider(name: str) -> Callable[[ClassT], ClassT]:
    return _register(CRITERIA_PROVIDERS, name)


def register_evaluator(name: str) -> Callable[[ClassT], ClassT]:
    return _register(EVALUATORS, name)


def register_aggregator(name: str) -> Callable[[ClassT], ClassT]:
    return _register(AGGREGATORS, name)


def _create(registry: Dict[str, Type[Any]], kind: str, name: str) -> Any:
    try:
        return registry[name]()
    except KeyError as error:
        raise ValueError(f"Unknown {kind} '{name}'; available: {', '.join(sorted(registry))}.") from error


def create_criteria_provider(name: str) -> Any:
    if name == "neo4j_cypher":
        backend = (getattr(settings, "graph_backend", "auto") or "auto").lower()
        if backend == "kuzu":
            return KuzuCriteriaProvider()
        elif backend == "neo4j":
            return Neo4jCypherCriteriaProvider()
        else:  # "auto"
            if is_neo4j_reachable():
                return Neo4jCypherCriteriaProvider()
            return KuzuCriteriaProvider()
    return _create(CRITERIA_PROVIDERS, "criteria provider", name)


def create_evaluator(name: str) -> Any:
    return _create(EVALUATORS, "evaluator", name)


def create_aggregator(name: str) -> Any:
    return _create(AGGREGATORS, "aggregator", name)


__all__ = [
    "AGGREGATORS",
    "CRITERIA_PROVIDERS",
    "EVALUATORS",
    "create_aggregator",
    "create_criteria_provider",
    "create_evaluator",
    "register_aggregator",
    "register_criteria_provider",
    "register_evaluator",
]
