"""Demonstração das ferramentas e do guardrail SEM LLM (não precisa de chave de API).

Executa os cenários de negócio diretamente e imprime cada chamada e retorno,
no mesmo formato do log da CLI. Útil para validar a lógica da agenda.

    python demo_ferramentas.py
"""

import json
import os
import tempfile
from pathlib import Path

os.environ.setdefault("CLINICA_DB_PATH", str(Path(tempfile.mkdtemp()) / "agenda_demo.json"))

from clinica_agent import banco  # noqa: E402
from clinica_agent.guardrails import detectar_emergencia, mensagem_emergencia  # noqa: E402
from clinica_agent.tools import (  # noqa: E402
    agendar_consulta,
    cancelar_consulta,
    consultar_especialistas,
)


def chamar(funcao, **kwargs):
    print(f"🔧 {funcao.__name__}({json.dumps(kwargs, ensure_ascii=False)})")
    r = funcao(**kwargs)
    print(f"← {json.dumps(r, ensure_ascii=False, indent=2)}\n")
    return r


def main():
    banco.resetar()

    print("=== 1. Guardrail de emergência ===")
    for frase in ["Estou com dor no peito e suando frio", "Tenho manchas na pele que coçam"]:
        sinais = detectar_emergencia(frase)
        print(f"PACIENTE: {frase}")
        print(f"sinais detectados: {sinais}")
        print(mensagem_emergencia(sinais) if sinais else "→ segue fluxo normal de triagem")
        print()

    print("=== 2. Consulta de especialistas ===")
    medicos = chamar(consultar_especialistas, especialidade="Dermatologia", convenio="SulAmérica")
    medico, horario = medicos[0]["medico"], medicos[0]["horarios_livres"][0]

    print("=== 3. Agendamento ===")
    ok = chamar(agendar_consulta, paciente="Maria Silva", medico=medico,
                data_hora=horario, convenio="SulAmérica")

    print("=== 4. Mesmo horário para outro paciente (deve falhar e sugerir o próximo) ===")
    chamar(agendar_consulta, paciente="João Souza", medico=medico,
           data_hora=horario, convenio="Particular")

    print("=== 5. Convênio não aceito ===")
    chamar(agendar_consulta, paciente="João Souza", medico=medico,
           data_hora=medicos[0]["horarios_livres"][1], convenio="Hapvida")

    print("=== 6. Cancelamento ===")
    chamar(cancelar_consulta, protocolo=ok["protocolo"])
    chamar(cancelar_consulta, protocolo=ok["protocolo"])  # segunda vez: False

    print("=== 7. Horário liberado volta para a agenda ===")
    livres = consultar_especialistas("Dermatologia", "SulAmérica")[0]["horarios_livres"]
    print(f"{horario} livre novamente? {horario in livres}")


if __name__ == "__main__":
    main()
