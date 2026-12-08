"""Rotas da gestão de presença (Sprint 4). Exigem perfil de organizador ou voluntário."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import crud, crud_presencas, models, schemas
from app.database import get_db
from app.deps import exigir_equipe_presenca

router = APIRouter(tags=["Presença"])


# --------------------------------------------------------------------------
# Conversões para os schemas de resposta
# --------------------------------------------------------------------------
def _resumo_sessao(sessao: models.Sessao) -> schemas.SessaoResumoOut:
    return schemas.SessaoResumoOut(
        id=sessao.id,
        titulo=sessao.titulo,
        tipo=sessao.tipo,
        evento_id=sessao.evento_id,
        evento_nome=sessao.evento.nome,
        espaco_id=sessao.espaco_id,
        espaco_nome=sessao.espaco.nome,
        data_hora_inicio=sessao.data_hora_inicio,
        data_hora_fim=sessao.data_hora_fim,
    )


def _item_out(
    inscricao: models.Inscricao, presenca: models.Presenca | None
) -> schemas.PresencaInscritoOut:
    return schemas.PresencaInscritoOut(
        inscricao_id=inscricao.id,
        usuario=schemas.UsuarioResumoOut.model_validate(inscricao.usuario),
        sessao=_resumo_sessao(inscricao.sessao),
        situacao=crud_presencas.situacao(presenca),
        presenca=schemas.PresencaOut.model_validate(presenca) if presenca else None,
    )


def _erro_http(exc: crud_presencas.PresencaError) -> HTTPException:
    if isinstance(exc, crud_presencas.PresencaNaoEncontradaError):
        return HTTPException(status_code=404, detail=exc.mensagem)
    # duplicada, fora do horário, inscrição não confirmada...
    return HTTPException(status_code=409, detail=exc.mensagem)


# --------------------------------------------------------------------------
# Consulta: lista de inscritos do evento com a situação de presença
# --------------------------------------------------------------------------
@router.get("/eventos/{evento_id}/presencas", response_model=schemas.ListaPresencaEventoOut)
def listar_presencas_do_evento(
    evento_id: int,
    sessao_id: int | None = None,
    situacao: schemas.SituacaoPresenca | None = None,
    db: Session = Depends(get_db),
    _: models.Usuario = Depends(exigir_equipe_presenca),
):
    """
    Inscritos confirmados do evento, cada um com a situação de presença
    (presente, ausente ou pendente). Filtros opcionais: sessão e situação.
    """
    evento = crud.obter_evento(db, evento_id)
    if not evento:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    if sessao_id is not None:
        sessao = crud.obter_sessao(db, sessao_id)
        if not sessao or sessao.evento_id != evento_id:
            raise HTTPException(
                status_code=404, detail="Sessão não encontrada neste evento"
            )

    itens, resumo = crud_presencas.listar_por_evento(
        db, evento_id, sessao_id=sessao_id, filtro_situacao=situacao
    )
    return schemas.ListaPresencaEventoOut(
        evento_id=evento.id,
        evento_nome=evento.nome,
        resumo=schemas.ResumoPresencaOut(**resumo),
        itens=[_item_out(inscricao, presenca) for inscricao, presenca in itens],
    )


# --------------------------------------------------------------------------
# Registro (confirmação) de presença: individual ou em lote, por sessão
# --------------------------------------------------------------------------
@router.post(
    "/sessoes/{sessao_id}/presencas",
    response_model=list[schemas.PresencaInscritoOut],
    status_code=201,
)
def registrar_presencas(
    sessao_id: int,
    dados: schemas.PresencaLoteCreate,
    db: Session = Depends(get_db),
    organizador: models.Usuario = Depends(exigir_equipe_presenca),
):
    """
    Registra presente/ausente para uma ou mais inscrições confirmadas da
    sessão. Se alguma linha for inválida, nada é salvo.
    """
    sessao = crud.obter_sessao(db, sessao_id)
    if not sessao:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    try:
        novas = crud_presencas.registrar_lote(db, sessao, dados.registros, organizador)
    except crud_presencas.PresencaError as exc:
        raise _erro_http(exc)
    return [_item_out(p.inscricao, p) for p in novas]


# --------------------------------------------------------------------------
# Atualização / correção de um registro
# --------------------------------------------------------------------------
@router.put("/presencas/{presenca_id}", response_model=schemas.PresencaInscritoOut)
def corrigir_presenca(
    presenca_id: int,
    dados: schemas.PresencaCorrecao,
    db: Session = Depends(get_db),
    organizador: models.Usuario = Depends(exigir_equipe_presenca),
):
    """Corrige um registro de presença. O motivo da correção é obrigatório."""
    presenca = crud_presencas.obter_presenca(db, presenca_id)
    if not presenca:
        raise HTTPException(status_code=404, detail="Registro de presença não encontrado")
    try:
        presenca = crud_presencas.corrigir(db, presenca, dados, organizador)
    except crud_presencas.PresencaError as exc:
        raise _erro_http(exc)
    return _item_out(presenca.inscricao, presenca)
