"""Rotas dos participantes presenciais, sem inscrição prévia (Sprint 4). Só organizador."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud, crud_presenciais, models, schemas
from app.database import get_db
from app.deps import exigir_organizador

router = APIRouter(tags=["Participantes presenciais"])


def _out(p: models.ParticipantePresencial) -> schemas.ParticipantePresencialOut:
    return schemas.ParticipantePresencialOut(
        id=p.id,
        evento_id=p.evento_id,
        evento_nome=p.evento.nome,
        sessao_id=p.sessao_id,
        sessao_titulo=p.sessao.titulo if p.sessao else None,
        nome=p.nome,
        email=p.email,
        documento=p.documento,
        telefone=p.telefone,
        registrado_em=p.registrado_em,
        registrado_por_id=p.registrado_por_id,
    )


def _erro_http(exc: crud_presenciais.PresencialError) -> HTTPException:
    if isinstance(exc, crud_presenciais.PresencialNaoEncontradoError):
        return HTTPException(status_code=404, detail=exc.mensagem)
    # duplicado, evento cancelado...
    return HTTPException(status_code=409, detail=exc.mensagem)


@router.post(
    "/participantes-presenciais",
    response_model=schemas.ParticipantePresencialOut,
    status_code=201,
)
def cadastrar_participante_presencial(
    dados: schemas.ParticipantePresencialCreate,
    db: Session = Depends(get_db),
    organizador: models.Usuario = Depends(exigir_organizador),
):
    """Cadastra, no dia do evento, quem entrou sem inscrição prévia."""
    try:
        participante = crud_presenciais.cadastrar(db, dados, organizador)
    except crud_presenciais.PresencialError as exc:
        raise _erro_http(exc)
    return _out(participante)


@router.get(
    "/eventos/{evento_id}/participantes-presenciais",
    response_model=schemas.ListaParticipantesPresenciaisOut,
)
def listar_participantes_presenciais(
    evento_id: int,
    sessao_id: int | None = None,
    busca: str | None = None,
    db: Session = Depends(get_db),
    _: models.Usuario = Depends(exigir_organizador),
):
    """Participantes sem inscrição do evento. Filtros opcionais: sessão e busca (nome, e-mail, documento)."""
    evento = crud.obter_evento(db, evento_id)
    if not evento:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    if sessao_id is not None:
        sessao = crud.obter_sessao(db, sessao_id)
        if not sessao or sessao.evento_id != evento_id:
            raise HTTPException(
                status_code=404, detail="Sessão não encontrada neste evento"
            )
    itens = crud_presenciais.listar_por_evento(
        db, evento_id, sessao_id=sessao_id, busca=busca
    )
    return schemas.ListaParticipantesPresenciaisOut(
        evento_id=evento.id,
        evento_nome=evento.nome,
        total=len(itens),
        itens=[_out(p) for p in itens],
    )
