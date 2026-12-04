"""Camada de dados simulada da Clínica Saúde Integrada.

Persistência simples em arquivo JSON local (dados/agenda.json). Na primeira
execução o arquivo é criado com médicos fictícios e uma grade de horários
para os próximos dias úteis.

O caminho do arquivo pode ser trocado pela variável de ambiente
CLINICA_DB_PATH (os testes usam isso para não mexer na agenda real).
"""

from __future__ import annotations

import json
import os
import threading
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

_LOCK = threading.RLock()

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
CAMINHO_PADRAO = RAIZ_PROJETO / "dados" / "agenda.json"

FORMATO_DATA_HORA = "%Y-%m-%d %H:%M"

# Médicos fictícios: nome, especialidade, convênios aceitos e horários de atendimento.
MEDICOS_BASE = [
    {"nome": "Dra. Ana Ribeiro", "especialidade": "Clínica Geral",
     "convenios": ["Unimed", "Bradesco Saúde", "SulAmérica", "Particular"],
     "horas": ["08:00", "09:00", "10:00", "11:00"]},
    {"nome": "Dr. Carlos Mendes", "especialidade": "Clínica Geral",
     "convenios": ["Amil", "Hapvida", "Particular"],
     "horas": ["14:00", "15:00", "16:00"]},
    {"nome": "Dr. Ricardo Alves", "especialidade": "Cardiologia",
     "convenios": ["Unimed", "Amil", "Particular"],
     "horas": ["09:00", "10:00", "11:00"]},
    {"nome": "Dra. Beatriz Costa", "especialidade": "Dermatologia",
     "convenios": ["Bradesco Saúde", "SulAmérica", "Particular"],
     "horas": ["13:00", "14:00", "15:00", "16:00"]},
    {"nome": "Dr. Fernando Lima", "especialidade": "Ortopedia",
     "convenios": ["Unimed", "Bradesco Saúde", "Hapvida", "Particular"],
     "horas": ["08:00", "09:30", "11:00"]},
    {"nome": "Dra. Juliana Rocha", "especialidade": "Pediatria",
     "convenios": ["Unimed", "Amil", "SulAmérica", "Particular"],
     "horas": ["08:00", "09:00", "10:00", "14:00"]},
    {"nome": "Dra. Mariana Souza", "especialidade": "Ginecologia",
     "convenios": ["Unimed", "Amil", "Bradesco Saúde", "Particular"],
     "horas": ["10:00", "11:00", "15:00"]},
    {"nome": "Dr. Paulo Nogueira", "especialidade": "Otorrinolaringologia",
     "convenios": ["SulAmérica", "Hapvida", "Particular"],
     "horas": ["09:00", "10:00", "16:00"]},
    {"nome": "Dra. Camila Freitas", "especialidade": "Neurologia",
     "convenios": ["Unimed", "Bradesco Saúde", "Particular"],
     "horas": ["13:00", "14:00"]},
    {"nome": "Dr. Henrique Prado", "especialidade": "Gastroenterologia",
     "convenios": ["Amil", "SulAmérica", "Particular"],
     "horas": ["08:00", "10:00", "15:00"]},
]

DIAS_UTEIS_NA_GRADE = 5


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar textos digitados pelo paciente."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.lower().split())


def caminho_db() -> Path:
    return Path(os.getenv("CLINICA_DB_PATH", str(CAMINHO_PADRAO)))


def proximos_dias_uteis(inicio: date, quantidade: int) -> list[date]:
    dias, atual = [], inicio
    while len(dias) < quantidade:
        atual += timedelta(days=1)
        if atual.weekday() < 5:  # segunda a sexta
            dias.append(atual)
    return dias


def gerar_banco_inicial(data_base: date | None = None) -> dict:
    """Cria a estrutura de dados com a grade dos próximos dias úteis."""
    data_base = data_base or date.today()
    dias = proximos_dias_uteis(data_base, DIAS_UTEIS_NA_GRADE)
    medicos = []
    for m in MEDICOS_BASE:
        grade = [f"{d.isoformat()} {h}" for d in dias for h in m["horas"]]
        medicos.append({
            "nome": m["nome"],
            "especialidade": m["especialidade"],
            "convenios": m["convenios"],
            "grade": grade,       # todos os horários de atendimento
            "ocupados": [],       # horários já reservados
        })
    return {"gerado_em": datetime.now().isoformat(timespec="seconds"),
            "medicos": medicos, "agendamentos": {}}


def carregar() -> dict:
    with _LOCK:
        caminho = caminho_db()
        if not caminho.exists():
            dados = gerar_banco_inicial()
            salvar(dados)
            return dados
        with caminho.open(encoding="utf-8") as f:
            return json.load(f)


def salvar(dados: dict) -> None:
    with _LOCK:
        caminho = caminho_db()
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = caminho.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        tmp.replace(caminho)


def resetar(data_base: date | None = None) -> dict:
    """Recria a agenda do zero (útil para demonstrações e testes)."""
    dados = gerar_banco_inicial(data_base)
    salvar(dados)
    return dados


def lock() -> threading.RLock:
    return _LOCK
