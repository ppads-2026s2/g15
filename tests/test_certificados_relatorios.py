"""Integração de certificados e relatórios com os registros da Sprint 4."""
from datetime import timedelta
from io import BytesIO

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app import models as m
from app.tempo import agora
from app.routers.ead import hash_codigo


@pytest.fixture
def cenario(client, criar_participante, session_factory):
    headers, aluno = criar_participante("João da Silva")
    outro_headers, outro = criar_participante("Outra Pessoa")
    with session_factory() as db:
        e = m.Evento(nome="Semana da FCI", data_inicio=agora().date(), data_fim=agora().date())
        espaco = m.Espaco(nome="Auditório", tipo="sala", capacidade=20)
        db.add_all([e, espaco]); db.flush()
        s = m.Sessao(evento_id=e.id, espaco_id=espaco.id, titulo="Segurança e tecnologia",
                     data_hora_inicio=agora() - timedelta(hours=3), data_hora_fim=agora() - timedelta(hours=1))
        db.add(s); db.flush()
        i = m.Inscricao(usuario_id=aluno["id"], sessao_id=s.id, status="confirmada")
        db.add(i); db.flush()
        db.commit()
        return dict(headers=headers, aluno=aluno, outro_headers=outro_headers, outro=outro,
                    evento=e.id, sessao=s.id, inscricao=i.id)


def marcar(client, c, presente=True):
    r = client.post(f"/sessoes/{c['sessao']}/presencas", json={"registros": [{"inscricao_id": c["inscricao"], "presente": presente}]})
    assert r.status_code == 201, r.text


def emitido(client):
    r = client.get('/certificados')
    assert r.status_code == 200, r.text
    return r.json()["itens"][0]


def test_emissao_automatica_idempotente_pdf(client, anonimo, cenario, session_factory):
    marcar(client, cenario)
    c = emitido(client)
    assert c["status"] == "valido"
    assert c["minutos"] == 120
    assert emitido(client)["codigo"] == c["codigo"]
    with session_factory() as db:
        assert len(db.scalars(select(m.Certificado)).all()) == 1
    r = anonimo.get(f"/certificados/{c['id']}/pdf", headers=cenario['headers'])
    assert r.status_code == 200
    assert r.headers['content-type'] == 'application/pdf'
    pdf = PdfReader(BytesIO(r.content))
    assert len(pdf.pages) == 1
    text = ' '.join(pdf.pages[0].extract_text().split())
    for trecho in ['João da Silva', 'Semana da FCI', 'participante', c['codigo'], '2h 00min']:
        assert trecho in text
    assert anonimo.get('/certificados/validar/' + c['codigo']).json()['status'] == 'valido'


def test_permissoes_e_privacidade(client, anonimo, cenario):
    marcar(client, cenario)
    c = emitido(client)
    assert anonimo.get('/certificados').status_code == 401
    assert anonimo.get('/relatorios/participacoes').status_code == 401
    assert anonimo.get('/relatorios/participacoes', headers=cenario['headers']).status_code == 403
    assert anonimo.get('/certificados', headers=cenario['outro_headers']).json()['itens'] == []
    assert anonimo.get(f"/certificados/{c['id']}/pdf", headers=cenario['outro_headers']).status_code == 404
    assert anonimo.get(f"/certificados/{c['id']}/pdf").status_code == 401
    assert anonimo.post(f"/certificados/{c['id']}/revogar", headers=cenario['headers'], json={'motivo': 'Teste de permissão'}).status_code == 403
    assert anonimo.put('/atuacoes', headers=cenario['headers'], json={'usuario_id': cenario['aluno']['id'], 'sessao_id': cenario['sessao'], 'tipo': 'palestrante', 'evidencia': 'teste'}).status_code == 403


