"""Disponibilidade de espaços e identificadores individuais de check-in."""
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m, schemas, agenda, crud_inscricoes, crud_presencas
from app.database import get_db
from app.deps import get_usuario_atual, exigir_organizador, exigir_equipe_presenca
from app.tempo import agora

router = APIRouter(tags=["Operação dos eventos"])


class BloqueioIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    inicio: datetime
    fim: datetime
    motivo: str = Field(min_length=3, max_length=300)


class CheckinIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sessao_id: int = Field(gt=0)
    codigo: str = Field(min_length=32, max_length=32, pattern="^[a-fA-F0-9]{32}$")


@router.get("/disponibilidade", response_model=list[schemas.EspacoOut])
def disponibilidade(inicio: datetime, fim: datetime, capacidade: int = Query(1, gt=0),
                    _=Depends(exigir_organizador), db: Session = Depends(get_db)):
    try:
        return agenda.disponiveis(db, inicio, fim, capacidade)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/espacos/{espaco_id}/bloqueios")
def listar_bloqueios(espaco_id: int, _=Depends(exigir_organizador), db: Session = Depends(get_db)):
    if not db.get(m.Espaco, espaco_id):
        raise HTTPException(404, "Espaço não encontrado")
    return list(db.scalars(select(m.BloqueioEspaco).where(m.BloqueioEspaco.espaco_id == espaco_id).order_by(m.BloqueioEspaco.inicio)))


@router.post("/espacos/{espaco_id}/bloqueios", status_code=201)
def bloquear(espaco_id: int, dados: BloqueioIn, _=Depends(exigir_organizador), db: Session = Depends(get_db)):
    crud_inscricoes._serializar_inscricoes(db)
    if not db.get(m.Espaco, espaco_id):
        raise HTTPException(404, "Espaço não encontrado")
    try:
        agenda.validar_periodo(dados.inicio, dados.fim)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    conflito = db.scalar(select(m.Sessao.id).where(m.Sessao.espaco_id == espaco_id,
                 m.Sessao.data_hora_inicio < dados.fim, m.Sessao.data_hora_fim > dados.inicio).limit(1))
    sobreposto = db.scalar(select(m.BloqueioEspaco.id).where(m.BloqueioEspaco.espaco_id == espaco_id,
                 m.BloqueioEspaco.inicio < dados.fim, m.BloqueioEspaco.fim > dados.inicio).limit(1))
    if conflito or sobreposto:
        raise HTTPException(409, "Já existe sessão ou bloqueio nesse período")
    registro = m.BloqueioEspaco(espaco_id=espaco_id, **dados.model_dump())
    db.add(registro); db.commit(); db.refresh(registro)
    return registro


@router.delete("/bloqueios/{bloqueio_id}", status_code=204)
def liberar(bloqueio_id: int, _=Depends(exigir_organizador), db: Session = Depends(get_db)):
    crud_inscricoes._serializar_inscricoes(db)
    registro = db.get(m.BloqueioEspaco, bloqueio_id)
    if not registro:
        raise HTTPException(404, "Bloqueio não encontrado")
    db.delete(registro); db.commit()


@router.get("/inscricoes/{inscricao_id}/checkin")
def identificador(inscricao_id: int, usuario=Depends(get_usuario_atual), db: Session = Depends(get_db)):
    crud_inscricoes._serializar_inscricoes(db)
    inscricao = db.get(m.Inscricao, inscricao_id, populate_existing=True)
    if not inscricao or (usuario.id != inscricao.usuario_id and usuario.papel != m.PAPEL_ORGANIZADOR):
        raise HTTPException(404, "Inscrição não encontrada")
    if inscricao.status != m.STATUS_CONFIRMADA or inscricao.sessao.evento.status == "cancelado":
        raise HTTPException(409, "Check-in disponível apenas para inscrição confirmada em evento não cancelado")
    credencial = db.get(m.CredencialCheckin, inscricao_id)
    if not credencial:
        credencial = m.CredencialCheckin(inscricao_id=inscricao_id, codigo=secrets.token_hex(16))
        db.add(credencial); db.commit(); db.refresh(credencial)
    presenca = db.scalar(select(m.Presenca).where(m.Presenca.inscricao_id == inscricao_id))
    return {"codigo": credencial.codigo, "sessao_id": inscricao.sessao_id,
            "sessao": inscricao.sessao.titulo, "evento": inscricao.sessao.evento.nome,
            "utilizado": credencial.utilizado_em is not None or bool(presenca and presenca.presente),
            "participante": inscricao.usuario.nome}


@router.post("/checkins", status_code=201)
def checkin(dados: CheckinIn, usuario=Depends(exigir_equipe_presenca), db: Session = Depends(get_db)):
    crud_inscricoes._serializar_inscricoes(db)
    credencial = db.scalar(select(m.CredencialCheckin).where(m.CredencialCheckin.codigo == dados.codigo.lower()).with_for_update())
    if not credencial:
        raise HTTPException(404, "Identificador inválido ou revogado")
    inscricao = db.get(m.Inscricao, credencial.inscricao_id, populate_existing=True)
    if inscricao.sessao_id != dados.sessao_id:
        raise HTTPException(409, "Este identificador não pertence à sessão selecionada")
    if inscricao.status != m.STATUS_CONFIRMADA:
        raise HTTPException(409, "A inscrição não está confirmada")
    anterior = db.scalar(select(m.Presenca).where(m.Presenca.inscricao_id == inscricao.id))
    if credencial.utilizado_em or (anterior and anterior.presente):
        raise HTTPException(409, "Check-in já registrado. Este identificador não pode ser reutilizado")
    try:
        crud_presencas._validar_janela(inscricao.sessao)
        credencial.utilizado_em = agora()
        if anterior:
            crud_presencas.corrigir(db, anterior, schemas.PresencaCorrecao(presente=True,
                motivo="Presença validada pelo identificador individual"), usuario)
        else:
            crud_presencas.registrar_lote(db, inscricao.sessao,
                [schemas.PresencaRegistroItem(inscricao_id=inscricao.id, presente=True)], usuario)
    except crud_presencas.PresencaError as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    return {"mensagem": "Check-in confirmado", "participante": inscricao.usuario.nome,
            "sessao": inscricao.sessao.titulo, "registrado_em": credencial.utilizado_em}
