"""CLI entrypoint for Phase 2: Entity Graph Construction & Corrigendum Diff Computation."""

from services.connectors.db_utils import SessionLocal
from services.diff_engine.entity_graph import build_entity_graph_and_diffs


def main() -> None:
    with SessionLocal() as session:
        stats = build_entity_graph_and_diffs(session)
    print(f"[phase2:entity-graph-and-diffs] {stats}")


if __name__ == "__main__":
    main()
