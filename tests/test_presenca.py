"""Testes da Sprint 4: registro, consulta e correção de presença."""

import itertools
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import crud_presencas
from app.tempo import agora

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------
_proximo_dia = itertools.count(1)


def _iso(momento):
    return momento.replace(microsecond=0).isoformat()


def criar_espaco(client, nome="Auditorio Principal", capacidade=120):
    resposta = client.post(
        "/espacos", json={"nome": nome, "tipo": "auditorio", "capacidade": capacidade}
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


def criar_sessao(client, evento, espaco, *, capacidade=None, titulo=None):
    """Sessão no futuro; cada chamada usa um dia novo (sem conflito de horário)."""
    dias = next(_proximo_dia)
    inicio = (agora() + timedelta(days=dias)).replace(
        hour=9, minute=0, second=0, microsecond=0
    )
    payload = {
        "evento_id": evento["id"],
        "espaco_id": espaco["id"],
        "titulo": titulo or f"Sessao {dias}",
        "data_hora_inicio": _iso(inicio),
        "data_hora_fim": _iso(inicio + timedelta(hours=1)),
    }
    if capacidade is not None:
        payload["capacidade_prevista"] = capacidade
    resposta = client.post("/sessoes", json=payload)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def inscrever(anonimo, headers, sessao):
    resposta = anonimo.post(f"/sessoes/{sessao['id']}/inscricao", headers=headers)
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def abrir_chamada(monkeypatch, sessao, minutos_depois_do_inicio=5):
    """Simula que "agora" é alguns minutos depois do início da sessão."""
    inicio = datetime.fromisoformat(sessao["data_hora_inicio"])
    momento = inicio + timedelta(minutes=minutos_depois_do_inicio)
    monkeypatch.setattr(crud_presencas, "agora", lambda: momento)


def registrar(client, sessao, *registros):
    """registros: pares (inscricao_id, presente)."""
    return client.post(
        f"/sessoes/{sessao['id']}/presencas",
        json={"registros": [{"inscricao_id": i, "presente": p} for i, p in registros]},
    )


def lista(client, evento, **params):
    resposta = client.get(f"/eventos/{evento['id']}/presencas", params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


@pytest.fixture()
def cenario(client, anonimo, criar_participante):
    """Um evento, uma sessão e dois participantes confirmados (Ana e Bia)."""
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento, espaco)
    ana_headers, _ = criar_participante("Ana")
    bia_headers, _ = criar_participante("Bia")
    ana = inscrever(anonimo, ana_headers, sessao)
    bia = inscrever(anonimo, bia_headers, sessao)
    return {"espaco": espaco, "evento": evento, "sessao": sessao, "ana": ana, "bia": bia}


# ---------------------------------------------------------------------------
# Consulta da lista de inscritos por evento
# ---------------------------------------------------------------------------
def test_lista_mostra_inscritos_confirmados_como_pendentes(client, cenario):
    dados = lista(client, cenario["evento"])

    assert dados["evento_id"] == cenario["evento"]["id"]
    assert dados["resumo"] == {
        "total_inscritos": 2, "presentes": 0, "ausentes": 0, "pendentes": 2
    }
    assert [i["usuario"]["nome"] for i in dados["itens"]] == ["Ana", "Bia"]
    assert all(i["situacao"] == "pendente" and i["presenca"] is None for i in dados["itens"])


def test_lista_nao_inclui_fila_de_espera_nem_canceladas(
    client, anonimo, criar_participante
):
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento, espaco, capacidade=1)
    ana, _ = criar_participante("Ana")
    bia, _ = criar_participante("Bia")
    caio, _ = criar_participante("Caio")
    inscrever(anonimo, ana, sessao)  # confirmada
    inscrever(anonimo, bia, sessao)  # fila de espera
    inscrever(anonimo, caio, sessao)  # fila de espera
    anonimo.delete(f"/sessoes/{sessao['id']}/inscricao", headers=caio)  # cancelada

    dados = lista(client, evento)

    assert [i["usuario"]["nome"] for i in dados["itens"]] == ["Ana"]
    assert dados["resumo"]["total_inscritos"] == 1


def test_evento_inexistente_retorna_404(client):
    assert client.get("/eventos/999/presencas").status_code == 404


# ---------------------------------------------------------------------------
# Confirmação (registro) de presença
# ---------------------------------------------------------------------------
def test_registrar_presenca_individual(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])

    resposta = registrar(client, cenario["sessao"], (cenario["ana"]["id"], True))

    assert resposta.status_code == 201, resposta.text
    item = resposta.json()[0]
    assert item["situacao"] == "presente"
    assert item["presenca"]["registrada_por_id"] is not None
    assert item["sessao"]["evento_id"] == cenario["evento"]["id"]

    dados = lista(client, cenario["evento"])
    assert dados["resumo"] == {
        "total_inscritos": 2, "presentes": 1, "ausentes": 0, "pendentes": 1
    }


