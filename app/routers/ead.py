import hashlib
import hmac
import secrets
from datetime import datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.deps import exigir_organizador, exigir_participante
from app.tempo import agora

router = APIRouter(prefix="/ead", tags=["Participação EaD"])


def hash_codigo(codigo: str) -> str:
    return hashlib.sha256(codigo.strip().upper().encode()).hexdigest()


def youtube_valido(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and (parsed.hostname or "").lower() in {
        "youtube.com", "www.youtube.com", "youtu.be", "www.youtube-nocookie.com"
    }


class ConfiguracaoIn(BaseModel):
    youtube_url: str
    abre_em: datetime
    fecha_em: datetime


class CodigoIn(BaseModel):
    codigo: str = Field(min_length=4, max_length=60)


def detalhes(db: Session, sessao: models.Sessao):
    conf = db.get(models.CodigoEad, sessao.id)
    return {
        "sessao_id": sessao.id,
        "sessao": sessao.titulo,
        "evento_id": sessao.evento_id,
        "evento": sessao.evento.nome,
        "youtube_url": conf.youtube_url if conf else None,
        "abre_em": conf.abre_em.isoformat() if conf else None,
        "fecha_em": conf.fecha_em.isoformat() if conf else None,
    }


@router.get("/sessoes")
def sessoes_ead(db: Session = Depends(get_db)):
    sessoes = db.scalars(select(models.Sessao).join(models.CodigoEad).order_by(models.Sessao.data_hora_inicio.desc())).all()
    return [detalhes(db, sessao) for sessao in sessoes]


@router.post("/sessoes/{sessao_id}/configurar")
def configurar(sessao_id: int, dados: ConfiguracaoIn,
               _: models.Usuario = Depends(exigir_organizador), db: Session = Depends(get_db)):
    sessao = db.get(models.Sessao, sessao_id)
    if not sessao:
        raise HTTPException(404, "Sessão não encontrada")
    if sessao.evento.status == "cancelado":
        raise HTTPException(409, "Evento cancelado")
    if not youtube_valido(dados.youtube_url):
        raise HTTPException(422, "Informe uma URL HTTPS válida do YouTube")
    if dados.abre_em.tzinfo or dados.fecha_em.tzinfo:
        raise HTTPException(422, "Informe horários locais sem fuso, como os das sessões")
    if dados.fecha_em <= dados.abre_em:
        raise HTTPException(422, "O fechamento deve ser posterior à abertura")
    codigo = secrets.token_hex(4).upper()
    conf = db.get(models.CodigoEad, sessao_id)
    if conf is None:
        conf = models.CodigoEad(sessao_id=sessao_id, codigo_hash="", youtube_url="", abre_em=dados.abre_em, fecha_em=dados.fecha_em)
        db.add(conf)
    conf.codigo_hash = hash_codigo(codigo)
    conf.youtube_url = dados.youtube_url
    conf.abre_em = dados.abre_em
    conf.fecha_em = dados.fecha_em
    db.commit()
    return {"mensagem": "Código criado. Guarde-o: ele não poderá ser consultado novamente.", "codigo": codigo, **detalhes(db, sessao)}


@router.post("/sessoes/{sessao_id}/validar", status_code=201)
def validar(sessao_id: int, dados: CodigoIn,
            usuario: models.Usuario = Depends(exigir_participante), db: Session = Depends(get_db)):
    conf = db.get(models.CodigoEad, sessao_id)
    if conf is None:
        raise HTTPException(404, "Validação EaD não configurada para esta sessão")
    sessao = db.get(models.Sessao, sessao_id)
    if not sessao or sessao.evento.status == "cancelado":
        raise HTTPException(409, "Evento cancelado ou sessão indisponível")
    inscricao = db.scalar(select(models.Inscricao).where(
        models.Inscricao.sessao_id == sessao_id,
        models.Inscricao.usuario_id == usuario.id,
        models.Inscricao.status == models.STATUS_CONFIRMADA,
    ))
    if not inscricao:
        raise HTTPException(403, "É necessária uma inscrição confirmada na sessão")
    if db.scalar(select(models.ValidacaoEad).where(models.ValidacaoEad.usuario_id == usuario.id, models.ValidacaoEad.sessao_id == sessao_id)):
        raise HTTPException(409, "Participação já validada nesta sessão")
    if not conf.abre_em <= agora() <= conf.fecha_em:
        raise HTTPException(403, "O período de validação está fechado")
    if not hmac.compare_digest(conf.codigo_hash, hash_codigo(dados.codigo)):
        raise HTTPException(422, "Código de participação inválido")
    registro = models.ValidacaoEad(usuario_id=usuario.id, sessao_id=sessao_id)
    db.add(registro)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Participação já validada nesta sessão")
    db.refresh(registro)
    return {"id": registro.id, "mensagem": "Participação EaD validada", "sessao_id": sessao_id,
            "evento_id": db.get(models.Sessao, sessao_id).evento_id, "validada_em": registro.validada_em.isoformat()}


@router.get("/minhas")
def minhas(usuario: models.Usuario = Depends(exigir_participante), db: Session = Depends(get_db)):
    registros = db.scalars(select(models.ValidacaoEad).where(models.ValidacaoEad.usuario_id == usuario.id).order_by(models.ValidacaoEad.validada_em.desc())).all()
    return [{**detalhes(db, r.sessao), "validada_em": r.validada_em.isoformat()} for r in registros]


@router.get("/participacoes")
def participacoes(evento_id: int | None = None, sessao_id: int | None = None,
                  _: models.Usuario = Depends(exigir_organizador), db: Session = Depends(get_db)):
    stmt = select(models.ValidacaoEad).join(models.Sessao)
    if evento_id is not None:
        stmt = stmt.where(models.Sessao.evento_id == evento_id)
    if sessao_id is not None:
        stmt = stmt.where(models.ValidacaoEad.sessao_id == sessao_id)
    registros = db.scalars(stmt.order_by(models.ValidacaoEad.validada_em.desc())).all()
    return [{"id": r.id, "aluno_id": r.usuario_id, "aluno": r.usuario.nome,
             "email": r.usuario.email, **detalhes(db, r.sessao),
             "validada_em": r.validada_em.isoformat()} for r in registros]
