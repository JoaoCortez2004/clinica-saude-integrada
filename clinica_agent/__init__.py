"""Pacote do agente da Clínica Saúde Integrada.

O `adk web` / `adk run` procura `root_agent` dentro de `clinica_agent.agent`.
O import é feito sob demanda para que as ferramentas e o guardrail possam ser
testados mesmo sem o google-adk instalado.
"""

try:
    from . import agent  # noqa: F401
except ModuleNotFoundError as erro:  # pragma: no cover
    if not (erro.name or "").startswith("google"):
        raise
