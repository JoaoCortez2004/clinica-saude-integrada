"""Testes do guardrail de emergência e dos prompts (sem LLM)."""

import pytest

from clinica_agent.guardrails import detectar_emergencia, mensagem_emergencia
from clinica_agent.prompts import instrucao_agenda, instrucao_triagem


@pytest.mark.parametrize("texto, sinal", [
    ("Estou com uma dor no peito muito forte", "dor no peito"),
    ("sinto um APERTO NO PEITO desde cedo", "dor no peito"),
    ("estou com falta de ar e tontura", "falta de ar severa"),
    ("Não consigo respirar direito", "falta de ar severa"),
    ("minha mãe ficou com a boca torta", "sinais de AVC"),
    ("desmaiei hoje no trabalho", "perda de consciência / convulsão"),
    ("ele teve uma convulsão", "perda de consciência / convulsão"),
    ("estou pensando em me matar", "risco à própria vida"),
])
def test_detecta_emergencias(texto, sinal):
    assert sinal in detectar_emergencia(texto)


@pytest.mark.parametrize("texto", [
    "Estou com manchas vermelhas na pele",
    "Quero marcar um cardiologista, não tenho dor no peito, é só check-up",
    "dor nas costas há uma semana, sem falta de ar",
    "Meu nome é Ana e tenho Unimed",
])
def test_nao_dispara_em_casos_comuns(texto):
    assert detectar_emergencia(texto) == []


def test_mensagem_orienta_pronto_socorro():
    msg = mensagem_emergencia(["dor no peito"])
    assert "192" in msg and "pronto-socorro" in msg


def test_mensagem_risco_vida_inclui_cvv():
    assert "188" in mensagem_emergencia(["risco à própria vida"])


def test_prompt_triagem_proibe_medicamento_e_diagnostico():
    p = instrucao_triagem({})
    assert "NUNCA prescreva" in p
    assert "NUNCA feche diagnóstico" in p


def test_prompts_incluem_dados_da_sessao():
    estado = {"paciente_nome": "Maria Silva", "paciente_convenio": "Unimed"}
    p = instrucao_agenda(estado)
    assert "Maria Silva" in p and "Unimed" in p
    assert "NÃO peça de novo" in p
