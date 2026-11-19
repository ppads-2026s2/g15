# Sprint 4 — Gestão de presença dos inscritos

## O que foi entregue

| Item da sprint | Onde está |
|---|---|
| Registro de presença dos participantes inscritos | `POST /sessoes/{sessao_id}/presencas` (`app/routers/presencas.py`, `app/crud_presencas.py`) |
| Interface de consulta da lista de inscritos por evento | Menu **Controle de presença** (`frontend/index.html`, `frontend/presenca.js`) e `GET /eventos/{evento_id}/presencas` |
| Confirmação de presença | Botões **Presente** / **Ausente** por participante e **Marcar pendentes da sessão como presentes** |
| Atualização e correção dos registros | `PUT /presencas/{presenca_id}` e botão **Corrigir** (motivo obrigatório) |
| Vínculo correto com os eventos | Tabela `presencas` ligada à inscrição (inscrição → sessão → evento); a API recusa inscrições de outra sessão e sessões de outro evento |
| Testes de registro e consulta | `tests/test_presenca.py` |

## Regras de negócio

- Só inscrições **confirmadas** aparecem na lista e recebem presença (fila de espera e canceladas não).
- A chamada de uma sessão abre **30 minutos antes do início** (configurável pela variável de ambiente `PRESENCA_ANTECEDENCIA_MINUTOS`) e continua aberta depois do fim.
- Cada inscrição tem **um único registro** de presença. Para mudar, usa-se a correção, que guarda quem corrigiu, quando e o motivo.
- O registro em lote é **tudo ou nada**: se uma linha for inválida, nenhuma é salva.
- Eventos **cancelados** não aceitam registro nem correção de presença.
- Todas as rotas de presença são exclusivas do **organizador**.

## Endpoints

```
GET  /eventos/{evento_id}/presencas?sessao_id=&situacao=pendente|presente|ausente
POST /sessoes/{sessao_id}/presencas   {"registros": [{"inscricao_id": 1, "presente": true, "observacao": "opcional"}]}
PUT  /presencas/{presenca_id}         {"presente": false, "observacao": "opcional", "motivo": "obrigatório"}
```

## Banco de dados

Nova tabela `presencas` (ver `sql/init.sql` e a classe `Presenca` em `app/models.py`). Em bancos que já existiam, o FastAPI cria a tabela automaticamente ao iniciar (`Base.metadata.create_all`).

## Como testar manualmente

1. Entre como organizador, crie um espaço, um evento e uma sessão que comece **daqui a alguns minutos**.
2. Em outra aba anônima, crie uma conta de participante e inscreva-se na sessão.
3. Volte ao organizador, abra **Controle de presença**, escolha o evento e clique em **Presente** ou **Ausente**.
4. Clique em **Corrigir** para alterar um registro informando o motivo.

## Testes automáticos

```
.venv\Scripts\python.exe -m pytest tests -q
```
