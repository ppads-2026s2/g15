"""Rotas de materiais dos eventos (fotos, slides e documentos).

Organizador: envia, edita, publica/despublica e exclui.
Demais usuários autenticados: veem e baixam apenas o que foi publicado.
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.responses import Response
from urllib.parse import quote
from sqlalchemy.orm import Session

from app import crud, crud_materiais, models, schemas, storage
from app.database import get_db
from app.deps import exigir_organizador, get_usuario_atual

router = APIRouter(tags=["Materiais"])


def _out(material: models.Material) -> schemas.MaterialOut:
    return schemas.MaterialOut(
        id=material.id,
        evento_id=material.evento_id,
        evento_nome=material.evento.nome,
        sessao_id=material.sessao_id,
        sessao_titulo=material.sessao.titulo if material.sessao else None,
        titulo=material.titulo,
        descricao=material.descricao,
        categoria=material.categoria,
        nome_original=material.nome_original,
        tipo_mime=material.tipo_mime,
        tamanho_bytes=material.tamanho_bytes,
        publicado=material.publicado,
        publicado_em=material.publicado_em,
        criado_em=material.criado_em,
    )


def _eh_organizador(usuario: models.Usuario) -> bool:
    return usuario.papel == models.PAPEL_ORGANIZADOR


def _material_visivel(
    db: Session, material_id: int, usuario: models.Usuario
) -> models.Material:
    """Rascunho só existe para o organizador: os demais recebem 404."""
    material = crud_materiais.obter_material(db, material_id)
    if material is None or (not material.publicado and not _eh_organizador(usuario)):
        raise HTTPException(status_code=404, detail="Material não encontrado")
    return material


def _material_ou_404(db: Session, material_id: int) -> models.Material:
    material = crud_materiais.obter_material(db, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="Material não encontrado")
    return material


def _listar(
    db: Session,
    usuario: models.Usuario,
    *,
    evento_id: int | None,
    sessao_id: int | None,
    categoria: str | None,
    publicado: bool | None,
) -> list[schemas.MaterialOut]:
    if not _eh_organizador(usuario):
        publicado = True  # participante nunca vê rascunhos
    itens = crud_materiais.listar_materiais(
        db,
        evento_id=evento_id,
        sessao_id=sessao_id,
        categoria=categoria,
        publicado=publicado,
    )
    return [_out(m) for m in itens]


# --------------------------------------------------------------------------
# Regras de formato e tamanho (a interface mostra antes do envio)
# --------------------------------------------------------------------------
@router.get("/materiais/regras", response_model=list[schemas.RegraArquivoOut])
def regras_de_envio(_: models.Usuario = Depends(get_usuario_atual)):
    """Formatos aceitos e tamanho máximo de cada categoria."""
    return storage.regras_publicas()


# --------------------------------------------------------------------------
# Envio (upload)
# --------------------------------------------------------------------------
@router.post(
    "/eventos/{evento_id}/materiais",
    response_model=schemas.MaterialOut,
    status_code=201,
)
def enviar_material(
    evento_id: int,
    arquivo: UploadFile = File(..., description="Foto, slide ou documento"),
    titulo: str = Form(..., min_length=1, max_length=150),
    descricao: str | None = Form(None),
    categoria: schemas.CategoriaMaterial | None = Form(None),
    sessao_id: int | None = Form(None),
    publicar: bool = Form(False),
    db: Session = Depends(get_db),
    organizador: models.Usuario = Depends(exigir_organizador),
):
    """
    Envia um arquivo e o vincula ao evento (e, opcionalmente, a uma sessão
    dele). O material nasce como rascunho, a menos que `publicar=true`.
    """
    evento = crud.obter_evento(db, evento_id)
    if not evento:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    titulo = titulo.strip()
    if not titulo:
        raise HTTPException(status_code=422, detail="Informe um título para o material")

    try:
        salvo = storage.salvar_upload(arquivo, evento_id, categoria)
    except storage.ArquivoInvalidoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.mensagem)

    try:
        material = crud_materiais.criar_material(
            db,
            evento,
            salvo,
            titulo=titulo,
            descricao=(descricao or "").strip() or None,
            sessao_id=sessao_id,
            publicar=publicar,
            usuario=organizador,
        )
    except crud_materiais.SessaoDeOutroEventoError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return _out(crud_materiais.obter_material(db, material.id))


# --------------------------------------------------------------------------
# Consulta
# --------------------------------------------------------------------------
@router.get("/eventos/{evento_id}/materiais", response_model=list[schemas.MaterialOut])
def listar_materiais_do_evento(
    evento_id: int,
    sessao_id: int | None = None,
    categoria: schemas.CategoriaMaterial | None = None,
    publicado: bool | None = None,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(get_usuario_atual),
):
    """Materiais do evento. O organizador vê tudo (e pode filtrar por
    `publicado`); os demais usuários veem só os publicados."""
    if not crud.obter_evento(db, evento_id):
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    return _listar(
        db,
        usuario,
        evento_id=evento_id,
        sessao_id=sessao_id,
        categoria=categoria,
        publicado=publicado,
    )


@router.get("/materiais", response_model=list[schemas.MaterialOut])
def listar_materiais(
    evento_id: int | None = None,
    sessao_id: int | None = None,
    categoria: schemas.CategoriaMaterial | None = None,
    publicado: bool | None = None,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(get_usuario_atual),
):
    """Materiais de todos os eventos, agrupáveis por `evento_id`."""
    return _listar(
        db,
        usuario,
        evento_id=evento_id,
        sessao_id=sessao_id,
        categoria=categoria,
        publicado=publicado,
    )


@router.get("/materiais/{material_id}", response_model=schemas.MaterialOut)
def obter_material(
    material_id: int,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(get_usuario_atual),
):
    return _out(_material_visivel(db, material_id, usuario))


@router.get("/materiais/{material_id}/arquivo")
def baixar_material(
    material_id: int,
    db: Session = Depends(get_db),
    usuario: models.Usuario = Depends(get_usuario_atual),
):
    """Entrega o arquivo. Imagens abrem no navegador; o resto é baixado."""
    material = _material_visivel(db, material_id, usuario)
    persistido = db.get(models.MaterialArquivo, material.id)
    if persistido:
        tipo = "inline" if material.categoria == "foto" else "attachment"
        nome = quote(material.nome_original)
        return Response(persistido.conteudo, media_type=material.tipo_mime, headers={
            "Content-Disposition": f"{tipo}; filename*=utf-8''{nome}",
            "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
    caminho = storage.caminho(material.evento_id, material.nome_armazenado)
    if not caminho.is_file():
        raise HTTPException(
            status_code=404, detail="O arquivo deste material não está mais disponível"
        )
    return FileResponse(
        caminho,
        media_type=material.tipo_mime,
        filename=material.nome_original,
        content_disposition_type=(
            "inline" if material.categoria == "foto" else "attachment"
        ),
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


# --------------------------------------------------------------------------
# Gerenciamento (organizador)
# --------------------------------------------------------------------------
@router.patch(
    "/materiais/{material_id}",
    response_model=schemas.MaterialOut,
    dependencies=[Depends(exigir_organizador)],
)
def atualizar_material(
    material_id: int, dados: schemas.MaterialUpdate, db: Session = Depends(get_db)
):
    material = _material_ou_404(db, material_id)
    try:
        return _out(crud_materiais.atualizar_material(db, material, dados))
    except crud_materiais.SessaoDeOutroEventoError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post(
    "/materiais/{material_id}/publicar",
    response_model=schemas.MaterialOut,
    dependencies=[Depends(exigir_organizador)],
)
def publicar_material(material_id: int, db: Session = Depends(get_db)):
    """Libera o material para os participantes (idempotente)."""
    material = _material_ou_404(db, material_id)
    return _out(crud_materiais.definir_publicacao(db, material, True))


@router.post(
    "/materiais/{material_id}/despublicar",
    response_model=schemas.MaterialOut,
    dependencies=[Depends(exigir_organizador)],
)
def despublicar_material(material_id: int, db: Session = Depends(get_db)):
    """Volta o material para rascunho (idempotente)."""
    material = _material_ou_404(db, material_id)
    return _out(crud_materiais.definir_publicacao(db, material, False))


@router.delete(
    "/materiais/{material_id}",
    status_code=204,
    dependencies=[Depends(exigir_organizador)],
)
def remover_material(material_id: int, db: Session = Depends(get_db)):
    material = _material_ou_404(db, material_id)
    crud_materiais.remover_material(db, material)
