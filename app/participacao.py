"""Visão integrada das inscrições, presenças, EaD e atuações."""
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app import models as m
from app.tempo import agora


def registros(db, evento_id=None):
    presencas = {p.inscricao_id: p.presente for p in db.scalars(select(m.Presenca))}
    ead = {(p.usuario_id, p.sessao_id) for p in db.scalars(select(m.ValidacaoEad))}
    itens = []

    def adicionar(origem, nome, email, usuario_id, sessao, evento, tipo,
                  vinculo, situacao, presente, modalidade):
        motivo = None
        if evento.status == "cancelado":
            motivo = "Evento cancelado"
        elif not sessao:
            motivo = "Sem sessão vinculada para determinar a carga horária"
        elif sessao.data_hora_fim > agora():
            motivo = "Sessão ainda não terminou"
        elif (sessao.data_hora_fim - sessao.data_hora_inicio).total_seconds() < 60:
            motivo = "Sessão sem carga horária válida"
        elif situacao != "confirmada":
            motivo = "Participação não confirmada"
        elif not presente:
            motivo = "Presença não validada"
        itens.append(dict(
            origem=origem, nome=nome, email=email, usuario_id=usuario_id,
            evento_id=evento.id, evento=evento.nome,
            sessao_id=sessao.id if sessao else None, sessao=sessao.titulo if sessao else "Evento inteiro",
            tipo=tipo, vinculo=vinculo, situacao=situacao, presente=presente,
            modalidade=modalidade, elegivel=motivo is None, motivo=motivo,
            inicio=sessao.data_hora_inicio if sessao else None,
            fim=sessao.data_hora_fim if sessao else None,
            minutos=max(0, int((sessao.data_hora_fim - sessao.data_hora_inicio).total_seconds() // 60)) if sessao else 0,
        ))

    stmt = select(m.Inscricao).options(joinedload(m.Inscricao.usuario), joinedload(m.Inscricao.sessao).joinedload(m.Sessao.evento))
    if evento_id is not None:
        stmt = stmt.join(m.Sessao).where(m.Sessao.evento_id == evento_id)
    for i in db.scalars(stmt):
        remoto = (i.usuario_id, i.sessao_id) in ead
        presencial = presencas.get(i.id)
        modalidade = "hibrida" if remoto and presencial else "ead" if remoto else "presencial"
        adicionar(f"inscricao:{i.id}", i.usuario.nome, i.usuario.email, i.usuario_id,
                  i.sessao, i.sessao.evento, "aluno", "inscrito", i.status,
                  True if remoto else presencial, modalidade)
    stmt = select(m.ParticipantePresencial).options(joinedload(m.ParticipantePresencial.sessao), joinedload(m.ParticipantePresencial.evento))
    if evento_id is not None:
        stmt = stmt.where(m.ParticipantePresencial.evento_id == evento_id)
    for p in db.scalars(stmt):
        adicionar(f"presencial:{p.id}", p.nome, p.email, None, p.sessao, p.evento,
                  "aluno", "nao_inscrito", "confirmada", True, "presencial")
    stmt = select(m.Atuacao).options(joinedload(m.Atuacao.usuario), joinedload(m.Atuacao.sessao).joinedload(m.Sessao.evento))
    if evento_id is not None:
        stmt = stmt.join(m.Sessao).where(m.Sessao.evento_id == evento_id)
    for a in db.scalars(stmt):
        adicionar(f"atuacao:{a.id}", a.usuario.nome, a.usuario.email, a.usuario_id,
                  a.sessao, a.sessao.evento, a.tipo, "equipe", "confirmada" if a.confirmada else "pendente",
                  a.confirmada, "presencial")
    return sorted(itens, key=lambda r: (r["evento_id"], r["nome"].casefold(), r["origem"]))
