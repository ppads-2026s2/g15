"""Regressões dos requisitos de capacidade, disponibilidade e check-in."""
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app import models as m, crud_presencas
from app.routers import operacao
from app.tempo import agora
from test_sprint3 import criar_espaco, criar_evento, criar_sessao, inscrever, cancelar


@pytest.fixture
def cena(client, anonimo, criar_participante):
    space = criar_espaco(client, capacidade=3)
    event = criar_evento(client)
    sessao = criar_sessao(client, event, space, capacidade=2)
    headers, aluno = criar_participante()
    r = inscrever(anonimo, headers, sessao)
    assert r.status_code == 201
    return dict(space=space,event=event,sessao=sessao,headers=headers,aluno=aluno,inscricao=r.json())


def abrir(cena, monkeypatch):
    momento = datetime.fromisoformat(cena['sessao']['data_hora_inicio']) + timedelta(minutes=5)
    monkeypatch.setattr(crud_presencas, 'agora', lambda: momento)
    monkeypatch.setattr(operacao, 'agora', lambda: momento)


def credencial(anonimo, cena):
    r = anonimo.get(f"/inscricoes/{cena['inscricao']['id']}/checkin",headers=cena['headers'])
    assert r.status_code == 200, r.text
    return r.json()


def test_capacidade_acima_do_espaco(client):
    space=criar_espaco(client,capacidade=2); event=criar_evento(client)
    inicio=agora()+timedelta(days=10)
    r=client.post('/sessoes',json=dict(evento_id=event['id'],espaco_id=space['id'],titulo='Lotação',capacidade_prevista=3,data_hora_inicio=inicio.isoformat(),data_hora_fim=(inicio+timedelta(hours=1)).isoformat()))
    assert r.status_code == 409
    assert client.get('/sessoes').json() == []


def test_reducao_de_sala_e_vagas_preserva_ocupacao(client,anonimo,criar_participante,cena):
    headers,_=criar_participante()
    assert inscrever(anonimo,headers,cena['sessao']).json()['status']=='confirmada'
    sid=cena['sessao']['id']
    assert client.put(f'/sessoes/{sid}',json={'capacidade_prevista':1}).status_code==409
    assert client.put(f"/espacos/{cena['space']['id']}",json={'capacidade':1}).status_code==409
    assert client.get(f'/sessoes/{sid}').json()['capacidade_total']==2


@pytest.mark.parametrize('payload',[{'data_hora_fim':None},{'data_hora_inicio':'2099-01-01T10:00:00'},{'espaco_id':9999},{'titulo':None}])
def test_atualizacoes_invalidas_nao_geram_500(client,cena,payload):
    assert client.put(f"/sessoes/{cena['sessao']['id']}",json=payload).status_code==409


def test_disponibilidade_ignora_reservados_e_respeita_capacidade(client,cena):
    s=cena['sessao']; params={'inicio':s['data_hora_inicio'],'fim':s['data_hora_fim'],'capacidade':1}
    assert client.get('/disponibilidade',params=params).json()==[]
    outro=criar_espaco(client,nome='Sala livre',capacidade=10)
    assert [p['id'] for p in client.get('/disponibilidade',params=params).json()]==[outro['id']]
    params['capacidade']=11
    assert client.get('/disponibilidade',params=params).json()==[]
    params['fim']=params['inicio']
    assert client.get('/disponibilidade',params=params).status_code==422


def test_bloqueios_impedem_reserva_e_podem_ser_liberados(client,cena):
    start=datetime.fromisoformat(cena['sessao']['data_hora_fim'])+timedelta(hours=1)
    dados={'inicio':start.isoformat(),'fim':(start+timedelta(hours=2)).isoformat(),'motivo':'Manutenção'}
    base=f"/espacos/{cena['space']['id']}/bloqueios"
    r=client.post(base,json=dados); assert r.status_code==201,r.text
    assert client.post(base,json=dados).status_code==409
    assert len(client.get(base).json())==1
    assert client.get('/disponibilidade',params={k:v for k,v in dados.items() if k!='motivo'}).json()==[]
    payload={'evento_id':cena['event']['id'],'espaco_id':cena['space']['id'],'titulo':'Bloqueado','data_hora_inicio':dados['inicio'],'data_hora_fim':dados['fim']}
    assert client.post('/sessoes',json=payload).status_code==409
    assert client.delete('/bloqueios/'+str(r.json()['id'])).status_code==204
    assert client.post('/sessoes',json=payload).status_code==201


def test_bloqueio_nao_sobrepoe_sessao(client,cena):
    s=cena['sessao']
    assert client.post(f"/espacos/{cena['space']['id']}/bloqueios",json={'inicio':s['data_hora_inicio'],'fim':s['data_hora_fim'],'motivo':'Outra reserva'}).status_code==409


def test_operacoes_da_agenda_exigem_organizador(anonimo,cena):
    params={'inicio':cena['sessao']['data_hora_inicio'],'fim':cena['sessao']['data_hora_fim']}
    assert anonimo.get('/disponibilidade',params=params).status_code==401
    assert anonimo.get('/disponibilidade',params=params,headers=cena['headers']).status_code==403
    assert anonimo.get(f"/espacos/{cena['space']['id']}/bloqueios",headers=cena['headers']).status_code==403


