"""Validação compartilhada da agenda e da capacidade física."""
from sqlalchemy import select, exists
from app import models as m, crud_inscricoes


def validar_periodo(inicio, fim):
    if not inicio or not fim or inicio.tzinfo or fim.tzinfo or fim <= inicio:
        raise ValueError("Informe um período válido, com término após início e horários locais sem fuso")


def validar_sessao(db, espaco_id, inicio, fim, capacidade, sessao_id=None):
    validar_periodo(inicio, fim)
    espaco = db.get(m.Espaco, espaco_id, populate_existing=True)
    if not espaco or not espaco.ativo:
        raise ValueError("Escolha um espaço existente e ativo")
    total = espaco.capacidade if capacidade is None else capacidade
    if total < 1 or total > espaco.capacidade:
        raise ValueError("As vagas da sessão não podem exceder a capacidade do espaço")
    if sessao_id is not None and total < crud_inscricoes.ocupacao(db, sessao_id):
        raise ValueError("Não é possível reduzir as vagas abaixo dos lugares já ocupados")
    bloqueado = db.scalar(select(m.BloqueioEspaco.id).where(
        m.BloqueioEspaco.espaco_id == espaco_id,
        m.BloqueioEspaco.inicio < fim, m.BloqueioEspaco.fim > inicio).limit(1))
    if bloqueado:
        raise ValueError("O espaço está bloqueado no período escolhido")


def disponiveis(db, inicio, fim, capacidade):
    validar_periodo(inicio, fim)
    conflito = exists().where(m.Sessao.espaco_id == m.Espaco.id,
                             m.Sessao.data_hora_inicio < fim, m.Sessao.data_hora_fim > inicio)
    bloqueio = exists().where(m.BloqueioEspaco.espaco_id == m.Espaco.id,
                             m.BloqueioEspaco.inicio < fim, m.BloqueioEspaco.fim > inicio)
    return list(db.scalars(select(m.Espaco).where(m.Espaco.ativo.is_(True),
                m.Espaco.capacidade >= capacidade, ~conflito, ~bloqueio).order_by(m.Espaco.nome)))
