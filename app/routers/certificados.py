from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models as m, certificados as service, participacao
from app.database import get_db
from app.deps import get_usuario_atual, exigir_organizador
from app.tempo import agora

router = APIRouter(tags=["Certificados"])


class AtuacaoIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    usuario_id: int = Field(gt=0)
    sessao_id: int = Field(gt=0)
    tipo: Literal["palestrante", "voluntario"]
    confirmada: bool = False
    evidencia: str = Field(min_length=5, max_length=500)


class RevogacaoIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    motivo: str = Field(min_length=5, max_length=300)


@router.put("/atuacoes")
def salvar_atuacao(dados: AtuacaoIn, usuario=Depends(exigir_organizador), db: Session = Depends(get_db)):
    sessao = db.get(m.Sessao, dados.sessao_id)
    pessoa = db.get(m.Usuario, dados.usuario_id)
    if not sessao or not pessoa or not pessoa.ativo:
        raise HTTPException(404, "Sessão ou usuário ativo não encontrado")
    if sessao.evento.status == "cancelado":
        raise HTTPException(409, "Evento cancelado")
    if dados.confirmada and sessao.data_hora_fim > agora():
        raise HTTPException(409, "Confirme a atuação após o término da sessão")
    a = db.scalar(select(m.Atuacao).where(m.Atuacao.usuario_id == dados.usuario_id,
                  m.Atuacao.sessao_id == dados.sessao_id, m.Atuacao.tipo == dados.tipo).with_for_update())
    if not a:
        a = m.Atuacao(**dados.model_dump(), registrada_por_id=usuario.id)
        db.add(a)
    a.confirmada, a.evidencia = dados.confirmada, dados.evidencia
    a.registrada_por_id, a.atualizada_em = usuario.id, agora()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Atuação alterada simultaneamente. Atualize e tente novamente")
    return {"id": a.id, **dados.model_dump()}


@router.get("/atuacoes")
def listar_atuacoes(evento_id: int | None = None, _=Depends(exigir_organizador), db: Session = Depends(get_db)):
    return [r for r in participacao.registros(db, evento_id) if r["vinculo"] == "equipe"]


@router.get("/certificados")
def listar(evento_id: int | None = None, usuario=Depends(get_usuario_atual), db: Session = Depends(get_db)):
    admin = usuario.papel == m.PAPEL_ORGANIZADOR
    fontes = service.sincronizar(db, None if admin else usuario.id, evento_id)
    stmt = select(m.Certificado).order_by(m.Certificado.emitido_em.desc(), m.Certificado.id.desc())
    if not admin:
        stmt = stmt.where(m.Certificado.usuario_id == usuario.id)
    if evento_id is not None:
        stmt = stmt.where(m.Certificado.evento_id == evento_id)
    mapa = {r["origem"]: r for r in fontes}
    return {"itens": [service.detalhes(c, mapa) for c in db.scalars(stmt)],
            "pendencias": [r for r in fontes if (admin or r["usuario_id"] == usuario.id) and not r["elegivel"]]}


@router.get("/certificados/validar/{codigo}")
def validar(codigo: str, db: Session = Depends(get_db)):
    c = db.scalar(select(m.Certificado).where(m.Certificado.codigo == codigo))
    if not c:
        raise HTTPException(404, "Certificado não encontrado")
    fontes = {r["origem"]: r for r in participacao.registros(db, c.evento_id)}
    dados = service.detalhes(c, fontes)
    dados.pop("motivo_revogacao")
    return dados


@router.get("/certificados/{certificado_id}/pdf")
def baixar(certificado_id: int, usuario=Depends(get_usuario_atual), db: Session = Depends(get_db)):
    c = db.get(m.Certificado, certificado_id)
    if not c or (usuario.papel != m.PAPEL_ORGANIZADOR and c.usuario_id != usuario.id):
        raise HTTPException(404, "Certificado não encontrado")
    fontes = {r["origem"]: r for r in participacao.registros(db, c.evento_id)}
    if service.situacao(c, fontes) != "valido":
        raise HTTPException(409, "Certificado indisponível: revogado ou participação alterada")
    return Response(service.pdf(c), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="certificado-{c.codigo}.pdf"', "Cache-Control": "no-store"})


@router.post("/certificados/{certificado_id}/revogar")
def revogar(certificado_id: int, dados: RevogacaoIn, usuario=Depends(exigir_organizador), db: Session = Depends(get_db)):
    c = db.get(m.Certificado, certificado_id)
    if not c:
        raise HTTPException(404, "Certificado não encontrado")
    if not c.revogado_em:
        c.revogado_em, c.motivo_revogacao, c.revogado_por_id = agora(), dados.motivo, usuario.id
        db.commit()
    return {"status": "revogado"}
