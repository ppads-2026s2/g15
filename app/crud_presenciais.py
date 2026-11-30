"""
Regras de negócio dos participantes presenciais (Sprint 4): pessoas que
entram no evento sem inscrição prévia e são cadastradas no dia.

Resumo das regras:
- O participante fica associado a um EVENTO (obrigatório) e, se o organizador
  quiser, a uma SESSÃO desse mesmo evento.
- Eventos cancelados não aceitam cadastro presencial.
- Não pode haver duplicidade no mesmo evento: mesmo e-mail OU mesmo documento
  (RA/CPF) já cadastrado é recusado, mostrando quem já está registrado.
- Quem já tem inscrição CONFIRMADA no evento não é cadastrado aqui: a presença
  dele é registrada em "Controle de presença". Assim inscritos e não inscritos
  ficam sempre separados (tabelas e listagens diferentes).
"""

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas, crud_inscricoes

STATUS_EVENTO_SEM_CADASTRO = {"cancelado"}


# --------------------------------------------------------------------------
# Erros de negócio (convertidos em respostas HTTP no router)
# --------------------------------------------------------------------------
class PresencialError(Exception):
    def __init__(self, mensagem: str):
        self.mensagem = mensagem
        super().__init__(mensagem)


class PresencialNaoEncontradoError(PresencialError):
    pass


class PresencialNaoPermitidoError(PresencialError):
    pass


class PresencialDuplicadoError(PresencialError):
    pass


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------
def listar_por_evento(
    db: Session,
    evento_id: int,
    sessao_id: int | None = None,
    busca: str | None = None,
) -> list[models.ParticipantePresencial]:
    stmt = select(models.ParticipantePresencial).where(
        models.ParticipantePresencial.evento_id == evento_id
    )
    if sessao_id is not None:
        stmt = stmt.where(models.ParticipantePresencial.sessao_id == sessao_id)
    termo = (busca or "").strip()
    if termo:
        padrao = f"%{termo.lower()}%"
        documento = schemas.normalizar_documento(termo)
        condicoes = [
            models.ParticipantePresencial.nome.ilike(padrao),
            models.ParticipantePresencial.email.ilike(padrao),
        ]
        if documento:
            condicoes.append(
                models.ParticipantePresencial.documento.ilike(f"%{documento}%")
            )
        stmt = stmt.where(or_(*condicoes))
    stmt = stmt.order_by(
        models.ParticipantePresencial.registrado_em.desc(),
        models.ParticipantePresencial.id.desc(),
    )
    return list(db.scalars(stmt).all())


def _duplicado(
    db: Session, evento_id: int, email: str, documento: str | None
) -> models.ParticipantePresencial | None:
    condicoes = [models.ParticipantePresencial.email == email]
    if documento:
        condicoes.append(models.ParticipantePresencial.documento == documento)
    return db.scalar(
        select(models.ParticipantePresencial)
        .where(models.ParticipantePresencial.evento_id == evento_id, or_(*condicoes))
        .limit(1)
    )


def _inscricao_confirmada_no_evento(
    db: Session, evento_id: int, email: str
) -> models.Inscricao | None:
    """Inscrição confirmada, em qualquer sessão do evento, de uma conta com este e-mail."""
    return db.scalar(
        select(models.Inscricao)
        .join(models.Usuario, models.Usuario.id == models.Inscricao.usuario_id)
        .join(models.Sessao, models.Sessao.id == models.Inscricao.sessao_id)
        .where(
            models.Usuario.email == email,
            models.Sessao.evento_id == evento_id,
            models.Inscricao.status == models.STATUS_CONFIRMADA,
        )
        .limit(1)
    )


# --------------------------------------------------------------------------
# Cadastro
# --------------------------------------------------------------------------
def cadastrar(
    db: Session,
    dados: schemas.ParticipantePresencialCreate,
    organizador: models.Usuario,
) -> models.ParticipantePresencial:
    crud_inscricoes._serializar_inscricoes(db)
    evento = db.get(models.Evento, dados.evento_id)
    if evento is None:
        raise PresencialNaoEncontradoError("Evento não encontrado")
    if evento.status in STATUS_EVENTO_SEM_CADASTRO:
        raise PresencialNaoPermitidoError(
            f"Cadastro indisponível: o evento está {evento.status}"
        )

    if dados.sessao_id is not None:
        sessao = db.get(models.Sessao, dados.sessao_id)
        if sessao is None or sessao.evento_id != evento.id:
            raise PresencialNaoEncontradoError("Sessão não encontrada neste evento")
        if crud_inscricoes.ocupacao(db, sessao.id) >= crud_inscricoes.capacidade_total(sessao):
            raise PresencialNaoPermitidoError("Não há lugar disponível nesta sessão")

    if _inscricao_confirmada_no_evento(db, evento.id, dados.email):
        raise PresencialDuplicadoError(
            "Este e-mail já tem inscrição confirmada neste evento. "
            "Registre a presença em Controle de presença."
        )

    existente = _duplicado(db, evento.id, dados.email, dados.documento)
    if existente:
        raise PresencialDuplicadoError(
            f"Participante já cadastrado neste evento: {existente.nome} "
            f"({existente.email})"
        )

    participante = models.ParticipantePresencial(
        evento_id=evento.id,
        sessao_id=dados.sessao_id,
        nome=dados.nome,
        email=dados.email,
        documento=dados.documento,
        telefone=dados.telefone,
        registrado_por_id=organizador.id,
    )
    db.add(participante)
    try:
        db.commit()
    except IntegrityError:
        # Outro organizador cadastrou a mesma pessoa ao mesmo tempo.
        db.rollback()
        raise PresencialDuplicadoError(
            "Este participante acabou de ser cadastrado por outra pessoa. "
            "Atualize a lista."
        )
    db.refresh(participante)
    return participante
