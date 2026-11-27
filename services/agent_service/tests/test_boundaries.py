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


def test_instruction_v2_covers_every_scenario_rule():
    from agent_service.agent import AGENT_PROMPT_VERSION, INSTRUCTION

    assert AGENT_PROMPT_VERSION == "agent-v2"
    for needle in (
        "END-WATER-BACKUP",
        "COND-POLICY-PERIOD",
        "SEC1-EXCL-WEAR",
        "SEC1-EXCL-SEEPAGE",
        "SEC1-EXCL-WATER",
        "PARTIAL",
        "rule.estimate_supported",
        "SIU",
        "10,000 USD",
        "claimed amount",
    ):
        assert needle in INSTRUCTION, needle
