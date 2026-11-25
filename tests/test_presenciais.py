"""Testes da Sprint 4: cadastro e consulta de participantes presenciais (sem inscrição)."""

import itertools
from datetime import timedelta
from pathlib import Path

import pytest

from app.tempo import agora

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------
_proximo_dia = itertools.count(1)


def _iso(momento):
    return momento.replace(microsecond=0).isoformat()


def criar_espaco(client):
    resposta = client.post(
        "/espacos", json={"nome": "Auditorio Principal", "tipo": "auditorio", "capacidade": 120}
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def criar_evento(client, nome="Semana da FCI"):
    resposta = client.post(
        "/eventos",
        json={"nome": nome, "data_inicio": "2026-10-01", "data_fim": "2026-10-03"},
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def criar_sessao(client, evento, espaco, titulo=None):
    dias = next(_proximo_dia)
    inicio = (agora() + timedelta(days=dias)).replace(hour=9, minute=0, second=0, microsecond=0)
    resposta = client.post(
        "/sessoes",
        json={
            "evento_id": evento["id"],
            "espaco_id": espaco["id"],
            "titulo": titulo or f"Sessao {dias}",
            "data_hora_inicio": _iso(inicio),
            "data_hora_fim": _iso(inicio + timedelta(hours=1)),
        },
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def cadastrar(client, evento, nome="Carla Souza", email="carla@exemplo.com", **extra):
    corpo = {"evento_id": evento["id"], "nome": nome, "email": email, **extra}
    return client.post("/participantes-presenciais", json=corpo)


def lista(client, evento, **params):
    resposta = client.get(f"/eventos/{evento['id']}/participantes-presenciais", params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


@pytest.fixture()
def cenario(client):
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento, espaco)
    return {"espaco": espaco, "evento": evento, "sessao": sessao}


# ---------------------------------------------------------------------------
# Cadastro
# ---------------------------------------------------------------------------
def test_cadastra_participante_sem_inscricao(client, cenario):
    resposta = cadastrar(
        client, cenario["evento"], documento="123.456.789-00", telefone="(11) 98888-7777"
    )

    assert resposta.status_code == 201, resposta.text
    dados = resposta.json()
    assert dados["nome"] == "Carla Souza"
    assert dados["email"] == "carla@exemplo.com"
    assert dados["documento"] == "12345678900"
    assert dados["evento_id"] == cenario["evento"]["id"]
    assert dados["evento_nome"] == "Semana da FCI"
    assert dados["sessao_id"] is None
    assert dados["tipo"] == "nao_inscrito"
    assert dados["registrado_por_id"] is not None


def test_documento_e_telefone_sao_opcionais(client, cenario):
    resposta = cadastrar(client, cenario["evento"])

    assert resposta.status_code == 201
    assert resposta.json()["documento"] is None
    assert resposta.json()["telefone"] is None


def test_normaliza_nome_e_email(client, cenario):
    resposta = cadastrar(
        client, cenario["evento"], nome="  Carla   Souza ", email="  CARLA@Exemplo.COM "
    )

    assert resposta.status_code == 201
    assert resposta.json()["nome"] == "Carla Souza"
    assert resposta.json()["email"] == "carla@exemplo.com"


def test_associa_a_uma_sessao_do_evento(client, cenario):
    resposta = cadastrar(client, cenario["evento"], sessao_id=cenario["sessao"]["id"])

    assert resposta.status_code == 201
    assert resposta.json()["sessao_id"] == cenario["sessao"]["id"]
    assert resposta.json()["sessao_titulo"] == cenario["sessao"]["titulo"]


def test_sessao_de_outro_evento_e_recusada(client, cenario):
    outro = criar_evento(client, nome="Hackathon")
    sessao_outro = criar_sessao(client, outro, cenario["espaco"])

    resposta = cadastrar(client, cenario["evento"], sessao_id=sessao_outro["id"])

    assert resposta.status_code == 404
    assert "Sessão não encontrada" in resposta.json()["detail"]


def test_evento_inexistente_retorna_404(client):
    resposta = client.post(
        "/participantes-presenciais",
        json={"evento_id": 999, "nome": "Carla Souza", "email": "carla@exemplo.com"},
    )
    assert resposta.status_code == 404


def test_evento_cancelado_nao_aceita_cadastro(client, cenario):
    client.put(f"/eventos/{cenario['evento']['id']}", json={"status": "cancelado"})

    resposta = cadastrar(client, cenario["evento"])

    assert resposta.status_code == 409
    assert "cancelado" in resposta.json()["detail"]


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("nome", ""),
        ("nome", " "),
        ("nome", "A"),
        ("email", "sem-arroba"),
        ("email", "a@b"),
        ("documento", "12"),
        ("documento", "..."),
        ("telefone", "123"),
    ],
)
def test_dados_invalidos_retornam_422(client, cenario, campo, valor):
    corpo = {"evento_id": cenario["evento"]["id"], "nome": "Carla Souza", "email": "carla@exemplo.com"}
    corpo[campo] = valor

    assert client.post("/participantes-presenciais", json=corpo).status_code == 422


def test_campos_obrigatorios(client, cenario):
    assert client.post("/participantes-presenciais", json={"evento_id": cenario["evento"]["id"]}).status_code == 422
    assert client.post("/participantes-presenciais", json={"nome": "Carla Souza", "email": "c@d.com"}).status_code == 422


# ---------------------------------------------------------------------------
# Duplicidade
# ---------------------------------------------------------------------------
def test_nao_cadastra_mesmo_email_duas_vezes(client, cenario):
    cadastrar(client, cenario["evento"])

    repetido = cadastrar(client, cenario["evento"], nome="Outra Pessoa", email="CARLA@exemplo.com")

    assert repetido.status_code == 409
    assert "já cadastrado" in repetido.json()["detail"]
    assert lista(client, cenario["evento"])["total"] == 1


def test_nao_cadastra_mesmo_documento_com_outro_email(client, cenario):
    cadastrar(client, cenario["evento"], documento="123.456.789-00")

    repetido = cadastrar(
        client, cenario["evento"], nome="Outra Pessoa", email="outra@exemplo.com",
        documento="12345678900",
    )

    assert repetido.status_code == 409
    assert lista(client, cenario["evento"])["total"] == 1


def test_mesma_pessoa_pode_ser_cadastrada_em_eventos_diferentes(client, cenario):
    outro = criar_evento(client, nome="Hackathon")
    assert cadastrar(client, cenario["evento"], documento="123456").status_code == 201

    resposta = cadastrar(client, outro, documento="123456")

    assert resposta.status_code == 201
    assert lista(client, cenario["evento"])["total"] == 1
    assert lista(client, outro)["total"] == 1


def test_inscrito_confirmado_nao_vira_presencial(client, anonimo, criar_participante, cenario):
    headers, usuario = criar_participante("Ana")
    inscricao = anonimo.post(f"/sessoes/{cenario['sessao']['id']}/inscricao", headers=headers)
    assert inscricao.status_code == 201

    resposta = cadastrar(client, cenario["evento"], nome="Ana", email=usuario["email"])

    assert resposta.status_code == 409
    assert "inscrição confirmada" in resposta.json()["detail"]
    assert lista(client, cenario["evento"])["total"] == 0


def test_inscricao_cancelada_permite_cadastro_presencial(client, anonimo, criar_participante, cenario):
    headers, usuario = criar_participante("Ana")
    anonimo.post(f"/sessoes/{cenario['sessao']['id']}/inscricao", headers=headers)
    anonimo.delete(f"/sessoes/{cenario['sessao']['id']}/inscricao", headers=headers)

    resposta = cadastrar(client, cenario["evento"], nome="Ana", email=usuario["email"])

    assert resposta.status_code == 201


# ---------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------
def test_lista_vazia(client, cenario):
    dados = lista(client, cenario["evento"])

    assert dados == {
        "evento_id": cenario["evento"]["id"],
        "evento_nome": "Semana da FCI",
        "total": 0,
        "itens": [],
    }


def test_lista_mostra_os_participantes_do_evento(client, cenario):
    cadastrar(client, cenario["evento"], nome="Carla Souza", email="carla@exemplo.com")
    cadastrar(client, cenario["evento"], nome="Davi Lima", email="davi@exemplo.com")

    dados = lista(client, cenario["evento"])

    assert dados["total"] == 2
    assert {i["nome"] for i in dados["itens"]} == {"Carla Souza", "Davi Lima"}
    assert all(i["tipo"] == "nao_inscrito" for i in dados["itens"])


def test_lista_separa_eventos(client, cenario):
    outro = criar_evento(client, nome="Hackathon")
    cadastrar(client, cenario["evento"], nome="Carla Souza", email="carla@exemplo.com")
    cadastrar(client, outro, nome="Davi Lima", email="davi@exemplo.com")

    assert [i["nome"] for i in lista(client, cenario["evento"])["itens"]] == ["Carla Souza"]
    assert [i["nome"] for i in lista(client, outro)["itens"]] == ["Davi Lima"]


def test_filtro_por_sessao(client, cenario):
    outra_sessao = criar_sessao(client, cenario["evento"], cenario["espaco"])
    cadastrar(client, cenario["evento"], nome="Carla Souza", email="carla@exemplo.com",
              sessao_id=cenario["sessao"]["id"])
    cadastrar(client, cenario["evento"], nome="Davi Lima", email="davi@exemplo.com",
              sessao_id=outra_sessao["id"])

    dados = lista(client, cenario["evento"], sessao_id=cenario["sessao"]["id"])

    assert [i["nome"] for i in dados["itens"]] == ["Carla Souza"]


def test_filtro_por_sessao_de_outro_evento_retorna_404(client, cenario):
    outro = criar_evento(client, nome="Hackathon")
    sessao_outro = criar_sessao(client, outro, cenario["espaco"])

    resposta = client.get(
        f"/eventos/{cenario['evento']['id']}/participantes-presenciais",
        params={"sessao_id": sessao_outro["id"]},
    )

    assert resposta.status_code == 404


def test_busca_por_nome_email_e_documento(client, cenario):
    cadastrar(client, cenario["evento"], nome="Carla Souza", email="carla@exemplo.com",
              documento="123.456.789-00")
    cadastrar(client, cenario["evento"], nome="Davi Lima", email="davi@exemplo.com")

    assert [i["nome"] for i in lista(client, cenario["evento"], busca="carla")["itens"]] == ["Carla Souza"]
    assert [i["nome"] for i in lista(client, cenario["evento"], busca="DAVI@")["itens"]] == ["Davi Lima"]
    assert [i["nome"] for i in lista(client, cenario["evento"], busca="123.456")["itens"]] == ["Carla Souza"]
    assert lista(client, cenario["evento"], busca="ninguem")["total"] == 0


def test_evento_inexistente_na_consulta_retorna_404(client):
    assert client.get("/eventos/999/participantes-presenciais").status_code == 404


# ---------------------------------------------------------------------------
# Inscritos e não inscritos são identificados separadamente
# ---------------------------------------------------------------------------
def test_presenciais_nao_aparecem_na_lista_de_inscritos(client, anonimo, criar_participante, cenario):
    headers, _ = criar_participante("Ana")
    anonimo.post(f"/sessoes/{cenario['sessao']['id']}/inscricao", headers=headers)
    cadastrar(client, cenario["evento"], nome="Carla Souza", email="carla@exemplo.com")

    presencas = client.get(f"/eventos/{cenario['evento']['id']}/presencas").json()
    presenciais = lista(client, cenario["evento"])

    assert [i["usuario"]["nome"] for i in presencas["itens"]] == ["Ana"]
    assert presencas["resumo"]["total_inscritos"] == 1
    assert [i["nome"] for i in presenciais["itens"]] == ["Carla Souza"]


def test_presencial_nao_cria_usuario_nem_inscricao(client, anonimo, cenario):
    cadastrar(client, cenario["evento"], email="carla@exemplo.com")

    login = anonimo.post("/auth/login", json={"email": "carla@exemplo.com", "senha": "qualquer1"})
    inscricoes = client.get(f"/eventos/{cenario['evento']['id']}/inscricoes").json()

    assert login.status_code == 401
    assert inscricoes == []


# ---------------------------------------------------------------------------
# Permissões
# ---------------------------------------------------------------------------
def test_so_organizador_cadastra_e_consulta(anonimo, criar_participante, cenario):
    aluno, _ = criar_participante("Ana")
    corpo = {"evento_id": cenario["evento"]["id"], "nome": "Carla Souza", "email": "carla@exemplo.com"}
    url_lista = f"/eventos/{cenario['evento']['id']}/participantes-presenciais"

    assert anonimo.post("/participantes-presenciais", json=corpo).status_code == 401
    assert anonimo.get(url_lista).status_code == 401
    assert anonimo.post("/participantes-presenciais", json=corpo, headers=aluno).status_code == 403
    assert anonimo.get(url_lista, headers=aluno).status_code == 403


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------
def test_frontend_tem_tela_de_participantes_presenciais():
    html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    for anchor in ("presenciaisView", "walkinForm", "walkinFilters", "walkinResults"):
        assert f'id="{anchor}"' in html
    assert 'data-view="presenciais"' in html
    assert "/static/presenciais.js" in html


def test_frontend_usa_rotas_de_participantes_presenciais():
    js = (ROOT / "frontend/presenciais.js").read_text(encoding="utf-8")
    for trecho in ("/participantes-presenciais", "/eventos/", "method: 'POST'", "Não inscrito"):
        assert trecho in js
