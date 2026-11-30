"""Relatórios consolidados, exclusivos da organização."""
import csv
from io import StringIO
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app import models, participacao
from app.database import get_db
from app.deps import exigir_organizador, get_usuario_atual

router = APIRouter(prefix="/relatorios", tags=["Relatórios"])


def _minutos_unicos(intervalos):
    """Une horários sobrepostos para não creditar duas vezes o mesmo período."""
    total = 0
    inicio = fim = None
    for a, b in sorted(intervalos):
        if inicio is None:
            inicio, fim = a, b
        elif a <= fim:
            fim = max(fim, b)
        else:
            total += int((fim - inicio).total_seconds() // 60)
            inicio, fim = a, b
    return total + (int((fim - inicio).total_seconds() // 60) if inicio is not None else 0)


@router.get("/horas")
def horas(evento_id: int | None = None, usuario=Depends(get_usuario_atual), db: Session = Depends(get_db)):
    grupos = {}
    for r in participacao.registros(db, evento_id):
        if not r["elegivel"] or (usuario.papel != models.PAPEL_ORGANIZADOR and r["usuario_id"] != usuario.id):
            continue
        chave = (r["email"].lower(), r["evento_id"])
        grupo = grupos.setdefault(chave, {"nome": r["nome"], "evento": r["evento"], "evento_id": r["evento_id"], "funcoes": set(), "sessoes": set(), "intervalos": []})
        grupo["funcoes"].add(r["tipo"]); grupo["sessoes"].add(r["sessao_id"])
        grupo["intervalos"].append((r["inicio"], r["fim"]))
    return [{"nome": g["nome"], "evento": g["evento"], "evento_id": g["evento_id"],
             "funcoes": sorted(g["funcoes"]), "sessoes": len(g["sessoes"]),
             "minutos": _minutos_unicos(g["intervalos"])} for g in grupos.values()]


@router.get("/participacoes")
def consultar(evento_id: int | None = None, sessao_id: int | None = None,
              participante: str = Query("", max_length=150),
              tipo: Literal["aluno", "palestrante", "voluntario"] | None = None,
              vinculo: Literal["inscrito", "nao_inscrito", "equipe"] | None = None,
              modalidade: Literal["presencial", "ead", "hibrida"] | None = None,
              presenca: Literal["presente", "ausente", "pendente"] | None = None,
              formato: Literal["json", "csv"] = "json",
              _: models.Usuario = Depends(exigir_organizador), db: Session = Depends(get_db)):
    if evento_id is not None and not db.get(models.Evento, evento_id):
        raise HTTPException(404, "Evento não encontrado")
    if sessao_id is not None:
        sessao = db.get(models.Sessao, sessao_id)
        if not sessao or (evento_id is not None and sessao.evento_id != evento_id):
            raise HTTPException(404, "Sessão não encontrada neste evento")
    itens = participacao.registros(db, evento_id)
    busca = participante.strip().casefold()
    itens = [r for r in itens if
             (sessao_id is None or r["sessao_id"] == sessao_id) and
             (not busca or busca in (r["nome"] + " " + r["email"]).casefold()) and
             (tipo is None or r["tipo"] == tipo) and
             (vinculo is None or r["vinculo"] == vinculo) and
             (modalidade is None or r["modalidade"] == modalidade or modalidade == "ead" and r["modalidade"] == "hibrida") and
             (presenca is None or {"presente": True, "ausente": False, "pendente": None}[presenca] is r["presente"])]
    resumo = dict(registros=len(itens), pessoas=len({r["email"].casefold() for r in itens}),
                  inscricoes=sum(r["vinculo"] == "inscrito" for r in itens),
                  confirmadas=sum(r["vinculo"] == "inscrito" and r["situacao"] == "confirmada" for r in itens),
                  fila=sum(r["situacao"] == "lista_espera" for r in itens),
                  canceladas=sum(r["situacao"] == "cancelada" for r in itens),
                  presentes=sum(r["presente"] is True for r in itens),
                  ausentes=sum(r["presente"] is False for r in itens),
                  pendentes=sum(r["presente"] is None for r in itens),
                  nao_inscritos=sum(r["vinculo"] == "nao_inscrito" for r in itens),
                  ead=sum(r["modalidade"] in ("ead", "hibrida") for r in itens))
    if formato == "csv":
        campos = ["evento", "sessao", "nome", "email", "tipo", "vinculo", "situacao", "presente", "modalidade", "minutos"]
        output = StringIO()
        writer = csv.writer(output, delimiter=";")
        writer.writerow(campos)
        for r in itens:
            valores = []
            for campo in campos:
                valor = str(r[campo]) if r[campo] is not None else ""
                if valor.lstrip().startswith(("=", "+", "-", "@")) or valor.startswith(("\t", "\r", "\n")):
                    valor = "'" + valor
                valores.append(valor)
            writer.writerow(valores)
        return Response("\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="participacoes.csv"'})
    return {"resumo": resumo, "itens": itens}
