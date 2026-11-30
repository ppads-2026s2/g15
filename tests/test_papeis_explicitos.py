"""Perfis pessoais não concedem privilégios administrativos nem horas automáticas."""
from test_sprint3 import criar_espaco, criar_evento, criar_sessao


def voluntario(anonimo):
    body={'nome':'Voluntário teste','email':'voluntario@example.com','senha':'SenhaTeste123!','perfil':'voluntario'}
    r=anonimo.post('/auth/registro',json=body)
    assert r.status_code==201,r.text
    assert r.json()['papel']=='voluntario'
    login=anonimo.post('/auth/login',json={'email':body['email'],'senha':body['senha']}).json()
    return {'Authorization':'Bearer '+login['access_token']},r.json()


def test_voluntario_acessa_apenas_suas_funcoes(client,anonimo):
    h,u=voluntario(anonimo)
    assert anonimo.get('/auth/me',headers=h).json()['papel']=='voluntario'
    assert anonimo.get('/inscricoes/minhas',headers=h).status_code==200
    assert anonimo.get('/ead/minhas',headers=h).status_code==200
    assert anonimo.get('/certificados',headers=h).json()['itens']==[]
    assert anonimo.get('/relatorios/horas',headers=h).json()==[]
    for path in ['/auth/usuarios','/relatorios/participacoes','/atuacoes']:
        assert anonimo.get(path,headers=h).status_code==403
    assert anonimo.post('/eventos',headers=h,json={}).status_code==403
    assert anonimo.patch(f"/auth/usuarios/{u['id']}/perfil",headers=h,json={'papel':'organizador'}).status_code==403


def test_voluntario_pode_reservar_atividade_sem_credito_automatico(client,anonimo):
    h,_=voluntario(anonimo)
    s=criar_sessao(client,criar_evento(client),criar_espaco(client))
    r=anonimo.post(f"/sessoes/{s['id']}/inscricao",headers=h)
    assert r.status_code==201,r.text
    assert anonimo.get('/relatorios/horas',headers=h).json()==[]


def test_publico_nao_escolhe_coordenador(anonimo):
    r=anonimo.post('/auth/registro',json={'nome':'Tentativa','email':'tentativa@example.com','senha':'SenhaTeste123!','perfil':'coordenador'})
    assert r.status_code==422


def test_coordenador_altera_perfil_sem_invalidar_identidade(client,anonimo,criar_participante):
    h,u=criar_participante()
    r=client.patch(f"/auth/usuarios/{u['id']}/perfil",json={'papel':'voluntario'})
    assert r.status_code==200
    assert anonimo.get('/auth/me',headers=h).json()['papel']=='voluntario'
    assert client.patch(f"/auth/usuarios/{u['id']}/perfil",json={'papel':'participante'}).status_code==200


def test_formulario_oferece_aluno_e_voluntario(client):
    html=client.get('/login').text
    assert 'value="aluno"' in html and 'value="voluntario"' in html
    assert 'value="coordenador"' not in html