@pytest.mark.parametrize('estado', ['sem_presenca', 'ausente', 'cancelada', 'fila', 'futura', 'evento_cancelado'])
def test_inelegibilidade(client, cenario, session_factory, estado):
    if estado != 'sem_presenca':
        marcar(client, cenario, estado != 'ausente')
    with session_factory() as db:
        if estado in ('cancelada', 'fila'):
            db.get(m.Inscricao, cenario['inscricao']).status = 'cancelada' if estado == 'cancelada' else 'lista_espera'
        if estado == 'futura':
            db.get(m.Sessao, cenario['sessao']).data_hora_fim = agora() + timedelta(hours=1)
        if estado == 'evento_cancelado':
            db.get(m.Evento, cenario['evento']).status = 'cancelado'
        db.commit()
    r = client.get('/certificados').json()
    assert not r['itens']
    assert r['pendencias'][0]['motivo']


def test_correcao_presenca_invalida_documento(client, cenario, session_factory):
    marcar(client, cenario)
    c = emitido(client)
    with session_factory() as db:
        p = db.scalar(select(m.Presenca))
        pid = p.id
    r = client.put(f'/presencas/{pid}', json={'presente': False, 'motivo': 'Registro incorreto', 'observacao': ''})
    assert r.status_code == 200, r.text
    assert emitido(client)['status'] == 'inelegivel'
    assert client.get(f"/certificados/{c['id']}/pdf").status_code == 409
    assert client.get('/certificados/validar/' + c['codigo']).json()['status'] == 'inelegivel'


def test_revogacao_persistente_e_auditavel(client, cenario, session_factory):
    marcar(client, cenario)
    c = emitido(client)
    assert client.post(f"/certificados/{c['id']}/revogar", json={'motivo': 'Emissão indevida'}).status_code == 200
    assert emitido(client)['status'] == 'revogado'
    assert client.get(f"/certificados/{c['id']}/pdf").status_code == 409
    with session_factory() as db:
        registro = db.get(m.Certificado, c['id'])
        assert registro.revogado_por_id
        assert registro.motivo_revogacao == 'Emissão indevida'


@pytest.mark.parametrize('tipo, texto', [('palestrante', 'palestrante'), ('voluntario', 'voluntário')])
def test_modelos_de_atuacao(client, cenario, tipo, texto):
    payload = dict(usuario_id=cenario['aluno']['id'], sessao_id=cenario['sessao'], tipo=tipo,
                   confirmada=True, evidencia='Atuação confirmada pelo organizador responsável')
    assert client.put('/atuacoes', json=payload).status_code == 200
    assert client.put('/atuacoes', json=payload).status_code == 200
    assert len(client.get('/atuacoes').json()) == 1
    c = emitido(client)
    r = client.get(f"/certificados/{c['id']}/pdf")
    assert texto in PdfReader(BytesIO(r.content)).pages[0].extract_text()
    payload['confirmada'] = False
    assert client.put('/atuacoes', json=payload).status_code == 200
    assert emitido(client)['status'] == 'inelegivel'


def test_ead_integrado_ao_certificado_e_relatorio(client, anonimo, cenario, session_factory):
    with session_factory() as db:
        db.add(m.CodigoEad(sessao_id=cenario['sessao'], codigo_hash=hash_codigo('ABCD'), youtube_url='https://youtu.be/abc',
                         abre_em=agora()-timedelta(hours=1), fecha_em=agora()+timedelta(hours=1)))
        db.commit()
    r = anonimo.post(f"/ead/sessoes/{cenario['sessao']}/validar", headers=cenario['headers'], json={'codigo': 'ABCD'})
    assert r.status_code == 201, r.text
    c = anonimo.get('/certificados', headers=cenario['headers']).json()['itens'][0]
    assert c['status'] == 'valido'
    r = client.get('/relatorios/participacoes?modalidade=ead').json()
    assert r['resumo']['ead'] == 1
    assert r['resumo']['presentes'] == 1
    marcar(client, cenario)
    r = client.get('/relatorios/participacoes?modalidade=ead').json()
    assert r['resumo']['registros'] == 1
    assert r['itens'][0]['modalidade'] == 'hibrida'
    assert len(client.get('/certificados').json()['itens']) == 1


