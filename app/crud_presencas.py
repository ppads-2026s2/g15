"""
Regras de negócio da gestão de presença (Sprint 4).

Resumo das regras:
- Só inscrições CONFIRMADAS podem ter presença (fila de espera e canceladas não).
- A chamada de uma sessão abre PRESENCA_ANTECEDENCIA_MINUTOS antes do início
  (padrão: 30 minutos) e continua aberta depois que a sessão termina.
- Eventos cancelados não aceitam registro nem correção de presença.
- Cada inscrição tem no máximo um registro de presença. Para mudar um registro
  existente usa-se a correção, que exige um motivo.
- O registro em lote é "tudo ou nada": se uma linha for inválida, nenhuma é salva.
- A inscrição precisa pertencer à sessão informada; assim a presença fica
  vinculada ao evento certo (inscrição -> sessão -> evento).
"""

import os
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import crud_inscricoes, models, schemas
from app.tempo import agora

ANTECEDENCIA_MINUTOS = int(os.getenv("PRESENCA_ANTECEDENCIA_MINUTOS", "30"))
STATUS_EVENTO_SEM_PRESENCA = {"cancelado"}

SITUACAO_PRESENTE = "presente"
SITUACAO_AUSENTE = "ausente"
SITUACAO_PENDENTE = "pendente"


# --------------------------------------------------------------------------
# Erros de negócio (convertidos em respostas HTTP no router)
# --------------------------------------------------------------------------
class PresencaError(Exception):
    """Base das regras de negócio de presença."""

    def __init__(self, mensagem: str):
        self.mensagem = mensagem
        super().__init__(mensagem)


class PresencaNaoEncontradaError(PresencaError):
    pass


class PresencaNaoPermitidaError(PresencaError):
    pass


class PresencaDuplicadaError(PresencaError):
    pass


# --------------------------------------------------------------------------
# Auxiliares
# --------------------------------------------------------------------------
def situacao(presenca: models.Presenca | None) -> str:
    if presenca is None:
        return SITUACAO_PENDENTE
    return SITUACAO_PRESENTE if presenca.presente else SITUACAO_AUSENTE


def _limpar(texto: str | None) -> str | None:
    texto = (texto or "").strip()
    return texto or None


def chamada_aberta_em(sessao: models.Sessao):
    """Momento a partir do qual a presença da sessão pode ser registrada."""
    return sessao.data_hora_inicio - timedelta(minutes=ANTECEDENCIA_MINUTOS)


def _validar_evento(sessao: models.Sessao) -> None:
    if sessao.evento.status in STATUS_EVENTO_SEM_PRESENCA:
        raise PresencaNaoPermitidaError(
            f"Presença indisponível: o evento está {sessao.evento.status}"
        )


def _validar_janela(sessao: models.Sessao) -> None:
    _validar_evento(sessao)
    abertura = chamada_aberta_em(sessao)
    if agora() < abertura:
        raise PresencaNaoPermitidaError(
            f"A chamada desta sessão abre em {abertura:%d/%m/%Y às %H:%M} "
            f"({ANTECEDENCIA_MINUTOS} minutos antes do início)"
        )


def _validar_inscricao(
    inscricao: models.Inscricao | None, inscricao_id: int, sessao_id: int
) -> models.Inscricao:
    if inscricao is None or inscricao.sessao_id != sessao_id:
        raise PresencaNaoEncontradaError(
            f"A inscrição {inscricao_id} não pertence a esta sessão"
        )
    if inscricao.status != models.STATUS_CONFIRMADA:
        rotulo = (
            "na lista de espera"
            if inscricao.status == models.STATUS_LISTA_ESPERA
            else "cancelada"
        )
        raise PresencaNaoPermitidaError(
            f"Só é possível registrar presença de inscrições confirmadas: "
            f"a inscrição de {inscricao.usuario.nome} está {rotulo}"
        )
    return inscricao


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------
def obter_presenca(db: Session, presenca_id: int) -> models.Presenca | None:
    return db.get(models.Presenca, presenca_id)


def presencas_por_inscricao(
    db: Session, inscricao_ids: list[int]
) -> dict[int, models.Presenca]:
    """Retorna {inscricao_id: Presenca} só das inscrições que já têm registro."""
    if not inscricao_ids:
        return {}
    registros = db.scalars(
        select(models.Presenca).where(models.Presenca.inscricao_id.in_(inscricao_ids))
    ).all()
    return {p.inscricao_id: p for p in registros}