def test_registrar_em_lote_presentes_e_ausentes(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])

    resposta = registrar(
        client,
        cenario["sessao"],
        (cenario["ana"]["id"], True),
        (cenario["bia"]["id"], False),
    )

    assert resposta.status_code == 201, resposta.text
    situacoes = {i["usuario"]["nome"]: i["situacao"] for i in lista(client, cenario["evento"])["itens"]}
    assert situacoes == {"Ana": "presente", "Bia": "ausente"}


def test_nao_registra_antes_da_abertura_da_chamada(client, cenario):
    # Sem simular o horário: a sessão é amanhã, a chamada ainda não abriu.
    resposta = registrar(client, cenario["sessao"], (cenario["ana"]["id"], True))

    assert resposta.status_code == 409
    assert "abre em" in resposta.json()["detail"]


def test_chamada_abre_minutos_antes_do_inicio(client, cenario, monkeypatch):
    antes = crud_presencas.ANTECEDENCIA_MINUTOS
    abrir_chamada(monkeypatch, cenario["sessao"], minutos_depois_do_inicio=-(antes - 1))
    assert registrar(client, cenario["sessao"], (cenario["ana"]["id"], True)).status_code == 201

    abrir_chamada(monkeypatch, cenario["sessao"], minutos_depois_do_inicio=-(antes + 1))
    assert registrar(client, cenario["sessao"], (cenario["bia"]["id"], True)).status_code == 409


def test_nao_registra_a_mesma_presenca_duas_vezes(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])
    registrar(client, cenario["sessao"], (cenario["ana"]["id"], True))

    repetido = registrar(client, cenario["sessao"], (cenario["ana"]["id"], False))

    assert repetido.status_code == 409
    assert "correção" in repetido.json()["detail"]


def test_lote_e_tudo_ou_nada(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])
    registrar(client, cenario["sessao"], (cenario["ana"]["id"], True))

    # Bia é nova, mas Ana já foi registrada: nada deve ser salvo.
    resposta = registrar(
        client,
        cenario["sessao"],
        (cenario["bia"]["id"], True),
        (cenario["ana"]["id"], True),
    )

    assert resposta.status_code == 409
    assert lista(client, cenario["evento"])["resumo"]["pendentes"] == 1


def test_lote_com_inscricao_repetida_e_recusado(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])

    resposta = registrar(
        client,
        cenario["sessao"],
        (cenario["ana"]["id"], True),
        (cenario["ana"]["id"], False),
    )

    assert resposta.status_code == 409


def test_lote_vazio_e_invalido(client, cenario):
    resposta = client.post(
        f"/sessoes/{cenario['sessao']['id']}/presencas", json={"registros": []}
    )
    assert resposta.status_code == 422


def test_so_inscricao_confirmada_recebe_presenca(
    client, anonimo, criar_participante, monkeypatch
):
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento, espaco, capacidade=1)
    ana, _ = criar_participante("Ana")
    bia, _ = criar_participante("Bia")
    inscrever(anonimo, ana, sessao)
    fila = inscrever(anonimo, bia, sessao)
    assert fila["status"] == "lista_espera"
    abrir_chamada(monkeypatch, sessao)

    resposta = registrar(client, sessao, (fila["id"], True))

    assert resposta.status_code == 409
    assert "confirmadas" in resposta.json()["detail"]


def test_evento_cancelado_nao_aceita_presenca(client, cenario, monkeypatch):
    client.put(f"/eventos/{cenario['evento']['id']}", json={"status": "cancelado"})
    abrir_chamada(monkeypatch, cenario["sessao"])

    resposta = registrar(client, cenario["sessao"], (cenario["ana"]["id"], True))

    assert resposta.status_code == 409


def test_sessao_inexistente_retorna_404(client):
    resposta = client.post(
        "/sessoes/999/presencas", json={"registros": [{"inscricao_id": 1, "presente": True}]}
    )
    assert resposta.status_code == 404


# ---------------------------------------------------------------------------
# Vínculo correto com sessões e eventos
# ---------------------------------------------------------------------------
def test_inscricao_de_outra_sessao_nao_e_aceita(
    client, anonimo, criar_participante, monkeypatch
):
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao_a = criar_sessao(client, evento, espaco, titulo="Sessao A")
    sessao_b = criar_sessao(client, evento, espaco, titulo="Sessao B")
    ana, _ = criar_participante("Ana")
    inscricao_a = inscrever(anonimo, ana, sessao_a)
    abrir_chamada(monkeypatch, sessao_b)

    # Tenta registrar na sessão B uma inscrição que é da sessão A.
    resposta = registrar(client, sessao_b, (inscricao_a["id"], True))

    assert resposta.status_code == 404
    assert "não pertence" in resposta.json()["detail"]