def test_checkin_unico_persistente_e_integrado_a_presenca(client,anonimo,cena,monkeypatch,session_factory):
    c=credencial(anonimo,cena)
    assert c==credencial(anonimo,cena)
    assert len(c['codigo'])==32 and not c['utilizado']
    abrir(cena,monkeypatch)
    body={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}
    assert client.post('/checkins',json=body).status_code==201
    assert client.post('/checkins',json=body).status_code==409
    assert credencial(anonimo,cena)['utilizado']
    with session_factory() as db:
        p=db.scalar(select(m.Presenca).where(m.Presenca.inscricao_id==cena['inscricao']['id']))
        assert p.presente and p.registrada_por_id
        assert db.get(m.CredencialCheckin,cena['inscricao']['id']).utilizado_em


def test_checkin_incorreto_e_fora_da_janela_nao_consumem_codigo(client,anonimo,cena,session_factory):
    c=credencial(anonimo,cena)
    assert client.post('/checkins',json={'sessao_id':999,'codigo':c['codigo']}).status_code==409
    assert client.post('/checkins',json={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}).status_code==409
    assert client.post('/checkins',json={'sessao_id':cena['sessao']['id'],'codigo':'0'*32}).status_code==404
    with session_factory() as db: assert db.get(m.CredencialCheckin,cena['inscricao']['id']).utilizado_em is None


def test_checkin_privado_e_nao_autodeclarado(client,anonimo,cena,criar_participante):
    h,_=criar_participante(); path=f"/inscricoes/{cena['inscricao']['id']}/checkin"
    assert anonimo.get(path).status_code==401
    assert anonimo.get(path,headers=h).status_code==404
    c=credencial(anonimo,cena)
    assert anonimo.post('/checkins',headers=cena['headers'],json={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}).status_code==403


def test_cancelamento_revoga_codigo_e_reinscricao_renova(client,anonimo,cena):
    c=credencial(anonimo,cena)
    assert cancelar(anonimo,cena['headers'],cena['sessao']).status_code==200
    assert anonimo.get(f"/inscricoes/{cena['inscricao']['id']}/checkin",headers=cena['headers']).status_code==409
    assert client.post('/checkins',json={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}).status_code==404
    assert inscrever(anonimo,cena['headers'],cena['sessao']).status_code==201
    assert credencial(anonimo,cena)['codigo']!=c['codigo']


def test_checkin_em_evento_cancelado_e_recusado(client,anonimo,cena,monkeypatch):
    c=credencial(anonimo,cena); abrir(cena,monkeypatch)
    client.put(f"/eventos/{cena['event']['id']}",json={'status':'cancelado'})
    assert client.post('/checkins',json={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}).status_code==409


def test_presenca_manual_impede_reuso_e_cancelamento_retroativo(client,anonimo,cena,monkeypatch):
    c=credencial(anonimo,cena); abrir(cena,monkeypatch)
    r=client.post(f"/sessoes/{cena['sessao']['id']}/presencas",json={'registros':[{'inscricao_id':cena['inscricao']['id'],'presente':True}]})
    assert r.status_code==201
    assert client.post('/checkins',json={'sessao_id':cena['sessao']['id'],'codigo':c['codigo']}).status_code==409
    assert client.delete(f"/inscricoes/{cena['inscricao']['id']}").status_code==409


def test_walkin_respeita_lotacao_e_ocupa_vaga(client,anonimo,cena,criar_participante):
    r=client.post('/participantes-presenciais',json={'evento_id':cena['event']['id'],'sessao_id':cena['sessao']['id'],'nome':'Visitante','email':'visita@example.com'})
    assert r.status_code==201
    r=client.post('/participantes-presenciais',json={'evento_id':cena['event']['id'],'sessao_id':cena['sessao']['id'],'nome':'Visitante dois','email':'visita2@example.com'})
    assert r.status_code==409
    headers,_=criar_participante()
    assert inscrever(anonimo,headers,cena['sessao']).json()['status']=='lista_espera'
    assert client.get(f"/sessoes/{cena['sessao']['id']}").json()['vagas_disponiveis']==0


def test_horas_validadas_nao_duplicam_papeis_na_mesma_sessao(client,anonimo,cena,session_factory):
    with session_factory() as db:
        s=db.get(m.Sessao,cena['sessao']['id'])
        s.data_hora_inicio=agora()-timedelta(hours=3);s.data_hora_fim=agora()-timedelta(hours=1)
        db.add(m.Presenca(inscricao_id=cena['inscricao']['id'],presente=True))
        db.add(m.Atuacao(usuario_id=cena['aluno']['id'],sessao_id=s.id,tipo='voluntario',confirmada=True,evidencia='Apoio validado',registrada_por_id=1));db.commit()
    r=anonimo.get('/relatorios/horas',headers=cena['headers'])
    assert r.status_code==200
    assert r.json()[0]['minutos']==120
    assert r.json()[0]['funcoes']==['aluno','voluntario']
    assert anonimo.get('/relatorios/horas').status_code==401


def test_horas_nao_expoem_outro_usuario(client,anonimo,cena,criar_participante):
    h,_=criar_participante()
    assert anonimo.get('/relatorios/horas',headers=h).json()==[]


def test_interface_operacional_e_arquivos_servidos(client):
    html=client.get('/').text
    for anchor in ['checkinDialog','checkinForm','availabilityForm','blockForm','hoursResults']:
        assert f'id="{anchor}"' in html
    assert client.get('/static/operacao.js').status_code==200
