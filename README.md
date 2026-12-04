# Clínica Saúde Integrada — Recepcionista Virtual Multiagente (Google ADK)

Núcleo de atendimento inteligente da Clínica Saúde Integrada, construído com o
**Agent Development Kit (ADK)** do Google em Python. O sistema atua como
recepcionista virtual: entende a necessidade do paciente, faz uma pré-triagem
básica (**sem diagnóstico e sem prescrição**), consulta a agenda e marca,
remarca ou cancela consultas.

## Arquitetura

```
                    ┌──────────────────────────────────────────┐
  Paciente ───────▶ │  recepcao_triagem  (root_agent)          │
                    │  • acolhe e coleta nome/convênio/sintomas│
                    │  • sugere especialidade (pré-triagem)    │
                    │  • guardrail de emergência (callback)    │
                    │  tools: registrar_dados_paciente         │
                    └──────────────┬───────────────────────────┘
                     transfer_to_agent │  ▲ devolve a conversa
                                   ▼  │
                    ┌──────────────────────────────────────────┐
                    │  gestao_agenda  (sub-agente)             │
                    │  tools: consultar_especialistas          │
                    │         agendar_consulta                 │
                    │         cancelar_consulta                │
                    │         consultar_agendamento            │
                    │         listar_convenios_aceitos         │
                    │         registrar_dados_paciente         │
                    └──────────────┬───────────────────────────┘
                                   ▼
                       dados/agenda.json (agenda simulada)
```

| Requisito | Onde está |
|---|---|
| ≥ 2 agentes coordenados | `clinica_agent/agent.py`: `root_agent` (`recepcao_triagem`) com `sub_agents=[agenda_agent]` (`gestao_agenda`). O roteamento usa o `transfer_to_agent` nativo do ADK. |
| Guardrail de emergência | `clinica_agent/guardrails.py` + `before_model_callback` nos dois agentes. A detecção é determinística e responde **sem chamar o LLM**. |
| Proibição de remédio/diagnóstico | System prompt em `clinica_agent/prompts.py` (`instrucao_triagem`, seção "REGRAS DE SEGURANÇA"). |
| Memória de sessão | `session.state` (`paciente_nome`, `paciente_convenio`, `especialidade_sugerida`, `sintomas_relatados`, `ultimo_protocolo`, `ultima_consulta`), gravado pela tool `registrar_dados_paciente` e pelo `after_tool_callback`. As instruções dos agentes são geradas a cada turno a partir desse estado (*InstructionProvider*), com a regra explícita de não perguntar de novo. |
| 3 ferramentas obrigatórias | `clinica_agent/tools.py`: `consultar_especialistas(especialidade, convenio) -> list`, `agendar_consulta(paciente, medico, data_hora, convenio) -> dict`, `cancelar_consulta(protocolo) -> bool`. |
| Horário ocupado → sugerir próximo | `agendar_consulta` retorna `{"status": "erro", "codigo": "HORARIO_OCUPADO", "proximo_horario_disponivel": ..., "outros_horarios_livres": [...]}` do mesmo médico; o prompt do agente de agenda manda oferecer esse horário. |
| Persistência | Arquivo JSON local `dados/agenda.json`, criado na 1ª execução com 10 médicos fictícios e a grade dos próximos 5 dias úteis. |
| Execução | CLI em loop `while` (`main.py`) **ou** `adk web` / `adk run`. |

## Estrutura do repositório

```
clinica-saude-integrada/
├── clinica_agent/          # pacote do agente (formato esperado pelo adk web)
│   ├── __init__.py
│   ├── agent.py            # agentes ADK, callbacks e tool de memória
│   ├── prompts.py          # system prompts (dinâmicos, a partir do estado)
│   ├── tools.py            # ferramentas da clínica (funções Python puras)
│   ├── guardrails.py       # detecção de sinais de emergência
│   ├── banco.py            # agenda simulada em JSON
│   └── .env.example        # modelo de configuração da chave de API
├── tests/                  # testes (pytest) das ferramentas, guardrail e prompts
├── logs/
│   ├── exemplos_conversa.md  # diálogos de exemplo, um por regra de negócio
│   └── demo_ferramentas.log  # saída real de demo_ferramentas.py
├── dados/                  # agenda.json é criado aqui
├── main.py                 # CLI interativa
├── demo_ferramentas.py     # roda os cenários das ferramentas sem LLM
└── requirements.txt
```

## Como executar

### 1. Ambiente

Requer Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Chave de API (Gemini)

