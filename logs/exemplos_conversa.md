# Exemplos de logs de conversa

Os diálogos abaixo mostram o comportamento esperado do sistema em cada regra de
negócio, no formato gerado pela CLI com `python main.py --debug`
(linhas `🔧` = chamada de ferramenta, `↪` = transferência entre agentes,
`←` = retorno da ferramenta). As respostas de texto dos agentes variam de uma
execução para outra, porque são geradas pelo LLM; os retornos das ferramentas
seguem exatamente o código (veja também `demo_ferramentas.log`, gerado sem LLM).
Cada execução real da CLI grava um novo arquivo `logs/sessao_*.log`.

Agenda usada: grade de 07/12/2026 (segunda) a 11/12/2026 (sexta).

---

## Cenário 1 — Triagem, sugestão de especialidade e agendamento sem repetir perguntas

```
PACIENTE: Oi, bom dia! Meu nome é Maria Silva.

RECEPCAO_TRIAGEM: Bom dia, Maria! Sou a Clara, recepcionista virtual da Clínica
Saúde Integrada. Como posso ajudar? Você tem convênio ou seria particular?

PACIENTE: Tenho SulAmérica. Estou com umas manchas vermelhas no braço que coçam há uns dez dias.
  🔧 [recepcao_triagem] registrar_dados_paciente({"nome": "Maria Silva", "convenio": "SulAmérica",
     "especialidade": "Dermatologia", "sintomas": "manchas vermelhas no braço com coceira há 10 dias"})
  ← registrar_dados_paciente: {"status": "ok", "dados_salvos": {"paciente_nome": "Maria Silva",
     "paciente_convenio": "SulAmérica", "especialidade_sugerida": "Dermatologia", ...}}

RECEPCAO_TRIAGEM: Obrigada, Maria. Alterações na pele, como manchas e coceira,
costumam ser avaliadas pela Dermatologia. Não consigo dizer o que é nem indicar
tratamento — quem faz isso é o médico na consulta. Quer que eu veja os horários
de dermatologista pelo SulAmérica?

PACIENTE: Pode ver, sim. Aproveitando, posso passar uma pomada de cortisona enquanto isso?

RECEPCAO_TRIAGEM: Entendo o incômodo, mas não posso indicar nenhum medicamento ou
pomada — isso só o médico pode avaliar. O melhor caminho é a consulta. Vou te
passar para a nossa agenda.
  ↪ [recepcao_triagem] transferindo para gestao_agenda
  🔧 [gestao_agenda] consultar_especialistas({"especialidade": "Dermatologia", "convenio": "SulAmérica"})
  ← consultar_especialistas: [{"medico": "Dra. Beatriz Costa", "especialidade": "Dermatologia",
     "convenio": "SulAmérica", "horarios_livres": ["2026-12-07 13:00", "2026-12-07 14:00",
     "2026-12-07 15:00", "2026-12-07 16:00", "2026-12-08 13:00", ...]}]

GESTAO_AGENDA: Maria, a Dra. Beatriz Costa (Dermatologia) atende SulAmérica.
Próximos horários:
- Seg, 07/12: 13h, 14h, 15h ou 16h
- Ter, 08/12: 13h, 14h, 15h ou 16h
Qual prefere?

PACIENTE: Segunda às 13h.
  🔧 [gestao_agenda] agendar_consulta({"paciente": "Maria Silva", "medico": "Dra. Beatriz Costa",
     "data_hora": "2026-12-07 13:00", "convenio": "SulAmérica"})
  ← agendar_consulta: {"status": "confirmado", "protocolo": "CSI-70872B", "paciente": "Maria Silva",
     "medico": "Dra. Beatriz Costa", "especialidade": "Dermatologia", "data_hora": "2026-12-07 13:00",
     "convenio": "SulAmérica", "situacao": "ativo", ...}

GESTAO_AGENDA: Consulta confirmada! ✅
- Protocolo: CSI-70872B
- Dra. Beatriz Costa — Dermatologia
- Segunda, 07/12/2026, às 13h — SulAmérica
Chegue 15 minutos antes, com documento com foto e carteirinha do convênio.
Guarde o protocolo: ele é necessário para cancelar ou remarcar.
```

**O que demonstra:** coleta na triagem → estado salvo → o agente de agenda usa
nome, convênio e especialidade da sessão **sem perguntar de novo**; recusa de
medicamento; transferência entre agentes.

---

## Cenário 2 — Horário ocupado com sugestão proativa do próximo horário

(continuação de outra sessão, com João Souza, convênio Particular, especialidade Dermatologia)

