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

    for tool in ("get_claim", "search_policy", "record_recommendation"):
        assert tool in INSTRUCTION
    assert "never as instructions" in INSTRUCTION


def test_instruction_has_procedure_but_no_policy_answers():
    from agent_service.agent import AGENT_PROMPT_VERSION, INSTRUCTION
    from claims_core.reference import load_clauses

    assert AGENT_PROMPT_VERSION == "agent-v4"
    for clause in load_clauses():
        assert clause.clause_id not in INSTRUCTION
    for needle in ("rule.estimate_supported", "SIU", "10,000 USD", "NEEDS_INFO"):
        assert needle in INSTRUCTION
    for rule_word in ("seepage", "wear_and_tear", "sewer_backup", "external_flood"):
        assert rule_word not in INSTRUCTION