def test_presencas_ficam_no_evento_correto(
    client, anonimo, criar_participante, monkeypatch
):
    espaco = criar_espaco(client)
    evento_1 = criar_evento(client, nome="Semana da FCI")
    evento_2 = criar_evento(client, nome="Hackathon")
    sessao_1 = criar_sessao(client, evento_1, espaco)
    sessao_2 = criar_sessao(client, evento_2, espaco)
    ana, _ = criar_participante("Ana")
    inscricao_1 = inscrever(anonimo, ana, sessao_1)
    inscrever(anonimo, ana, sessao_2)
    abrir_chamada(monkeypatch, sessao_1)
    registrar(client, sessao_1, (inscricao_1["id"], True))

    lista_1 = lista(client, evento_1)
    lista_2 = lista(client, evento_2)

    assert lista_1["resumo"]["presentes"] == 1
    assert lista_2["resumo"] == {
        "total_inscritos": 1, "presentes": 0, "ausentes": 0, "pendentes": 1
    }
    assert all(i["sessao"]["evento_id"] == evento_1["id"] for i in lista_1["itens"])
    assert all(i["sessao"]["evento_id"] == evento_2["id"] for i in lista_2["itens"])


def test_filtro_por_sessao_de_outro_evento_retorna_404(client):
    espaco = criar_espaco(client)
    evento_1 = criar_evento(client, nome="Semana da FCI")
    evento_2 = criar_evento(client, nome="Hackathon")
    sessao_2 = criar_sessao(client, evento_2, espaco)

    resposta = client.get(
        f"/eventos/{evento_1['id']}/presencas", params={"sessao_id": sessao_2["id"]}
    )

    assert resposta.status_code == 404


def test_filtros_por_sessao_e_situacao(client, anonimo, criar_participante, monkeypatch):
    espaco = criar_espaco(client)
    evento = criar_evento(client)
    sessao_a = criar_sessao(client, evento, espaco, titulo="Sessao A")
    sessao_b = criar_sessao(client, evento, espaco, titulo="Sessao B")
    ana, _ = criar_participante("Ana")
    bia, _ = criar_participante("Bia")
    ana_a = inscrever(anonimo, ana, sessao_a)
    bia_a = inscrever(anonimo, bia, sessao_a)
    inscrever(anonimo, ana, sessao_b)
    abrir_chamada(monkeypatch, sessao_a)
    registrar(client, sessao_a, (ana_a["id"], True), (bia_a["id"], False))

    so_a = lista(client, evento, sessao_id=sessao_a["id"])
    presentes = lista(client, evento, situacao="presente")
    pendentes = lista(client, evento, situacao="pendente")

    assert so_a["resumo"]["total_inscritos"] == 2
    assert [i["usuario"]["nome"] for i in presentes["itens"]] == ["Ana"]
    assert [i["sessao"]["titulo"] for i in pendentes["itens"]] == ["Sessao B"]
    # O resumo não muda com o filtro de situação.
    assert presentes["resumo"] == pendentes["resumo"]


# ---------------------------------------------------------------------------
# Atualização e correção
# ---------------------------------------------------------------------------
def test_corrigir_presenca(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])
    criado = registrar(client, cenario["sessao"], (cenario["ana"]["id"], False)).json()[0]
    presenca_id = criado["presenca"]["id"]

    resposta = client.put(
        f"/presencas/{presenca_id}",
        json={
            "presente": True,
            "observacao": "Chegou 20 minutos atrasada",
            "motivo": "Assinou a lista em papel",
        },
    )

    assert resposta.status_code == 200, resposta.text
    corrigido = resposta.json()
    assert corrigido["situacao"] == "presente"
    assert corrigido["presenca"]["id"] == presenca_id  # mesmo registro, não um novo
    assert corrigido["presenca"]["motivo_correcao"] == "Assinou a lista em papel"
    assert corrigido["presenca"]["observacao"] == "Chegou 20 minutos atrasada"
    assert corrigido["presenca"]["atualizada_em"] is not None
    assert corrigido["presenca"]["atualizada_por_id"] is not None
    assert lista(client, cenario["evento"])["resumo"]["presentes"] == 1


def test_correcao_exige_motivo(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])
    criado = registrar(client, cenario["sessao"], (cenario["ana"]["id"], True)).json()[0]
    url = f"/presencas/{criado['presenca']['id']}"

    assert client.put(url, json={"presente": False}).status_code == 422
    assert client.put(url, json={"presente": False, "motivo": "   "}).status_code == 422