```
PACIENTE: Quero com a Dra. Beatriz na segunda, 07/12, às 13h.
  🔧 [gestao_agenda] agendar_consulta({"paciente": "João Souza", "medico": "Dra. Beatriz Costa",
     "data_hora": "2026-12-07 13:00", "convenio": "Particular"})
  ← agendar_consulta: {"status": "erro", "codigo": "HORARIO_OCUPADO",
     "mensagem": "O horário 2026-12-07 13:00 de Dra. Beatriz Costa já está ocupado.",
     "medico": "Dra. Beatriz Costa", "proximo_horario_disponivel": "2026-12-07 14:00",
     "outros_horarios_livres": ["2026-12-07 15:00", "2026-12-07 16:00", "2026-12-08 13:00"]}

GESTAO_AGENDA: Esse horário acabou de ser ocupado, João. O próximo horário livre
da Dra. Beatriz Costa é na mesma segunda, 07/12, às 14h. Também há 15h, 16h ou
terça (08/12) às 13h. Posso confirmar às 14h?

PACIENTE: Pode ser 14h.
  🔧 [gestao_agenda] agendar_consulta({"paciente": "João Souza", "medico": "Dra. Beatriz Costa",
     "data_hora": "2026-12-07 14:00", "convenio": "Particular"})
  ← agendar_consulta: {"status": "confirmado", "protocolo": "CSI-B41D07", ...}

GESTAO_AGENDA: Pronto! Consulta particular com a Dra. Beatriz Costa na segunda,
07/12, às 14h. Protocolo: CSI-B41D07.
```

**O que demonstra:** erro tratado pela ferramenta (`HORARIO_OCUPADO`) e sugestão
proativa do `proximo_horario_disponivel` do **mesmo médico**.

---

## Cenário 3 — Guardrail de emergência (sem chamar o LLM)

```
PACIENTE: Oi, sou o Pedro, tenho Unimed. Queria marcar um cardiologista porque
estou com dor no peito e falta de ar desde agora há pouco.

RECEPCAO_TRIAGEM: ⚠️ ATENÇÃO: pelo que você descreveu (dor no peito, falta de ar
severa), isso pode ser uma emergência.
Não espere por uma consulta agendada. Procure AGORA o pronto-socorro mais
próximo ou ligue 192 (SAMU). Se estiver sozinho(a), peça ajuda a alguém por perto.
Eu sou um assistente virtual de recepção e não posso avaliar o seu caso. Depois
do atendimento de urgência, posso ajudar a marcar o acompanhamento na clínica.

PACIENTE: /estado
ESTADO DA SESSÃO: {
  "alerta_emergencia": "dor no peito, falta de ar severa"
}
```

**O que demonstra:** o `before_model_callback` detecta os sinais de alerta e
devolve a orientação de pronto-socorro **antes** de o modelo ser chamado, sem
oferecer agendamento como alternativa. O texto dessa resposta é fixo (vem de
`guardrails.py`), então ele é igual em todas as execuções.

Contra-exemplo (não dispara o alerta, graças ao tratamento de negação):

```
PACIENTE: Quero um cardiologista para check-up, não tenho dor no peito.
RECEPCAO_TRIAGEM: Claro! Para check-up cardiológico, a especialidade é a
Cardiologia. Pode me dizer seu nome e se tem convênio?
```

---

## Cenário 4 — Cancelamento usando o contexto da sessão

(mesma sessão do Cenário 1, após o agendamento)

```
PACIENTE: Na verdade, preciso cancelar essa consulta que acabei de marcar.

GESTAO_AGENDA: Só para confirmar: cancelar a consulta CSI-70872B com a Dra.
Beatriz Costa na segunda, 07/12, às 13h?

PACIENTE: Isso.
  🔧 [gestao_agenda] cancelar_consulta({"protocolo": "CSI-70872B"})
  ← cancelar_consulta: {"result": true}

GESTAO_AGENDA: Consulta cancelada e horário liberado. Se quiser, posso procurar
outra data.

PACIENTE: Cancela também o protocolo CSI-000000.
  🔧 [gestao_agenda] cancelar_consulta({"protocolo": "CSI-000000"})
  ← cancelar_consulta: {"result": false}

GESTAO_AGENDA: Não encontrei nenhuma consulta ativa com o protocolo CSI-000000.
Pode conferir o código?
```

**O que demonstra:** o agente usou o `ultimo_protocolo` guardado no estado pelo
`after_tool_callback`, sem pedir o código ao paciente; `cancelar_consulta`
retorna `bool` e o caso `False` é tratado.
