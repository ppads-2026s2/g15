import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/auditorio_inteligente",
)

engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def atualizar_perfis(bind):
    """Compatibiliza bancos PostgreSQL criados pelo script inicial de dois perfis."""
    if bind.dialect.name != "postgresql":
        return
    with bind.begin() as conexao:
        definicao = conexao.scalar(text(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'usuarios'::regclass "
            "AND conname = 'usuarios_papel_check' AND contype = 'c'"
        ))
        if definicao and "'voluntario'" not in definicao:
            conexao.execute(text("ALTER TABLE usuarios DROP CONSTRAINT IF EXISTS usuarios_papel_check"))
            conexao.execute(text(
                "ALTER TABLE usuarios ADD CONSTRAINT usuarios_papel_check "
                "CHECK (papel IN ('organizador', 'participante', 'voluntario'))"
            ))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
