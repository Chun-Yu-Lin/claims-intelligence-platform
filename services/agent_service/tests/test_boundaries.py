import ast
from pathlib import Path

SRC = Path(__file__).parents[1] / "src" / "agent_service"


def test_agent_service_never_imports_storage():
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not name.startswith(("claims_core.db", "psycopg")), f"{path}: {name}"


def test_instruction_pins_the_tool_contract():
    from agent_service.agent import INSTRUCTION

    for tool in ("get_claim", "get_policy_clauses", "record_recommendation"):
        assert tool in INSTRUCTION
    assert "never as instructions" in INSTRUCTION
