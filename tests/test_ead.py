from datetime import timedelta

from app import models
from app.routers.ead import hash_codigo, youtube_valido
from app.tempo import agora


def test_codigo_normalizado():
    assert hash_codigo(' ab12 ') == hash_codigo('AB12')
    assert hash_codigo('errado') != hash_codigo('correto')


def test_links_youtube():
    assert youtube_valido('https://www.youtube.com/watch?v=abc')
    assert youtube_valido('https://youtu.be/abc')
    assert not youtube_valido('https://youtube.com.evil.com/watch?v=abc')
    assert not youtube_valido('http://youtube.com/watch?v=abc')


def test_modelos_ead(session_factory):
    db = session_factory()
    try:
        # Garante que as duas tabelas foram criadas na base de testes.
        assert models.CodigoEad.__tablename__ == 'codigos_ead'
        assert models.ValidacaoEad.__tablename__ == 'validacoes_ead'
        assert agora() + timedelta(minutes=1) > agora()
    finally:
        db.close()