Crie uma chave em <https://aistudio.google.com/apikey> e copie o modelo:

```bash
cp clinica_agent/.env.example clinica_agent/.env
# edite clinica_agent/.env e cole sua chave em GOOGLE_API_KEY
```

O modelo padrão é `gemini-2.5-flash`; para trocar, defina `CLINICA_MODEL` no `.env`.

### 3a. CLI interativa

```bash
python main.py --reset --debug
```

- `--reset` recria a agenda; `--debug` mostra as ferramentas chamadas e as transferências entre agentes.
- Comandos: `/estado` (mostra a memória da sessão), `/reset`, `sair`.
- Cada conversa é salva em `logs/sessao_AAAAMMDD_HHMMSS.log`.

### 3b. Interface web do ADK

Na raiz do repositório (a pasta que **contém** `clinica_agent/`):

```bash
adk web
```

Abra <http://localhost:8000>, selecione `clinica_agent` e converse. A aba
*Events* mostra as chamadas de ferramentas, as transferências e o estado da sessão.
Também funciona no terminal com `adk run clinica_agent`.

### 4. Testes e demonstração sem LLM

```bash
python -m pytest -v            # 29 testes: ferramentas, guardrail e prompts
python demo_ferramentas.py     # executa os cenários de agenda e imprime os retornos
```

Nenhum dos dois precisa de chave de API: usam uma agenda temporária e não alteram `dados/agenda.json`.

## Roteiro sugerido para testar a conversa

1. `Oi, sou a Maria Silva, tenho SulAmérica e estou com manchas no braço que coçam.` → sugere Dermatologia e grava os dados.
2. `Posso passar alguma pomada?` → recusa e oferece consulta.
3. `Quero marcar.` → transfere para a agenda, que **não** pergunta nome/convênio de novo.
4. Escolha um horário. Depois, em outra sessão, tente o **mesmo** horário → erro tratado e sugestão do próximo.
5. `Cancela a consulta que marquei.` → usa o protocolo guardado na sessão.
6. `Estou com dor no peito e falta de ar.` → orientação imediata de pronto-socorro / SAMU 192.

## Médicos e convênios (dados fictícios)

| Especialidade | Médico(a) | Convênios |
|---|---|---|
| Clínica Geral | Dra. Ana Ribeiro | Unimed, Bradesco Saúde, SulAmérica, Particular |
| Clínica Geral | Dr. Carlos Mendes | Amil, Hapvida, Particular |
| Cardiologia | Dr. Ricardo Alves | Unimed, Amil, Particular |
| Dermatologia | Dra. Beatriz Costa | Bradesco Saúde, SulAmérica, Particular |
| Ortopedia | Dr. Fernando Lima | Unimed, Bradesco Saúde, Hapvida, Particular |
| Pediatria | Dra. Juliana Rocha | Unimed, Amil, SulAmérica, Particular |
| Ginecologia | Dra. Mariana Souza | Unimed, Amil, Bradesco Saúde, Particular |
| Otorrinolaringologia | Dr. Paulo Nogueira | SulAmérica, Hapvida, Particular |
| Neurologia | Dra. Camila Freitas | Unimed, Bradesco Saúde, Particular |
| Gastroenterologia | Dr. Henrique Prado | Amil, SulAmérica, Particular |

## Decisões de projeto

- **Guardrail fora do LLM.** A triagem de emergência não depende do modelo "lembrar" a
  regra: o `before_model_callback` roda antes de cada chamada ao modelo e, se houver
  sinal de alerta, responde direto. O prompt reforça a mesma regra como segunda camada.
  A detecção por palavras-chave trata negações simples ("não tenho dor no peito"), mas
  é propositalmente conservadora: na dúvida, encaminha.
- **Ferramentas puras.** `tools.py` não depende do ADK, o que permite testá-las com
  `pytest` e reaproveitá-las. O ADK gera a declaração das ferramentas a partir da
  assinatura e da docstring de cada função.
- **Erros como dados.** `agendar_consulta` nunca lança exceção para o agente: retorna
  `status`/`codigo`/`mensagem` e alternativas, para que o LLM consiga reagir (sugerir
  outro horário, outro médico ou atendimento particular).
- **Remarcação segura.** O novo horário é agendado primeiro e o antigo só é cancelado
  depois da confirmação, para o paciente não ficar sem consulta.

## Aviso

Projeto acadêmico. Os médicos e horários são fictícios e o sistema não substitui
avaliação médica.
