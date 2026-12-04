"""Testes das ferramentas (não precisam de LLM nem do google-adk)."""

from datetime import date, timedelta

import pytest

from clinica_agent import banco
from clinica_agent.tools import (
    agendar_consulta,
    cancelar_consulta,
    consultar_agendamento,
    consultar_especialistas,
    listar_convenios_aceitos,
)


@pytest.fixture(autouse=True)
def agenda_temporaria(tmp_path, monkeypatch):
    monkeypatch.setenv("CLINICA_DB_PATH", str(tmp_path / "agenda.json"))
    banco.resetar(date.today())
    yield


def primeiro_horario(especialidade="Cardiologia", convenio="Unimed"):
    medico = consultar_especialistas(especialidade, convenio)[0]
    return medico["medico"], medico["horarios_livres"][0]


def test_consulta_filtra_por_especialidade_e_convenio():
    res = consultar_especialistas("cardiologia", "unimed")  # sem acento/maiúsculas
    assert [m["medico"] for m in res] == ["Dr. Ricardo Alves"]
    assert res[0]["horarios_livres"]


def test_consulta_convenio_nao_aceito_retorna_vazio():
    assert consultar_especialistas("Cardiologia", "Hapvida") == []


def test_particular_e_aceito_por_todos():
    res = consultar_especialistas("Clínica Geral", "Particular")
    assert {m["medico"] for m in res} == {"Dra. Ana Ribeiro", "Dr. Carlos Mendes"}


def test_agendar_retorna_protocolo_e_ocupa_horario():
    medico, horario = primeiro_horario()
    r = agendar_consulta("Maria Silva", medico, horario, "Unimed")
    assert r["status"] == "confirmado"
    assert r["protocolo"].startswith("CSI-")
    livres = consultar_especialistas("Cardiologia", "Unimed")[0]["horarios_livres"]
    assert horario not in livres


def test_horario_ocupado_sugere_proximo_do_mesmo_medico():
    medico, horario = primeiro_horario()
    agendar_consulta("Maria Silva", medico, horario, "Unimed")
    r = agendar_consulta("João Souza", medico, horario, "Amil")
    assert r["status"] == "erro"
    assert r["codigo"] == "HORARIO_OCUPADO"
    assert r["medico"] == medico
    assert r["proximo_horario_disponivel"] > horario


def test_horario_fora_da_grade_sugere_proximo():
    medico, horario = primeiro_horario()
    dia = horario.split()[0]
    r = agendar_consulta("Maria Silva", medico, f"{dia} 07:00", "Unimed")
    assert r["codigo"] == "HORARIO_INDISPONIVEL"
    assert r["proximo_horario_disponivel"] == horario


def test_aceita_data_no_formato_brasileiro():
    medico, horario = primeiro_horario()
    a, m, d = horario.split()[0].split("-")
    r = agendar_consulta("Maria Silva", medico, f"{d}/{m}/{a} {horario.split()[1]}", "Unimed")
    assert r["status"] == "confirmado"
    assert r["data_hora"] == horario


def test_convenio_nao_aceito_no_agendamento():
    medico, horario = primeiro_horario()
    r = agendar_consulta("Maria Silva", medico, horario, "Hapvida")
    assert r["codigo"] == "CONVENIO_NAO_ACEITO"
    assert "Unimed" in r["convenios_aceitos"]


def test_medico_inexistente():
    r = agendar_consulta("Maria", "Dr. House", (date.today() + timedelta(days=3)).isoformat() + " 09:00", "Unimed")
    assert r["codigo"] == "MEDICO_NAO_ENCONTRADO"


def test_nome_parcial_do_medico():
    _, horario = primeiro_horario()
    r = agendar_consulta("Maria", "Ricardo", horario, "Unimed")
    assert r["status"] == "confirmado" and r["medico"] == "Dr. Ricardo Alves"


def test_cancelar_libera_horario_e_nao_cancela_duas_vezes():
    medico, horario = primeiro_horario()
    protocolo = agendar_consulta("Maria", medico, horario, "Unimed")["protocolo"]
    assert cancelar_consulta(protocolo.lower()) is True
    assert horario in consultar_especialistas("Cardiologia", "Unimed")[0]["horarios_livres"]
    assert cancelar_consulta(protocolo) is False
    assert consultar_agendamento(protocolo)["situacao"] == "cancelado"


def test_cancelar_protocolo_inexistente():
    assert cancelar_consulta("CSI-000000") is False


def test_listar_convenios():
    mapa = listar_convenios_aceitos()
    assert "Particular" in mapa["Cardiologia"]
    assert "Hapvida" not in mapa["Cardiologia"]
