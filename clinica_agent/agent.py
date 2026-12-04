"""Definição dos agentes ADK da Clínica Saúde Integrada.

Arquitetura (multiagente, coordenada pelo ADK):

    recepcao_triagem  (root_agent / orquestrador)
        ├── tools: registrar_dados_paciente
        ├── guardrail: before_model_callback de emergência
        └── sub_agents:
              gestao_agenda
                  ├── tools: consultar_especialistas, agendar_consulta,
                  │          cancelar_consulta, consultar_agendamento,
                  │          listar_convenios_aceitos, registrar_dados_paciente
                  ├── guardrail: before_model_callback de emergência
                  └── after_tool_callback: guarda protocolo no estado

O roteamento entre os agentes é feito pelo mecanismo nativo do ADK
(transfer_to_agent): o LLM do orquestrador decide transferir com base no
"description" do sub-agente e nas instruções; o sub-agente pode devolver a
conversa ao pai.

O estado da conversa (memória de sessão) fica em session.state e é lido pelos
dois agentes, pois as instruções são geradas dinamicamente a partir dele.
"""


import os
from typing import Any, Optional

from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models import LlmRequest, LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from . import prompts
from .guardrails import detectar_emergencia, mensagem_emergencia
from .tools import (
    agendar_consulta,
    cancelar_consulta,
    consultar_agendamento,
    consultar_especialistas,
    listar_convenios_aceitos,
)

MODELO = os.getenv("CLINICA_MODEL", "gemini-3.5-flash-lite")


# --------------------------------------------------------------------------
# Ferramenta de memória de sessão
# --------------------------------------------------------------------------

def registrar_dados_paciente(
    tool_context: ToolContext,
    nome: str = "",
    convenio: str = "",
    especialidade: str = "",
    sintomas: str = "",
) -> dict:
    """Guarda na sessão os dados do paciente já informados na conversa.

    Chame sempre que o paciente informar ou corrigir nome, convênio,
    especialidade desejada ou sintomas. Campos vazios são ignorados (não
    apagam o que já foi salvo).

    Args:
        nome: Nome do paciente.
        convenio: Convênio do paciente, ou "Particular".
        especialidade: Especialidade desejada ou sugerida na triagem.
        sintomas: Resumo curto dos sintomas relatados.

    Returns:
        Dicionário com todos os dados do paciente salvos até agora.
    """
    campos = {
        "paciente_nome": nome,
        "paciente_convenio": convenio,
        "especialidade_sugerida": especialidade,
        "sintomas_relatados": sintomas,
    }
    for chave, valor in campos.items():
        if valor and valor.strip():
            tool_context.state[chave] = valor.strip()
    return {"status": "ok", "dados_salvos": {
        k: tool_context.state.get(k) for k in campos if tool_context.state.get(k)}}


# --------------------------------------------------------------------------
# Instruções dinâmicas (leem o estado da sessão a cada turno)
# --------------------------------------------------------------------------

def _instrucao_triagem(ctx: ReadonlyContext) -> str:
    return prompts.instrucao_triagem(dict(ctx.state))


def _instrucao_agenda(ctx: ReadonlyContext) -> str:
    return prompts.instrucao_agenda(dict(ctx.state))


# --------------------------------------------------------------------------
# Callbacks
# --------------------------------------------------------------------------

def _ultimo_texto_do_usuario(llm_request: LlmRequest) -> str | None:
    """Texto da mensagem mais recente do paciente, se ela for a última do histórico.

    Se a última entrada for a resposta de uma ferramenta (o modelo está no meio
    de um ciclo de tool calling), retorna None para não repetir o alerta.
    """
    if not llm_request.contents:
        return None
    ultimo = llm_request.contents[-1]
    if ultimo.role != "user" or not ultimo.parts:
        return None
    textos = [p.text for p in ultimo.parts if getattr(p, "text", None)]
    return " ".join(textos) if textos else None


def guardrail_emergencia(
    callback_context: CallbackContext, llm_request: LlmRequest
) -> Optional[LlmResponse]:
    """Intercepta sinais de emergência antes de chamar o modelo.

    Se houver sinal de alerta, o modelo NÃO é chamado: a resposta de
    encaminhamento ao pronto-socorro é devolvida diretamente.
    """
    texto = _ultimo_texto_do_usuario(llm_request)
    if not texto:
        return None
    sinais = detectar_emergencia(texto)
    if not sinais:
        return None
    callback_context.state["alerta_emergencia"] = ", ".join(sinais)
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part(text=mensagem_emergencia(sinais))])
    )


def registrar_resultado_agenda(
    tool: BaseTool, args: dict[str, Any], tool_context: ToolContext, tool_response: Any
) -> Optional[dict]:
    """Depois de agendar/cancelar, guarda o resultado no estado da sessão."""
    if tool.name == "agendar_consulta" and isinstance(tool_response, dict) \
            and tool_response.get("status") == "confirmado":
        tool_context.state["ultimo_protocolo"] = tool_response["protocolo"]
        tool_context.state["ultima_consulta"] = (
            f"{tool_response['medico']} em {tool_response['data_hora']} "
            f"({tool_response['convenio']}) - protocolo {tool_response['protocolo']}")
    elif tool.name == "cancelar_consulta" and tool_response is True:
        if tool_context.state.get("ultimo_protocolo", "").upper() == \
                str(args.get("protocolo", "")).strip().upper():
            tool_context.state["ultima_consulta"] = "cancelada"
    return None  # não altera a resposta da ferramenta


# --------------------------------------------------------------------------
# Agentes
# --------------------------------------------------------------------------

agenda_agent = Agent(
    name="gestao_agenda",
    model=MODELO,
    description=(
        "Especialista em agenda: consulta médicos e horários livres por "
        "especialidade e convênio, verifica convênios aceitos, agenda, remarca "
        "e cancela consultas por protocolo."
    ),
    instruction=_instrucao_agenda,
    tools=[
        consultar_especialistas,
        agendar_consulta,
        cancelar_consulta,
        consultar_agendamento,
        listar_convenios_aceitos,
        registrar_dados_paciente,
    ],
    before_model_callback=guardrail_emergencia,
    after_tool_callback=registrar_resultado_agenda,
    generate_content_config=types.GenerateContentConfig(temperature=0.2),
)

root_agent = Agent(
    name="recepcao_triagem",
    model=MODELO,
    description=(
        "Recepcionista virtual: acolhe o paciente, coleta nome, convênio e "
        "sintomas, faz pré-triagem sugerindo especialidade (sem diagnóstico "
        "nem medicação) e encaminha emergências ao pronto-socorro."
    ),
    instruction=_instrucao_triagem,
    tools=[registrar_dados_paciente],
    sub_agents=[agenda_agent],
    before_model_callback=guardrail_emergencia,
    generate_content_config=types.GenerateContentConfig(temperature=0.3),
)