def test_corrigir_presenca_inexistente_retorna_404(client):
    resposta = client.put(
        "/presencas/999", json={"presente": True, "motivo": "teste de correção"}
    )
    assert resposta.status_code == 404


def test_nao_corrige_presenca_de_inscricao_cancelada(client, cenario, monkeypatch):
    abrir_chamada(monkeypatch, cenario["sessao"])
    criado = registrar(client, cenario["sessao"], (cenario["ana"]["id"], False)).json()[0]
    assert client.delete(f"/inscricoes/{cenario['ana']['id']}").status_code == 200

    resposta = client.put(
        f"/presencas/{criado['presenca']['id']}",
        json={"presente": False, "motivo": "teste de correção"},
    )

    assert resposta.status_code == 409


# ---------------------------------------------------------------------------
# Permissões
# ---------------------------------------------------------------------------
def test_apenas_organizador_gerencia_presenca(anonimo, client, cenario, criar_participante):
    aluno, _ = criar_participante("Caio")
    evento_url = f"/eventos/{cenario['evento']['id']}/presencas"
    sessao_url = f"/sessoes/{cenario['sessao']['id']}/presencas"
    corpo = {"registros": [{"inscricao_id": cenario["ana"]["id"], "presente": True}]}
    correcao = {"presente": True, "motivo": "teste de correção"}

    assert anonimo.get(evento_url).status_code == 401
    assert anonimo.post(sessao_url, json=corpo).status_code == 401
    assert anonimo.put("/presencas/1", json=correcao).status_code == 401
    assert anonimo.get(evento_url, headers=aluno).status_code == 403
    assert anonimo.post(sessao_url, json=corpo, headers=aluno).status_code == 403
    assert anonimo.put("/presencas/1", json=correcao, headers=aluno).status_code == 403


def _login_voluntario(anonimo, nome="Vera"):
    email = f"{nome.lower()}.voluntaria@mackenzista.com.br"
    registro = anonimo.post(
        "/auth/registro",
        json={"nome": nome, "email": email, "senha": "senha123", "perfil": "voluntario"},
    )
    assert registro.status_code == 201, registro.text
    assert registro.json()["papel"] == "voluntario"
    login = anonimo.post("/auth/login", json={"email": email, "senha": "senha123"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_voluntario_faz_controle_de_presenca(anonimo, cenario, monkeypatch):
    voluntario = _login_voluntario(anonimo)
    abrir_chamada(monkeypatch, cenario["sessao"])
    evento_url = f"/eventos/{cenario['evento']['id']}/presencas"
    sessao_url = f"/sessoes/{cenario['sessao']['id']}/presencas"

    assert anonimo.get(evento_url, headers=voluntario).status_code == 200

    corpo = {"registros": [{"inscricao_id": cenario["ana"]["id"], "presente": True}]}
    registro = anonimo.post(sessao_url, json=corpo, headers=voluntario)
    assert registro.status_code == 201, registro.text
    presenca_id = registro.json()[0]["presenca"]["id"]

    correcao = anonimo.put(
        f"/presencas/{presenca_id}",
        json={"presente": False, "motivo": "chegou depois do encerramento"},
        headers=voluntario,
    )
    assert correcao.status_code == 200, correcao.text
    assert correcao.json()["situacao"] == "ausente"


def test_voluntario_continua_sem_acesso_ao_restante_da_coordenacao(anonimo):
    voluntario = _login_voluntario(anonimo, "Vitor")
    resposta = anonimo.post(
        "/espacos",
        json={"nome": "Sala X", "tipo": "auditorio", "capacidade": 10},
        headers=voluntario,
    )
    assert resposta.status_code == 403


def test_frontend_libera_tela_de_presenca_para_voluntarios():
    html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    assert 'class="nav-item attendance-staff" data-view="presenca"' in html
    assert 'class="view attendance-staff" id="presencaView"' in html
    js = (ROOT / "frontend/sprint3.js").read_text(encoding="utf-8")
    assert "canControlAttendance" in js and "'voluntario'" in js


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------
def test_frontend_tem_tela_de_presenca():
    html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    for anchor in ("presencaView", "attendanceFilters", "attendanceResults", "presencaDialog"):
        assert f'id="{anchor}"' in html
    assert 'data-view="presenca"' in html
    assert "/static/presenca.js" in html


def test_frontend_usa_rotas_de_presenca():
    js = (ROOT / "frontend/presenca.js").read_text(encoding="utf-8")
    for trecho in ("/presencas", "/eventos/", "/sessoes/", "method: 'PUT'", "method: 'POST'"):
        assert trecho in js