def listar_por_evento(
    db: Session,
    evento_id: int,
    sessao_id: int | None = None,
    filtro_situacao: str | None = None,
) -> tuple[list[tuple[models.Inscricao, models.Presenca | None]], dict[str, int]]:
    """
    Lista de presença do evento: todos os inscritos CONFIRMADOS, cada um com
    seu registro de presença (ou None, se ainda pendente).

    Devolve (itens, resumo). O resumo é calculado ANTES do filtro de situação,
    para os totais não mudarem quando o organizador filtra a lista.
    """
    inscricoes = crud_inscricoes.listar_por_evento(
        db, evento_id, status=models.STATUS_CONFIRMADA, sessao_id=sessao_id
    )
    mapa = presencas_por_inscricao(db, [i.id for i in inscricoes])
    itens = [(i, mapa.get(i.id)) for i in inscricoes]
    itens.sort(
        key=lambda par: (
            par[0].sessao.data_hora_inicio,
            par[0].sessao.id,
            par[0].usuario.nome.lower(),
        )
    )

    situacoes = [situacao(p) for _, p in itens]
    resumo = {
        "total_inscritos": len(itens),
        "presentes": situacoes.count(SITUACAO_PRESENTE),
        "ausentes": situacoes.count(SITUACAO_AUSENTE),
        "pendentes": situacoes.count(SITUACAO_PENDENTE),
    }

    if filtro_situacao:
        itens = [par for par in itens if situacao(par[1]) == filtro_situacao]
    return itens, resumo


# --------------------------------------------------------------------------
# Registro (confirmação) de presença
# --------------------------------------------------------------------------
def registrar_lote(
    db: Session,
    sessao: models.Sessao,
    registros: list[schemas.PresencaRegistroItem],
    organizador: models.Usuario,
) -> list[models.Presenca]:
    """Registra a presença (presente ou ausente) de inscritos de UMA sessão."""
    crud_inscricoes._serializar_inscricoes(db)
    _validar_janela(sessao)

    ids = [r.inscricao_id for r in registros]
    if len(ids) != len(set(ids)):
        raise PresencaNaoPermitidaError(
            "A mesma inscrição foi enviada mais de uma vez no registro"
        )

    # 1) Valida TODAS as linhas antes de gravar qualquer coisa (tudo ou nada).
    existentes = presencas_por_inscricao(db, ids)
    for registro in registros:
        inscricao = _validar_inscricao(
            db.get(models.Inscricao, registro.inscricao_id),
            registro.inscricao_id,
            sessao.id,
        )
        if registro.inscricao_id in existentes:
            raise PresencaDuplicadaError(
                f"A presença de {inscricao.usuario.nome} já foi registrada. "
                f"Use a correção para alterá-la."
            )

    # 2) Grava.
    momento = agora()
    novas = []
    for registro in registros:
        presenca = models.Presenca(
            inscricao_id=registro.inscricao_id,
            presente=registro.presente,
            observacao=_limpar(registro.observacao),
            registrada_em=momento,
            registrada_por_id=organizador.id,
        )
        db.add(presenca)
        novas.append(presenca)

    try:
        db.commit()
    except IntegrityError:
        # Outro organizador registrou a mesma inscrição ao mesmo tempo.
        db.rollback()
        raise PresencaDuplicadaError(
            "Esta presença acabou de ser registrada por outra pessoa. "
            "Atualize a lista e use a correção, se necessário."
        )
    for presenca in novas:
        db.refresh(presenca)
    return novas


# --------------------------------------------------------------------------
# Atualização / correção
# --------------------------------------------------------------------------
def corrigir(
    db: Session,
    presenca: models.Presenca,
    dados: schemas.PresencaCorrecao,
    organizador: models.Usuario,
) -> models.Presenca:
    """Altera um registro existente, guardando quem corrigiu, quando e o motivo."""
    crud_inscricoes._serializar_inscricoes(db)
    db.refresh(presenca)
    inscricao = presenca.inscricao
    _validar_evento(inscricao.sessao)
    if inscricao.status != models.STATUS_CONFIRMADA:
        raise PresencaNaoPermitidaError(
            "Não é possível corrigir: a inscrição deste participante não está "
            "mais confirmada"
        )

    presenca.presente = dados.presente
    if "observacao" in dados.model_fields_set:
        presenca.observacao = _limpar(dados.observacao)
    presenca.motivo_correcao = dados.motivo
    presenca.atualizada_em = agora()
    presenca.atualizada_por_id = organizador.id
    db.commit()
    db.refresh(presenca)
    return presenca
