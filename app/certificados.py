"""Emissão idempotente e PDF dos três modelos de certificado."""
from io import BytesIO
from uuid import uuid4
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import models as m, participacao


def sincronizar(db, usuario_id=None, evento_id=None):
    """Emite automaticamente ao consultar, sem duplicar emissões concorrentes."""
    fontes = participacao.registros(db, evento_id)
    existentes = {c.origem for c in db.scalars(select(m.Certificado))}
    for r in fontes:
        if not r["elegivel"] or r["minutos"] < 1 or r["origem"] in existentes:
            continue
        if usuario_id is not None and r["usuario_id"] != usuario_id:
            continue
        campos = {k: r[k] for k in ("origem", "usuario_id", "evento_id", "sessao_id", "nome", "evento", "sessao", "tipo", "minutos", "inicio", "fim")}
        try:
            with db.begin_nested():
                db.add(m.Certificado(codigo=str(uuid4()), **campos))
                db.flush()
        except IntegrityError:
            pass
    db.commit()
    return fontes


def situacao(certificado, fontes):
    if certificado.revogado_em:
        return "revogado"
    r = fontes.get(certificado.origem)
    if not r or not r["elegivel"]:
        return "inelegivel"
    campos = ("nome", "evento", "sessao", "tipo", "minutos", "inicio", "fim", "evento_id", "sessao_id", "usuario_id")
    return "valido" if all(getattr(certificado, k) == r[k] for k in campos) else "dados_alterados"


def detalhes(c, fontes):
    return dict(id=c.id, codigo=c.codigo, nome=c.nome, evento=c.evento, sessao=c.sessao,
                evento_id=c.evento_id, sessao_id=c.sessao_id, tipo=c.tipo, minutos=c.minutos,
                emitido_em=c.emitido_em, status=situacao(c, fontes), motivo_revogacao=c.motivo_revogacao)


def pdf(c):
    output = BytesIO()
    largura, altura = landscape(A4)
    canvas = Canvas(output, pagesize=(largura, altura))
    canvas.setTitle("Certificado de participação")
    canvas.setAuthor("Auditório Inteligente")
    vermelho = colors.HexColor("#e3052e")
    canvas.setFillColor(vermelho)
    canvas.rect(0, altura - 18, largura, 18, fill=1, stroke=0)
    canvas.setStrokeColor(vermelho)
    canvas.rect(28, 28, largura - 56, altura - 56, fill=0)

    def paragrafo(texto, y, size, color=colors.HexColor("#242424")):
        p = Paragraph(texto, ParagraphStyle("certificado", fontName="Helvetica", fontSize=size,
                      leading=size * 1.4, textColor=color, alignment=TA_CENTER))
        _, h = p.wrap(largura - 130, altura)
        p.drawOn(canvas, 65, y - h)
        return y - h

    y = paragrafo("MACKENZIE | AUDITÓRIO INTELIGENTE", altura - 60, 13, vermelho)
    y = paragrafo("CERTIFICADO", y - 25, 32, vermelho)
    papel = {"aluno": "participante", "palestrante": "palestrante", "voluntario": "voluntário"}[c.tipo]
    y = paragrafo(f"Certificamos que <b>{escape(c.nome)}</b>", y - 24, 21)
    y = paragrafo(f"participou como <b>{papel}</b> da atividade <b>{escape(c.sessao)}</b>, "
                 f"integrante do evento <b>{escape(c.evento)}</b>.", y - 18, 16)
    y = paragrafo(f"Período: {c.inicio:%d/%m/%Y %H:%M} a {c.fim:%d/%m/%Y %H:%M}<br/>"
                 f"Carga horária: {c.minutos // 60}h {c.minutos % 60:02d}min", y - 18, 13)
    paragrafo(f"Emitido em {c.emitido_em:%d/%m/%Y}<br/>Código de autenticidade: {c.codigo}<br/>"
              "Valide o código na área Certificados do sistema.", min(y - 22, 125), 10)
    canvas.showPage()
    canvas.save()
    return output.getvalue()
