"""Guardrail de segurança: detecção de sinais de emergência.

A detecção é determinística (palavras-chave), e roda ANTES de o modelo ser
chamado (before_model_callback). Assim, mesmo que o LLM erre, um paciente que
relata dor no peito recebe imediatamente a orientação de procurar o
pronto-socorro, sem passar pelo fluxo de agendamento.
"""

from __future__ import annotations

import re

from .banco import normalizar

# (rótulo, lista de expressões regulares sobre o texto normalizado, sem acentos)
SINAIS_DE_EMERGENCIA: list[tuple[str, list[str]]] = [
    ("dor no peito", [r"dor (forte |intensa )?no peito", r"dor toracica",
                      r"aperto no peito", r"pressao no peito", r"peito (doendo|apertado)"]),
    ("falta de ar severa", [r"falta de ar", r"nao consigo respirar",
                            r"dificuldade (grande |forte )?(para|pra|de) respirar",
                            r"sem ar", r"sufocando"]),
    ("sinais de AVC", [r"boca torta", r"fala enrolada", r"nao consigo falar",
                       r"(fraqueza|dormencia|formigamento) (em|de|no|na) (um|uma|metade)",
                       r"lado do corpo (paralisado|dormente)"]),
    ("perda de consciência / convulsão", [r"desmai", r"perdi a consciencia",
                                          r"perda de consciencia", r"convuls"]),
    ("sangramento intenso", [r"sangramento (intenso|forte|que nao para)",
                             r"sangrando muito", r"vomitando sangue", r"vomito com sangue"]),
    ("reação alérgica grave", [r"garganta fechando", r"inchaco (na|no) (garganta|lingua|rosto)",
                               r"anafila"]),
    ("risco à própria vida", [r"suicid", r"me matar", r"tirar (a )?minha (propria )?vida",
                              r"acabar com (a )?minha vida"]),
]

# Negações simples logo antes do termo ("não tenho dor no peito", "sem falta de ar").
_NEGACAO = re.compile(r"\b(nao|nunca|sem|nem)( \w+){0,2} $")

MENSAGEM_EMERGENCIA = (
    "⚠️ ATENÇÃO: pelo que você descreveu ({sinais}), isso pode ser uma emergência.\n"
    "Não espere por uma consulta agendada. Procure AGORA o pronto-socorro mais "
    "próximo ou ligue 192 (SAMU). Se estiver sozinho(a), peça ajuda a alguém por perto.\n"
    "Eu sou um assistente virtual de recepção e não posso avaliar o seu caso. "
    "Depois do atendimento de urgência, posso ajudar a marcar o acompanhamento na clínica."
)

MENSAGEM_RISCO_VIDA = (
    "\nSe você está pensando em tirar a própria vida, você não está sozinho(a): "
    "ligue 188 (CVV, 24 horas, gratuito) ou 192 (SAMU)."
)


def detectar_emergencia(texto: str) -> list[str]:
    """Retorna os rótulos dos sinais de alerta encontrados no texto (lista vazia se nenhum)."""
    t = normalizar(texto)
    encontrados = []
    for rotulo, padroes in SINAIS_DE_EMERGENCIA:
        for padrao in padroes:
            for m in re.finditer(padrao, t):
                antes = t[max(0, m.start() - 20):m.start()]
                if _NEGACAO.search(antes):
                    continue
                encontrados.append(rotulo)
                break
            if rotulo in encontrados:
                break
    return encontrados


def mensagem_emergencia(sinais: list[str]) -> str:
    msg = MENSAGEM_EMERGENCIA.format(sinais=", ".join(sinais))
    if "risco à própria vida" in sinais:
        msg += MENSAGEM_RISCO_VIDA
    return msg
