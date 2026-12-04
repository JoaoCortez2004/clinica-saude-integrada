"""CLI interativa da Clínica Saúde Integrada (loop while).

Uso:
    python main.py              # conversa normal
    python main.py --reset      # recria a agenda antes de começar
    python main.py --debug      # mostra chamadas de ferramentas e transferências

Comandos durante a conversa:
    /estado   mostra o estado (memória) da sessão
    /reset    recria a agenda
    sair      encerra

Cada sessão é gravada em logs/sessao_AAAAMMDD_HHMMSS.log.
"""

import argparse
import asyncio
import json
import uuid
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / "clinica_agent" / ".env")
load_dotenv()

from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402

from clinica_agent import banco  # noqa: E402
from clinica_agent.agent import root_agent  # noqa: E402

APP_NAME = "clinica_saude_integrada"
USER_ID = "paciente_cli"
PASTA_LOGS = Path(__file__).parent / "logs"


class Registro:
    """Escreve a conversa na tela e no arquivo de log ao mesmo tempo."""

    def __init__(self, debug: bool):
        PASTA_LOGS.mkdir(exist_ok=True)
        self.debug = debug
        self.arquivo = PASTA_LOGS / f"sessao_{datetime.now():%Y%m%d_%H%M%S}.log"
        self._f = self.arquivo.open("w", encoding="utf-8")

    def escrever(self, linha: str, tela: bool = True):
        stamp = datetime.now().strftime("%H:%M:%S")
        self._f.write(f"[{stamp}] {linha}\n")
        self._f.flush()
        if tela:
            print(linha)

    def fechar(self):
        self._f.close()


async def conversar(debug: bool):
    session_service = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=session_service)
    session_id = str(uuid.uuid4())
    await session_service.create_session(app_name=APP_NAME, user_id=USER_ID, session_id=session_id)

    log = Registro(debug)
    log.escrever(f"=== Clínica Saúde Integrada — sessão {session_id} ===")
    log.escrever("Digite 'sair' para encerrar, '/estado' para ver a memória da sessão.\n")

    while True:
        try:
            texto = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            texto = "sair"
        if not texto:
            continue
        log.escrever(f"PACIENTE: {texto}", tela=False)

        if texto.lower() in {"sair", "exit", "quit"}:
            log.escrever("Atendimento encerrado. Até logo!")
            break
        if texto == "/estado":
            sessao = await session_service.get_session(
                app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
            log.escrever("ESTADO DA SESSÃO: " + json.dumps(dict(sessao.state), ensure_ascii=False, indent=2))
            continue
        if texto == "/reset":
            banco.resetar()
            log.escrever("(agenda recriada)")
            continue

        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
        async for evento in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=mensagem):
            for chamada in evento.get_function_calls() or []:
                if chamada.name == "transfer_to_agent":
                    log.escrever(f"  ↪ [{evento.author}] transferindo para {chamada.args.get('agent_name')}",
                                 tela=debug)
                else:
                    log.escrever(f"  🔧 [{evento.author}] {chamada.name}({json.dumps(chamada.args, ensure_ascii=False)})",
                                 tela=debug)
            for resposta in evento.get_function_responses() or []:
                if resposta.name != "transfer_to_agent":
                    log.escrever(f"  ← {resposta.name}: {json.dumps(resposta.response, ensure_ascii=False)}",
                                 tela=debug)
            if evento.is_final_response() and evento.content and evento.content.parts:
                texto_resposta = "".join(p.text or "" for p in evento.content.parts).strip()
                if texto_resposta:
                    log.escrever(f"\n{evento.author.upper()}: {texto_resposta}\n")

    log.fechar()
    print(f"\nLog salvo em {log.arquivo}")


def main():
    parser = argparse.ArgumentParser(description="Recepcionista virtual da Clínica Saúde Integrada")
    parser.add_argument("--reset", action="store_true", help="recria a agenda antes de começar")
    parser.add_argument("--debug", action="store_true", help="mostra ferramentas e transferências")
    args = parser.parse_args()
    if args.reset:
        banco.resetar()
    asyncio.run(conversar(args.debug))


if __name__ == "__main__":
    main()
