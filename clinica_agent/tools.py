"""Ferramentas (tools) do ambiente simulado da clínica.

São funções Python puras: o ADK lê a assinatura e a docstring de cada uma
para montar a declaração da ferramenta enviada ao modelo. Por isso as
docstrings estão escritas para o modelo, explicando parâmetros e retornos.

Ferramentas obrigatórias da atividade:
    - consultar_especialistas(especialidade, convenio) -> list
    - agendar_consulta(paciente, medico, data_hora, convenio) -> dict
    - cancelar_consulta(protocolo) -> bool

Ferramentas auxiliares:
    - listar_convenios_aceitos() -> dict
    - consultar_agendamento(protocolo) -> dict
"""


import uuid
from datetime import datetime

from . import banco
from .banco import FORMATO_DATA_HORA, normalizar

MAX_HORARIOS_LISTADOS = 8

_FORMATOS_ACEITOS = (
    "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %Hh%M",
    "%d/%m/%Y %Hh",
    "%Y-%m-%dT%H:%M",
)


# ----------------------------------------------------------------- auxiliares

def _parse_data_hora(texto: str) -> datetime | None:
    texto = (texto or "").strip()
    for formato in _FORMATOS_ACEITOS:
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    return None


def _convenio_aceito(medico: dict, convenio: str) -> bool:
    alvo = normalizar(convenio) or "particular"
    return any(normalizar(c) == alvo for c in medico["convenios"])


def _horarios_livres(medico: dict, a_partir_de: datetime | None = None) -> list[str]:
    agora = a_partir_de or datetime.now()
    ocupados = set(medico["ocupados"])
    livres = [h for h in medico["grade"] if h not in ocupados
              and datetime.strptime(h, FORMATO_DATA_HORA) > agora]
    return sorted(livres)


def _buscar_medico(dados: dict, nome: str) -> dict | None:
    alvo = normalizar(nome).replace("dra. ", "").replace("dr. ", "")
    for m in dados["medicos"]:
        nome_m = normalizar(m["nome"])
        if normalizar(nome) == nome_m or alvo == nome_m.replace("dra. ", "").replace("dr. ", ""):
            return m
    # busca parcial (ex.: "Ricardo" ou "Dr. Ricardo")
    candidatos = [m for m in dados["medicos"] if alvo and alvo in normalizar(m["nome"])]
    return candidatos[0] if len(candidatos) == 1 else None


def _novo_protocolo(dados: dict) -> str:
    while True:
        protocolo = "CSI-" + uuid.uuid4().hex[:6].upper()
        if protocolo not in dados["agendamentos"]:
            return protocolo


# ------------------------------------------------------------------ ferramentas

def consultar_especialistas(especialidade: str, convenio: str) -> list:
    """Lista os médicos de uma especialidade que atendem pelo convênio informado.

    Args:
        especialidade: Especialidade médica desejada (ex.: "Cardiologia",
            "Clínica Geral", "Dermatologia").
        convenio: Nome do convênio do paciente (ex.: "Unimed", "Amil") ou
            "Particular" para atendimento sem convênio.

    Returns:
        Lista de dicionários, um por médico, com as chaves "medico",
        "especialidade", "convenio" e "horarios_livres" (até 8 próximos
        horários no formato "AAAA-MM-DD HH:MM"). Lista vazia quando nenhum
        médico daquela especialidade atende pelo convênio.
    """
    dados = banco.carregar()
    esp = normalizar(especialidade)
    resultado = []
    for m in dados["medicos"]:
        if normalizar(m["especialidade"]) != esp:
            continue
        if not _convenio_aceito(m, convenio):
            continue
        livres = _horarios_livres(m)
        if not livres:
            continue
        resultado.append({
            "medico": m["nome"],
            "especialidade": m["especialidade"],
            "convenio": convenio or "Particular",
            "horarios_livres": livres[:MAX_HORARIOS_LISTADOS],
        })
    return resultado


