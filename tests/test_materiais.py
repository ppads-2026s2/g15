"""Materiais dos eventos: envio, armazenamento, controle de formato/tamanho,
organização por evento e publicação para os participantes."""

import io
import zipfile

import pytest

from app import storage

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64


def zip_bytes(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, conteudo in arquivos.items():
            z.writestr(nome, conteudo)
    return buf.getvalue()


DOCX = zip_bytes({"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w/>"})
PPTX = zip_bytes({"[Content_Types].xml": b"<Types/>", "ppt/presentation.xml": b"<p/>"})
ODT = zip_bytes({"mimetype": b"application/vnd.oasis.opendocument.text"})


@pytest.fixture(autouse=True)
def pasta_de_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    return tmp_path / "uploads"


def criar_evento(client, nome="Semana da FCI"):
    r = client.post(
        "/eventos",
        json={"nome": nome, "data_inicio": "2026-10-01", "data_fim": "2026-10-03"},
    )
    assert r.status_code == 201
    return r.json()["id"]


def criar_sessao(client, evento_id):
    espaco = client.post(
        "/espacos", json={"nome": f"Sala {evento_id}", "tipo": "sala", "capacidade": 30}
    ).json()["id"]
    r = client.post(
        "/sessoes",
        json={
            "evento_id": evento_id,
            "espaco_id": espaco,
            "titulo": "Palestra de abertura",
            "data_hora_inicio": "2026-10-01T10:00:00",
            "data_hora_fim": "2026-10-01T11:00:00",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def enviar(client, evento_id, nome="foto.png", conteudo=PNG, titulo="Material", **extra):
    return client.post(
        f"/eventos/{evento_id}/materiais",
        data={"titulo": titulo, **{k: str(v) for k, v in extra.items()}},
        files={"arquivo": (nome, conteudo, "application/octet-stream")},
    )


def arquivos_em_disco(pasta):
    return [p for p in pasta.rglob("*") if p.is_file()]


# --------------------------------------------------------------------------
# Envio e armazenamento
# --------------------------------------------------------------------------
def test_envio_cria_rascunho_e_grava_no_disco_por_evento(client, pasta_de_uploads):
    evento = criar_evento(client)
    r = enviar(client, evento, titulo="Foto da abertura", descricao="Plateia")

    assert r.status_code == 201, r.text
    m = r.json()
    assert m["evento_id"] == evento
    assert m["evento_nome"] == "Semana da FCI"
    assert m["titulo"] == "Foto da abertura"
    assert m["descricao"] == "Plateia"
    assert m["categoria"] == "foto"
    assert m["nome_original"] == "foto.png"
    assert m["tipo_mime"] == "image/png"
    assert m["tamanho_bytes"] == len(PNG)
    assert m["publicado"] is False and m["publicado_em"] is None

    arquivos = arquivos_em_disco(pasta_de_uploads)
    assert len(arquivos) == 1
    assert arquivos[0].parent == pasta_de_uploads / "eventos" / str(evento)
    assert arquivos[0].read_bytes() == PNG
    assert arquivos[0].name != "foto.png"  # nome gerado pelo servidor


def test_envio_ja_publicado(client):
    evento = criar_evento(client)
    m = enviar(client, evento, publicar="true").json()
    assert m["publicado"] is True and m["publicado_em"] is not None


@pytest.mark.parametrize(
    "nome,conteudo,categoria,mime",
    [
        ("a.jpg", JPG, "foto", "image/jpeg"),
        ("a.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 ", "foto", "image/webp"),
        ("a.gif", b"GIF89a" + b"\x00" * 10, "foto", "image/gif"),
        ("slides.pptx", PPTX, "slide", None),
        ("slides.ppt", OLE, "slide", "application/vnd.ms-powerpoint"),
        ("ata.pdf", PDF, "documento", "application/pdf"),
        ("ata.docx", DOCX, "documento", None),
        ("ata.doc", OLE, "documento", "application/msword"),
        ("ata.odt", ODT, "documento", None),
        ("notas.txt", "olá, mundo".encode(), "documento", "text/plain"),
        ("lista.csv", b"nome;email\nAna;a@a.com\n", "documento", "text/csv"),
    ],
)
def test_formatos_aceitos(client, nome, conteudo, categoria, mime):
    evento = criar_evento(client)
    r = enviar(client, evento, nome=nome, conteudo=conteudo)
    assert r.status_code == 201, r.text
    assert r.json()["categoria"] == categoria
    if mime:
        assert r.json()["tipo_mime"] == mime


def test_nome_malicioso_nao_escapa_da_pasta(client, pasta_de_uploads):
    evento = criar_evento(client)
    r = enviar(client, evento, nome="../../../etc/passwd.png")
    assert r.status_code == 201
    assert r.json()["nome_original"] == "passwd.png"
    for arquivo in arquivos_em_disco(pasta_de_uploads):
        assert pasta_de_uploads in arquivo.parents


def test_mesmo_arquivo_duas_vezes_nao_colide(client, pasta_de_uploads):
    evento = criar_evento(client)
    assert enviar(client, evento).status_code == 201
    assert enviar(client, evento).status_code == 201
    assert len(arquivos_em_disco(pasta_de_uploads)) == 2


def test_evento_inexistente(client):
    assert enviar(client, 9999).status_code == 404


def test_titulo_obrigatorio(client):
    evento = criar_evento(client)
    assert enviar(client, evento, titulo="   ").status_code == 422
    r = client.post(
        f"/eventos/{evento}/materiais", files={"arquivo": ("a.png", PNG)}
    )
    assert r.status_code == 422


# --------------------------------------------------------------------------
# Controle de formato e tamanho
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "nome", ["virus.exe", "pagina.html", "imagem.svg", "script.js", "arquivo", "x.zip"]
)
def test_formato_nao_permitido(client, pasta_de_uploads, nome):
    evento = criar_evento(client)
    r = enviar(client, evento, nome=nome, conteudo=b"conteudo qualquer")
    assert r.status_code == 415
    assert "Formato não permitido" in r.json()["detail"]
    assert arquivos_em_disco(pasta_de_uploads) == []


@pytest.mark.parametrize(
    "nome,conteudo",
    [
        ("falso.pdf", b"MZ\x90\x00 isto e um executavel"),
        ("falso.png", PDF),
        ("falso.jpg", PNG),
        ("falso.docx", b"nao sou um zip"),
        ("falso.pptx", DOCX),  # zip válido, mas de outro tipo
        ("falso.odt", DOCX),
        ("falso.doc", PDF),
        ("falso.txt", b"abc\x00def"),
    ],
)
def test_conteudo_precisa_bater_com_a_extensao(client, pasta_de_uploads, nome, conteudo):
    evento = criar_evento(client)
    r = enviar(client, evento, nome=nome, conteudo=conteudo)
    assert r.status_code == 422
    assert "não corresponde" in r.json()["detail"]
    assert arquivos_em_disco(pasta_de_uploads) == []


def test_arquivo_vazio(client, pasta_de_uploads):
    evento = criar_evento(client)
    r = enviar(client, evento, conteudo=b"")
    assert r.status_code == 422
    assert "vazio" in r.json()["detail"]
    assert arquivos_em_disco(pasta_de_uploads) == []


def test_limite_de_tamanho_por_categoria(client, pasta_de_uploads, monkeypatch):
    monkeypatch.setitem(storage.REGRAS["foto"], "max_bytes", 100)
    evento = criar_evento(client)

    grande = enviar(client, evento, conteudo=PNG + b"\x00" * 100)
    assert grande.status_code == 413
    assert "limite" in grande.json()["detail"]
    assert arquivos_em_disco(pasta_de_uploads) == []  # nem temporário sobra

    assert enviar(client, evento, conteudo=PNG[:50]).status_code == 201
    # o limite das fotos não afeta documentos
    assert enviar(client, evento, nome="a.pdf", conteudo=PDF).status_code == 201


def test_limite_exato_e_aceito(client, monkeypatch):
    monkeypatch.setitem(storage.REGRAS["foto"], "max_bytes", len(PNG))
    evento = criar_evento(client)
    assert enviar(client, evento, conteudo=PNG).status_code == 201
    assert enviar(client, evento, conteudo=PNG + b"\x00").status_code == 413


def test_envio_gigante_e_barrado_antes_de_processar(client, monkeypatch):
    for regra in storage.REGRAS.values():
        monkeypatch.setitem(regra, "max_bytes", 100)
    evento = criar_evento(client)
    r = enviar(client, evento, conteudo=PNG + b"\x00" * (1024 * 1024 + 4096))
    assert r.status_code == 413


def test_categoria_explicita(client):
    evento = criar_evento(client)
    assert enviar(client, evento, nome="a.pdf", conteudo=PDF).json()["categoria"] == "documento"
    r = enviar(client, evento, nome="a.pdf", conteudo=PDF, categoria="slide")
    assert r.status_code == 201 and r.json()["categoria"] == "slide"
    assert enviar(client, evento, nome="a.pdf", conteudo=PDF, categoria="foto").status_code == 415
    assert enviar(client, evento, nome="a.png", categoria="slide").status_code == 415
    assert enviar(client, evento, categoria="video").status_code == 422


def test_regras_publicas(client, anonimo, criar_participante):
    assert anonimo.get("/materiais/regras").status_code == 401
    headers, _ = criar_participante()
    r = anonimo.get("/materiais/regras", headers=headers)
    assert r.status_code == 200
    regras = {item["categoria"]: item for item in r.json()}
    assert set(regras) == {"foto", "slide", "documento"}
    assert "png" in regras["foto"]["extensoes"]
    assert regras["foto"]["tamanho_maximo_bytes"] > 0


# --------------------------------------------------------------------------
# Permissões
# --------------------------------------------------------------------------
def test_so_organizador_envia_edita_publica_e_exclui(client, anonimo, criar_participante):
    evento = criar_evento(client)
    material = enviar(client, evento).json()["id"]
    headers, _ = criar_participante()

    envio = {"data": {"titulo": "x"}, "files": {"arquivo": ("a.png", PNG)}}
    assert anonimo.post(f"/eventos/{evento}/materiais", **envio).status_code == 401
    assert anonimo.post(f"/eventos/{evento}/materiais", headers=headers, **envio).status_code == 403

    for metodo, rota, corpo in [
        ("patch", f"/materiais/{material}", {"json": {"titulo": "novo"}}),
        ("post", f"/materiais/{material}/publicar", {}),
        ("post", f"/materiais/{material}/despublicar", {}),
        ("delete", f"/materiais/{material}", {}),
    ]:
        assert getattr(anonimo, metodo)(rota, **corpo).status_code == 401
        assert getattr(anonimo, metodo)(rota, headers=headers, **corpo).status_code == 403
    assert client.get(f"/materiais/{material}").status_code == 200  # nada foi alterado


def test_consulta_exige_login(client, anonimo):
    evento = criar_evento(client)
    material = enviar(client, evento, publicar="true").json()["id"]
    for rota in [
        "/materiais",
        f"/eventos/{evento}/materiais",
        f"/materiais/{material}",
        f"/materiais/{material}/arquivo",
    ]:
        assert anonimo.get(rota).status_code == 401


# --------------------------------------------------------------------------
# Publicação
# --------------------------------------------------------------------------
def test_participante_so_ve_o_que_foi_publicado(client, anonimo, criar_participante):
    evento = criar_evento(client)
    material = enviar(client, evento, titulo="Slides").json()["id"]
    headers, _ = criar_participante()

    # rascunho: invisível (lista, detalhe e arquivo)
    assert anonimo.get(f"/eventos/{evento}/materiais", headers=headers).json() == []
    assert anonimo.get("/materiais", headers=headers).json() == []
    assert anonimo.get(f"/materiais/{material}", headers=headers).status_code == 404
    assert anonimo.get(f"/materiais/{material}/arquivo", headers=headers).status_code == 404
    # o organizador continua vendo
    assert len(client.get(f"/eventos/{evento}/materiais").json()) == 1
    assert client.get(f"/materiais/{material}/arquivo").status_code == 200

    # publicar
    pub = client.post(f"/materiais/{material}/publicar")
    assert pub.status_code == 200
    assert pub.json()["publicado"] is True and pub.json()["publicado_em"]
    lista = anonimo.get(f"/eventos/{evento}/materiais", headers=headers).json()
    assert [m["titulo"] for m in lista] == ["Slides"]
    assert anonimo.get(f"/materiais/{material}/arquivo", headers=headers).content == PNG

    # despublicar
    desp = client.post(f"/materiais/{material}/despublicar")
    assert desp.json()["publicado"] is False and desp.json()["publicado_em"] is None
    assert anonimo.get(f"/materiais/{material}/arquivo", headers=headers).status_code == 404


def test_publicar_e_idempotente(client):
    evento = criar_evento(client)
    material = enviar(client, evento).json()["id"]
    primeira = client.post(f"/materiais/{material}/publicar").json()
    segunda = client.post(f"/materiais/{material}/publicar").json()
    assert primeira["publicado_em"] == segunda["publicado_em"]
    assert client.post(f"/materiais/{material}/despublicar").status_code == 200
    assert client.post(f"/materiais/{material}/despublicar").status_code == 200
    assert client.post("/materiais/9999/publicar").status_code == 404


def test_participante_nao_burla_filtro_de_rascunho(client, anonimo, criar_participante):
    evento = criar_evento(client)
    enviar(client, evento)  # rascunho
    headers, _ = criar_participante()
    r = anonimo.get(f"/eventos/{evento}/materiais?publicado=false", headers=headers)
    assert r.status_code == 200 and r.json() == []


def test_organizador_filtra_por_publicacao(client):
    evento = criar_evento(client)
    enviar(client, evento, titulo="rascunho")
    enviar(client, evento, titulo="publicado", publicar="true")
    base = f"/eventos/{evento}/materiais"
    assert len(client.get(base).json()) == 2
    assert [m["titulo"] for m in client.get(base + "?publicado=true").json()] == ["publicado"]
    assert [m["titulo"] for m in client.get(base + "?publicado=false").json()] == ["rascunho"]


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------
def test_download_devolve_o_arquivo_com_cabecalhos_seguros(client):
    evento = criar_evento(client)
    foto = enviar(client, evento, nome="foto.png", conteudo=PNG).json()["id"]
    pdf = enviar(client, evento, nome="Ata final.pdf", conteudo=PDF).json()["id"]

    r = client.get(f"/materiais/{foto}/arquivo")
    assert r.status_code == 200 and r.content == PNG
    assert r.headers["content-type"] == "image/png"
    assert r.headers["content-disposition"].startswith("inline")
    assert r.headers["x-content-type-options"] == "nosniff"

    r = client.get(f"/materiais/{pdf}/arquivo")
    assert r.content == PDF
    assert r.headers["content-disposition"].startswith("attachment")
    assert "Ata%20final.pdf" in r.headers["content-disposition"]


def test_arquivo_preservado_mesmo_sem_disco_local(client, pasta_de_uploads):
    evento = criar_evento(client)
    material = enviar(client, evento).json()["id"]
    for arquivo in arquivos_em_disco(pasta_de_uploads):
        arquivo.unlink()
    resposta = client.get(f"/materiais/{material}/arquivo")
    assert resposta.status_code == 200
    assert resposta.content == PNG


# --------------------------------------------------------------------------
# Organização por evento e sessão
# --------------------------------------------------------------------------
def test_materiais_organizados_por_evento(client, pasta_de_uploads):
    a = criar_evento(client, "Evento A")
    b = criar_evento(client, "Evento B")
    enviar(client, a, titulo="A1")
    enviar(client, a, titulo="A2")
    enviar(client, b, titulo="B1")

    assert sorted(m["titulo"] for m in client.get(f"/eventos/{a}/materiais").json()) == ["A1", "A2"]
    assert [m["titulo"] for m in client.get(f"/eventos/{b}/materiais").json()] == ["B1"]
    assert len(client.get("/materiais").json()) == 3
    assert [m["evento_nome"] for m in client.get(f"/materiais?evento_id={b}").json()] == ["Evento B"]
    assert len(list((pasta_de_uploads / "eventos" / str(a)).iterdir())) == 2
    assert len(list((pasta_de_uploads / "eventos" / str(b)).iterdir())) == 1
    assert client.get("/eventos/9999/materiais").status_code == 404


def test_filtro_por_categoria_e_sessao(client):
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento)
    enviar(client, evento, nome="a.png", titulo="foto", sessao_id=sessao)
    enviar(client, evento, nome="a.pdf", conteudo=PDF, titulo="doc")
    base = f"/eventos/{evento}/materiais"
    assert [m["titulo"] for m in client.get(base + "?categoria=foto").json()] == ["foto"]
    assert [m["titulo"] for m in client.get(base + f"?sessao_id={sessao}").json()] == ["foto"]
    assert client.get(base + "?categoria=video").status_code == 422
    vinculado = client.get(base + f"?sessao_id={sessao}").json()[0]
    assert vinculado["sessao_titulo"] == "Palestra de abertura"


def test_sessao_de_outro_evento_e_recusada_sem_deixar_arquivo(client, pasta_de_uploads):
    a = criar_evento(client, "A")
    b = criar_evento(client, "B")
    sessao_de_b = criar_sessao(client, b)
    r = enviar(client, a, sessao_id=sessao_de_b)
    assert r.status_code == 422
    assert "não pertence" in r.json()["detail"]
    assert enviar(client, a, sessao_id=9999).status_code == 422
    assert arquivos_em_disco(pasta_de_uploads) == []
    assert client.get("/materiais").json() == []


# --------------------------------------------------------------------------
# Edição e exclusão
# --------------------------------------------------------------------------
def test_editar_dados_do_material(client):
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento)
    material = enviar(client, evento, titulo="Antigo", descricao="d").json()["id"]

    r = client.patch(
        f"/materiais/{material}",
        json={"titulo": "  Novo  ", "descricao": "", "sessao_id": sessao},
    )
    assert r.status_code == 200
    assert r.json()["titulo"] == "Novo"
    assert r.json()["descricao"] is None
    assert r.json()["sessao_id"] == sessao

    # campo omitido não é alterado; null desvincula a sessão
    assert client.patch(f"/materiais/{material}", json={"descricao": "x"}).json()["sessao_id"] == sessao
    assert client.patch(f"/materiais/{material}", json={"sessao_id": None}).json()["sessao_id"] is None

    assert client.patch(f"/materiais/{material}", json={"titulo": "  "}).status_code == 422
    assert client.patch(f"/materiais/{material}", json={"sessao_id": 9999}).status_code == 422
    assert client.patch("/materiais/9999", json={"titulo": "x"}).status_code == 404