def test_presenciais_com_e_sem_sessao(client, cenario):
    for nome, email, sid in [('Pessoa no dia', 'dia@example.com', cenario['sessao']), ('Pessoa geral', 'geral@example.com', None)]:
        r = client.post('/participantes-presenciais', json={'evento_id': cenario['evento'], 'sessao_id': sid, 'nome': nome, 'email': email})
        assert r.status_code == 201, r.text
    data = client.get('/certificados').json()
    assert len(data['itens']) == 1
    assert data['itens'][0]['nome'] == 'Pessoa no dia'
    assert any('Sem sessão' in r['motivo'] for r in data['pendencias'])
    r = client.get('/relatorios/participacoes?vinculo=nao_inscrito').json()
    assert r['resumo']['presentes'] == 2


def test_filtros_resumos_csv(client, cenario):
    marcar(client, cenario)
    r = client.get(f"/relatorios/participacoes?evento_id={cenario['evento']}&sessao_id={cenario['sessao']}&participante=JOÃO&tipo=aluno&presenca=presente").json()
    assert r['resumo']['pessoas'] == 1
    assert r['resumo']['inscricoes'] == 1
    assert r['resumo']['confirmadas'] == 1
    assert client.get('/relatorios/participacoes?participante=ninguem').json()['resumo']['registros'] == 0
    assert client.get('/relatorios/participacoes?evento_id=999').status_code == 404
    assert client.get('/relatorios/participacoes?sessao_id=999').status_code == 404
    assert client.get('/relatorios/participacoes?modalidade=invalida').status_code == 422
    r = client.get('/relatorios/participacoes?formato=csv')
    assert r.status_code == 200
    assert 'attachment' in r.headers['content-disposition']
    assert 'João da Silva' in r.text
    assert 'senha' not in r.text


def test_csv_formula_protegida(client, cenario, session_factory):
    with session_factory() as db:
        db.get(m.Usuario, cenario['aluno']['id']).nome = '=HYPERLINK("x")'
        db.commit()
    assert "'=HYPERLINK" in client.get('/relatorios/participacoes?formato=csv').text


def test_dados_alterados_nao_mudam_pdf_emitido(client, cenario, session_factory):
    marcar(client, cenario)
    c = emitido(client)
    with session_factory() as db:
        db.get(m.Sessao, cenario['sessao']).titulo = 'Título alterado'
        db.commit()
    assert emitido(client)['status'] == 'dados_alterados'
    assert client.get(f"/certificados/{c['id']}/pdf").status_code == 409


def test_atuacao_invalida(client, cenario, session_factory):
    payload = dict(usuario_id=cenario['aluno']['id'], sessao_id=cenario['sessao'], tipo='voluntario', confirmada=True, evidencia='Atuação validada')
    with session_factory() as db:
        db.get(m.Sessao, cenario['sessao']).data_hora_fim = agora()+timedelta(hours=1)
        db.commit()
    assert client.put('/atuacoes', json=payload).status_code == 409
    payload['tipo'] = 'administrador'
    assert client.put('/atuacoes', json=payload).status_code == 422


def test_frontend_integrado(client):
    html = client.get('/').text
    for nome in ['certificadosView', 'relatoriosView', 'eadView', 'revokeCertificateDialog']:
        assert f'id="{nome}"' in html
    assert '/static/certificados-relatorios.js' in html
    assert client.get('/static/certificados-relatorios.js').status_code == 200


def test_excluir_sessao_preserva_documento_e_invalida_origem(client, cenario, session_factory):
    assert client.put('/atuacoes', json=dict(usuario_id=cenario['aluno']['id'], sessao_id=cenario['sessao'],
                      tipo='palestrante', confirmada=True, evidencia='Palestra confirmada')).status_code == 200
    c = emitido(client)
    assert client.delete(f"/sessoes/{cenario['sessao']}").status_code == 204
    assert client.get('/certificados/validar/' + c['codigo']).json()['status'] == 'inelegivel'
    assert client.get('/relatorios/participacoes').json()['resumo']['registros'] == 0
    with session_factory() as db:
        assert not db.scalars(select(m.Atuacao)).all()
        assert db.get(m.Certificado, c['id']) is not None