def agendar_consulta(paciente: str, medico: str, data_hora: str, convenio: str) -> dict:
    """Agenda uma consulta, validando se o horário ainda está livre.

    Args:
        paciente: Nome completo do paciente.
        medico: Nome do médico exatamente como retornado por
            consultar_especialistas (ex.: "Dr. Ricardo Alves").
        data_hora: Data e hora no formato "AAAA-MM-DD HH:MM".
        convenio: Convênio do paciente ou "Particular".

    Returns:
        Em caso de sucesso: {"status": "confirmado", "protocolo": ..., ...}.
        Em caso de erro: {"status": "erro", "codigo": ..., "mensagem": ...}.
        Quando o horário está ocupado ou não existe na agenda do médico, o
        erro inclui "proximo_horario_disponivel" e "outros_horarios_livres"
        do mesmo médico, que devem ser oferecidos ao paciente.
    """
    if not (paciente or "").strip():
        return {"status": "erro", "codigo": "PACIENTE_NAO_INFORMADO",
                "mensagem": "Informe o nome do paciente."}

    instante = _parse_data_hora(data_hora)
    if instante is None:
        return {"status": "erro", "codigo": "DATA_INVALIDA",
                "mensagem": "Use o formato AAAA-MM-DD HH:MM (ex.: 2026-12-07 09:00)."}
    chave = instante.strftime(FORMATO_DATA_HORA)

    with banco.lock():
        dados = banco.carregar()
        m = _buscar_medico(dados, medico)
        if m is None:
            return {"status": "erro", "codigo": "MEDICO_NAO_ENCONTRADO",
                    "mensagem": f"Não há médico chamado '{medico}' na clínica.",
                    "medicos_da_clinica": [x["nome"] for x in dados["medicos"]]}

        if not _convenio_aceito(m, convenio):
            return {"status": "erro", "codigo": "CONVENIO_NAO_ACEITO",
                    "mensagem": f"{m['nome']} não atende pelo convênio '{convenio}'.",
                    "convenios_aceitos": m["convenios"]}

        if chave in m["ocupados"] or chave not in m["grade"] or instante <= datetime.now():
            livres = _horarios_livres(m, a_partir_de=max(instante, datetime.now()))
            if not livres:  # nada depois do horário pedido: oferece o primeiro livre
                livres = _horarios_livres(m)
            codigo = "HORARIO_OCUPADO" if chave in m["ocupados"] else "HORARIO_INDISPONIVEL"
            mensagem = (f"O horário {chave} de {m['nome']} já está ocupado."
                        if codigo == "HORARIO_OCUPADO"
                        else f"{m['nome']} não atende em {chave}.")
            return {"status": "erro", "codigo": codigo, "mensagem": mensagem,
                    "medico": m["nome"],
                    "proximo_horario_disponivel": livres[0] if livres else None,
                    "outros_horarios_livres": livres[1:4]}

        protocolo = _novo_protocolo(dados)
        m["ocupados"].append(chave)
        registro = {
            "protocolo": protocolo,
            "paciente": paciente.strip(),
            "medico": m["nome"],
            "especialidade": m["especialidade"],
            "data_hora": chave,
            "convenio": convenio or "Particular",
            "situacao": "ativo",
            "criado_em": datetime.now().isoformat(timespec="seconds"),
        }
        dados["agendamentos"][protocolo] = registro
        banco.salvar(dados)

    return {"status": "confirmado", **registro,
            "orientacao": "Chegar com 15 minutos de antecedência, com documento "
                          "com foto e carteirinha do convênio."}


def cancelar_consulta(protocolo: str) -> bool:
    """Cancela uma consulta pelo código de protocolo e libera o horário.

    Args:
        protocolo: Código recebido no agendamento (ex.: "CSI-3FA9C1").

    Returns:
        True se a consulta foi encontrada e cancelada; False se o protocolo
        não existe ou a consulta já estava cancelada.
    """
    chave = (protocolo or "").strip().upper()
    with banco.lock():
        dados = banco.carregar()
        registro = dados["agendamentos"].get(chave)
        if not registro or registro["situacao"] != "ativo":
            return False
        for m in dados["medicos"]:
            if m["nome"] == registro["medico"] and registro["data_hora"] in m["ocupados"]:
                m["ocupados"].remove(registro["data_hora"])
        registro["situacao"] = "cancelado"
        registro["cancelado_em"] = datetime.now().isoformat(timespec="seconds")
        banco.salvar(dados)
    return True


def consultar_agendamento(protocolo: str) -> dict:
    """Busca os dados de um agendamento pelo protocolo (útil antes de remarcar).

    Args:
        protocolo: Código do agendamento (ex.: "CSI-3FA9C1").

    Returns:
        Dicionário com os dados da consulta e sua situação ("ativo" ou
        "cancelado"), ou {"status": "erro", ...} se o protocolo não existir.
    """
    dados = banco.carregar()
    registro = dados["agendamentos"].get((protocolo or "").strip().upper())
    if not registro:
        return {"status": "erro", "codigo": "PROTOCOLO_NAO_ENCONTRADO",
                "mensagem": f"Nenhuma consulta com o protocolo '{protocolo}'."}
    return {"status": "ok", **registro}


def listar_convenios_aceitos() -> dict:
    """Mostra quais convênios cada especialidade da clínica aceita.

    Returns:
        Dicionário {especialidade: [convênios aceitos por pelo menos um médico]}.
        "Particular" é aceito por todos os médicos.
    """
    dados = banco.carregar()
    mapa: dict[str, set[str]] = {}
    for m in dados["medicos"]:
        mapa.setdefault(m["especialidade"], set()).update(m["convenios"])
    return {esp: sorted(conv) for esp, conv in sorted(mapa.items())}