def test_excluir_remove_registro_e_arquivo(client, pasta_de_uploads):
    evento = criar_evento(client)
    material = enviar(client, evento).json()["id"]
    assert len(arquivos_em_disco(pasta_de_uploads)) == 1
    assert client.delete(f"/materiais/{material}").status_code == 204
    assert arquivos_em_disco(pasta_de_uploads) == []
    assert client.get(f"/materiais/{material}").status_code == 404
    assert client.delete(f"/materiais/{material}").status_code == 404


def test_excluir_evento_remove_materiais_e_arquivos(client, pasta_de_uploads):
    evento = criar_evento(client)
    outro = criar_evento(client, "Outro")
    enviar(client, evento)
    enviar(client, evento, nome="a.pdf", conteudo=PDF)
    enviar(client, outro)
    assert client.delete(f"/eventos/{evento}").status_code == 204
    assert not (pasta_de_uploads / "eventos" / str(evento)).exists()
    restantes = client.get("/materiais").json()
    assert [m["evento_id"] for m in restantes] == [outro]
    assert len(arquivos_em_disco(pasta_de_uploads)) == 1


def test_excluir_sessao_mantem_o_material_no_evento(client):
    evento = criar_evento(client)
    sessao = criar_sessao(client, evento)
    material = enviar(client, evento, sessao_id=sessao).json()["id"]
    assert client.delete(f"/sessoes/{sessao}").status_code == 204
    m = client.get(f"/materiais/{material}").json()
    assert m["sessao_id"] is None and m["evento_id"] == evento
    assert client.get(f"/materiais/{material}/arquivo").status_code == 200


# --------------------------------------------------------------------------
# Interface
# --------------------------------------------------------------------------
def test_interface_de_materiais_integrada_ao_painel(client):
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1] / "frontend"
    html = (raiz / "index.html").read_text(encoding="utf-8")
    for ancora in ("materiaisView", "materialUploadForm", "materialDialog", 'data-view="materiais"'):
        assert ancora in html
    assert "/static/materiais.js" in html

    js = (raiz / "materiais.js").read_text(encoding="utf-8")
    for rota in ("/materiais/regras", "/eventos/", "/arquivo", "/publicar", "/despublicar"):
        assert rota in js
    assert client.get("/static/materiais.js").status_code == 200
