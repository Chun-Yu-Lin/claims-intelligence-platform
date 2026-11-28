from google.adk.models.google_llm import Gemini

from agent_service.agent import AGENT_PROMPT_VERSION, INSTRUCTION, build_agent


def test_agent_model_retries_and_times_out():
    agent, _ = build_agent("gemini-3.6-flash", "http://x/mcp", "t", timeout_s=45, attempts=4)
    assert isinstance(agent.model, Gemini)
    assert agent.model.model == "gemini-3.6-flash"
    assert agent.model.retry_options.attempts == 4
    assert agent.generate_content_config.http_options.timeout == 45_000


def test_instruction_describes_cross_model_agreement():
    assert AGENT_PROMPT_VERSION == "agent-v3"
    assert "every model agreed" in INSTRUCTION
