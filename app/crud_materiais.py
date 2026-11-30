"""Regras de negócio dos materiais dos eventos."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app import models, schemas, storage
from app.tempo import agora


class SessaoDeOutroEventoError(Exception):
    """A sessão informada não pertence ao evento do material."""


def _consulta():
    return select(models.Material).options(
        joinedload(models.Material.evento), joinedload(models.Material.sessao)
    )


def _validar_sessao(
    db: Session, evento_id: int, sessao_id: int | None
) -> models.Sessao | None:
    if sessao_id is None:
        return None
    sessao = db.get(models.Sessao, sessao_id)
    if sessao is None or sessao.evento_id != evento_id:
        raise SessaoDeOutroEventoError(
            "A sessão informada não existe ou não pertence a este evento."
        )
    return sessao


def criar_material(
    db: Session,
    evento: models.Evento,
    arquivo: storage.ArquivoSalvo,
    *,
    titulo: str,
    descricao: str | None,
    sessao_id: int | None,
    publicar: bool,
    usuario: models.Usuario,
) -> models.Material:
    """Grava os metadados. Se o banco falhar, o arquivo já salvo é apagado."""
    try:
        _validar_sessao(db, evento.id, sessao_id)
        material = models.Material(
            evento_id=evento.id,
            sessao_id=sessao_id,
            titulo=titulo,
            descricao=descricao,
            categoria=arquivo.categoria,
            nome_original=arquivo.nome_original,
            nome_armazenado=arquivo.nome_armazenado,
            tipo_mime=arquivo.tipo_mime,
            tamanho_bytes=arquivo.tamanho_bytes,
            publicado=publicar,
            publicado_em=agora() if publicar else None,
            enviado_por_id=usuario.id,
        )
        db.add(material)
        material.arquivo = models.MaterialArquivo(conteudo=storage.caminho(evento.id, arquivo.nome_armazenado).read_bytes())
        db.commit()
    except BaseException:
        db.rollback()
        storage.remover_arquivo(evento.id, arquivo.nome_armazenado)
        raise
    db.refresh(material)
    return material


def preservar_arquivos(db: Session) -> None:
    """Copia arquivos antigos ainda disponíveis em disco para armazenamento persistente."""
    for material in db.scalars(select(models.Material).outerjoin(models.MaterialArquivo).where(models.MaterialArquivo.material_id.is_(None))):
        path = storage.caminho(material.evento_id, material.nome_armazenado)
        if path.is_file() and path.stat().st_size <= storage.maior_limite():
            material.arquivo = models.MaterialArquivo(conteudo=path.read_bytes())
    db.commit()


def listar_materiais(
    db: Session,
    *,
    evento_id: int | None = None,
    sessao_id: int | None = None,
    categoria: str | None = None,
    publicado: bool | None = None,
) -> list[models.Material]:
    consulta = _consulta()
    if evento_id is not None:
        consulta = consulta.where(models.Material.evento_id == evento_id)
    if sessao_id is not None:
        consulta = consulta.where(models.Material.sessao_id == sessao_id)
    if categoria is not None:
        consulta = consulta.where(models.Material.categoria == categoria)
    if publicado is not None:
        consulta = consulta.where(models.Material.publicado == publicado)
    consulta = consulta.order_by(
        models.Material.evento_id, models.Material.criado_em.desc(), models.Material.id.desc()
    )
    return list(db.scalars(consulta).unique())


def obter_material(db: Session, material_id: int) -> models.Material | None:
    return db.scalars(
        _consulta().where(models.Material.id == material_id)
    ).unique().first()


def atualizar_material(
    db: Session, material: models.Material, dados: schemas.MaterialUpdate
) -> models.Material:
    campos = dados.model_fields_set
    if "sessao_id" in campos:
        _validar_sessao(db, material.evento_id, dados.sessao_id)
        material.sessao_id = dados.sessao_id
    if "titulo" in campos and dados.titulo is not None:
        material.titulo = dados.titulo
    if "descricao" in campos:
        material.descricao = (dados.descricao or "").strip() or None
    db.commit()
    return obter_material(db, material.id)


def definir_publicacao(
    db: Session, material: models.Material, publicar: bool
) -> models.Material:
    if material.publicado != publicar:
        material.publicado = publicar
        material.publicado_em = agora() if publicar else None
        db.commit()
    return obter_material(db, material.id)


def remover_material(db: Session, material: models.Material) -> None:
    evento_id, nome = material.evento_id, material.nome_armazenado
    db.delete(material)
    db.commit()
    storage.remover_arquivo(evento_id, nome)
