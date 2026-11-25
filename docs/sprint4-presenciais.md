# Sprint 4 — Registro de participantes não inscritos (presenciais)

## O que foi entregue

| Item da sprint | Onde está |
|---|---|
| Cadastro de participantes que entram sem inscrição prévia | `POST /participantes-presenciais` (`app/routers/presenciais.py`, `app/crud_presenciais.py`) |
| Formulário de registro no dia do evento | Menu **Participantes presenciais** (`frontend/index.html`, `frontend/presenciais.js`) |
| Associação aos respectivos eventos | Campo `evento_id` obrigatório e `sessao_id` opcional (validado: a sessão precisa ser do evento) |
| Inscritos e não inscritos identificados separadamente | Tabela própria `participantes_presenciais`, rota própria e selo **Não inscrito** (`tipo: "nao_inscrito"`) |
| Evitar registros duplicados | Regras abaixo + constraints únicas no banco |
| Testes de cadastro e consulta | `tests/test_presenciais.py` |

## Regras de negócio

- Só o **organizador** cadastra e consulta.
- Obrigatórios: evento, nome e e-mail. Opcionais: sessão, RA/CPF e telefone.
- E-mail é salvo em minúsculas; o documento só com letras e números (`123.456.789-00` vira `12345678900`).
- **Sem duplicidade no mesmo evento:** o mesmo e-mail **ou** o mesmo documento já cadastrado é recusado (409), informando quem já está registrado. A mesma pessoa pode ser cadastrada em eventos diferentes.
- Quem já tem **inscrição confirmada** no evento (conta com o mesmo e-mail) não é cadastrado aqui (409): a presença dele é registrada em **Controle de presença**. Inscrição cancelada ou só em lista de espera não bloqueia.
- Eventos **cancelados** não aceitam cadastro.
- O cadastro **não cria usuário nem inscrição**: não ocupa vaga e não aparece na lista de inscritos.

## Endpoints

```
POST /participantes-presenciais
     {"evento_id": 1, "sessao_id": null, "nome": "Carla Souza", "email": "carla@exemplo.com",
      "documento": "123.456.789-00", "telefone": "(11) 98888-7777"}
GET  /eventos/{evento_id}/participantes-presenciais?sessao_id=&busca=
```

`busca` procura em nome, e-mail e documento.

## Banco de dados

Nova tabela `participantes_presenciais` (ver `sql/init.sql` e a classe `ParticipantePresencial` em `app/models.py`), com `UNIQUE (evento_id, email)` e `UNIQUE (evento_id, documento)`. Em bancos que já existiam, o FastAPI cria a tabela ao iniciar (`Base.metadata.create_all`).

## Como testar manualmente

1. Entre como organizador e abra **Participantes presenciais**.
2. Escolha o evento, preencha nome e e-mail e clique em **Cadastrar participante**.
3. O participante aparece na lista com o selo **Não inscrito**.
4. Tente cadastrar de novo o mesmo e-mail ou RA/CPF: o sistema recusa.
5. Tente cadastrar o e-mail de alguém inscrito e confirmado no evento: o sistema orienta a usar o Controle de presença.

## Testes automáticos

```
python -m pytest tests/test_presenciais.py -q
```
