from datetime import datetime, date
from sqlalchemy import (
    BigInteger,
    LargeBinary,
    String,
    Integer,
    Boolean,
    Text,
    Date,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.tempo import agora

# Papéis de usuário
PAPEL_ORGANIZADOR = "organizador"
PAPEL_PARTICIPANTE = "participante"
PAPEL_VOLUNTARIO = "voluntario"

# Status de inscrição
STATUS_CONFIRMADA = "confirmada"
STATUS_LISTA_ESPERA = "lista_espera"
STATUS_CANCELADA = "cancelada"


class CodigoEad(Base):
    __tablename__ = "codigos_ead"
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessoes.id", ondelete="CASCADE"), primary_key=True)
    codigo_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    youtube_url: Mapped[str] = mapped_column(String(500), nullable=False)
    abre_em: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fecha_em: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    sessao: Mapped["Sessao"] = relationship(back_populates="codigo_ead")


class ValidacaoEad(Base):
    __tablename__ = "validacoes_ead"
    __table_args__ = (UniqueConstraint("usuario_id", "sessao_id", name="uq_ead_aluno_sessao"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessoes.id", ondelete="CASCADE"), nullable=False)
    validada_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    usuario: Mapped["Usuario"] = relationship()
    sessao: Mapped["Sessao"] = relationship(back_populates="validacoes_ead")


class Atuacao(Base):
    """Atuação de palestrante/voluntário atestada pelo organizador."""
    __tablename__ = "atuacoes"
    __table_args__ = (UniqueConstraint("usuario_id", "sessao_id", "tipo", name="uq_atuacao"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    sessao_id: Mapped[int] = mapped_column(ForeignKey("sessoes.id", ondelete="CASCADE"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmada: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidencia: Mapped[str] = mapped_column(String(500), nullable=False)
    registrada_por_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    atualizada_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    usuario: Mapped["Usuario"] = relationship(foreign_keys=[usuario_id])
    sessao: Mapped["Sessao"] = relationship(back_populates="atuacoes")


class Certificado(Base):
    """Documento idempotente com dados congelados e origem revalidável."""
    __tablename__ = "certificados"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    origem: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evento_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sessao_id: Mapped[int] = mapped_column(Integer, nullable=False)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    evento: Mapped[str] = mapped_column(String(150), nullable=False)
    sessao: Mapped[str] = mapped_column(String(150), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    minutos: Mapped[int] = mapped_column(Integer, nullable=False)
    inicio: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fim: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    emitido_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    motivo_revogacao: Mapped[str | None] = mapped_column(String(300), nullable=True)
    revogado_por_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Espaco(Base):
    __tablename__ = "espacos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    capacidade: Mapped[int] = mapped_column(Integer, nullable=False)
    localizacao: Mapped[str | None] = mapped_column(String(150), nullable=True)
    recursos: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    sessoes: Mapped[list["Sessao"]] = relationship(back_populates="espaco")
    bloqueios: Mapped[list["BloqueioEspaco"]] = relationship(cascade="all, delete-orphan")


class BloqueioEspaco(Base):
    __tablename__ = "bloqueios_espacos"
    id: Mapped[int] = mapped_column(primary_key=True)
    espaco_id: Mapped[int] = mapped_column(ForeignKey("espacos.id", ondelete="CASCADE"), nullable=False)
    inicio: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    fim: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    motivo: Mapped[str] = mapped_column(String(300), nullable=False)


class Evento(Base):
    __tablename__ = "eventos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    data_fim: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="planejado", nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    sessoes: Mapped[list["Sessao"]] = relationship(
        back_populates="evento", cascade="all, delete-orphan"
    )
    materiais: Mapped[list["Material"]] = relationship(
        back_populates="evento", cascade="all, delete-orphan"
    )


class Sessao(Base):
    __tablename__ = "sessoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(ForeignKey("eventos.id", ondelete="CASCADE"))
    espaco_id: Mapped[int] = mapped_column(ForeignKey("espacos.id", ondelete="RESTRICT"))
    titulo: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    tipo: Mapped[str | None] = mapped_column(String(50), nullable=True)
    responsavel: Mapped[str | None] = mapped_column(String(120), nullable=True)
    capacidade_prevista: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_hora_inicio: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    data_hora_fim: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    evento: Mapped["Evento"] = relationship(back_populates="sessoes")
    espaco: Mapped["Espaco"] = relationship(back_populates="sessoes")
    inscricoes: Mapped[list["Inscricao"]] = relationship(
        back_populates="sessao", cascade="all, delete-orphan"
    )
    # Sem cascade de exclusão: ao remover a sessão, o material continua no
    # evento e apenas perde o vínculo com ela (sessao_id vira NULL).
    materiais: Mapped[list["Material"]] = relationship(back_populates="sessao")
    codigo_ead: Mapped["CodigoEad | None"] = relationship(back_populates="sessao", cascade="all, delete-orphan")
    validacoes_ead: Mapped[list["ValidacaoEad"]] = relationship(back_populates="sessao", cascade="all, delete-orphan")
    atuacoes: Mapped[list["Atuacao"]] = relationship(back_populates="sessao", cascade="all, delete-orphan")


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    papel: Mapped[str] = mapped_column(
        String(20), default=PAPEL_PARTICIPANTE, nullable=False
    )
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    inscricoes: Mapped[list["Inscricao"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )


class Inscricao(Base):
    """
    Inscrição de um usuário em uma sessão.

    Existe no máximo UMA linha por (usuario, sessao) — garantido pela
    constraint única. Cancelar não apaga a linha: muda o status para
    "cancelada". Se o usuário se inscrever de novo, a mesma linha é
    reativada (com `entrou_em` renovado, ou seja, ele volta ao fim da fila).
    """

    __tablename__ = "inscricoes"
    __table_args__ = (
        UniqueConstraint("usuario_id", "sessao_id", name="uq_inscricao_usuario_sessao"),
        Index("idx_inscricoes_sessao_status", "sessao_id", "status", "entrou_em"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    sessao_id: Mapped[int] = mapped_column(
        ForeignKey("sessoes.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default=STATUS_CONFIRMADA, nullable=False
    )
    # Momento em que entrou (ou reentrou) na sessão; define a ordem da fila.
    entrou_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    promovida_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelada_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    usuario: Mapped["Usuario"] = relationship(back_populates="inscricoes")
    sessao: Mapped["Sessao"] = relationship(back_populates="inscricoes")
    credencial: Mapped["CredencialCheckin | None"] = relationship(cascade="all, delete-orphan")


class CredencialCheckin(Base):
    """Identificador aleatório, revogável e de uso único por inscrição."""
    __tablename__ = "credenciais_checkin"
    inscricao_id: Mapped[int] = mapped_column(ForeignKey("inscricoes.id", ondelete="CASCADE"), primary_key=True)
    codigo: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    utilizado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


# --------------------------------------------------------------------------
# Sprint 4: gestão de presença
# --------------------------------------------------------------------------
class Presenca(Base):
    """
    Registro de presença de UMA inscrição confirmada.

    Existe no máximo um registro por inscrição (inscricao_id é único). Como a
    inscrição pertence a uma sessão, e a sessão a um evento, a presença fica
    sempre vinculada ao evento correto: inscrição -> sessão -> evento.
    Corrigir não cria outro registro: atualiza este e guarda quem corrigiu,
    quando e por quê.
    """

    __tablename__ = "presencas"

    id: Mapped[int] = mapped_column(primary_key=True)
    inscricao_id: Mapped[int] = mapped_column(
        ForeignKey("inscricoes.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    presente: Mapped[bool] = mapped_column(Boolean, nullable=False)
    observacao: Mapped[str | None] = mapped_column(String(500), nullable=True)
    registrada_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    registrada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    atualizada_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    atualizada_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    motivo_correcao: Mapped[str | None] = mapped_column(String(300), nullable=True)

    inscricao: Mapped["Inscricao"] = relationship()


# --------------------------------------------------------------------------
# Materiais dos eventos: envio, armazenamento e publicação de arquivos
# --------------------------------------------------------------------------
class Material(Base):
    """
    Arquivo (foto, slide ou documento) enviado para um evento.

    O arquivo físico fica em `<UPLOAD_DIR>/eventos/<evento_id>/<nome_armazenado>`;
    a tabela guarda os metadados e `MaterialArquivo` preserva o conteúdo no banco. O nome gravado em disco é gerado pelo
    servidor (nunca o nome enviado), o que impede colisões e path traversal.
    Todo material nasce como rascunho (`publicado=False`): só o organizador o
    enxerga até que seja publicado.
    """

    __tablename__ = "materiais"
    __table_args__ = (Index("idx_materiais_evento_publicado", "evento_id", "publicado"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(
        ForeignKey("eventos.id", ondelete="CASCADE"), nullable=False
    )
    sessao_id: Mapped[int | None] = mapped_column(
        ForeignKey("sessoes.id", ondelete="SET NULL"), nullable=True
    )
    titulo: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    categoria: Mapped[str] = mapped_column(String(20), nullable=False)
    nome_original: Mapped[str] = mapped_column(String(255), nullable=False)
    nome_armazenado: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    tipo_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    publicado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    publicado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    enviado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)

    evento: Mapped["Evento"] = relationship(back_populates="materiais")
    sessao: Mapped["Sessao | None"] = relationship(back_populates="materiais")
    enviado_por: Mapped["Usuario | None"] = relationship()
    arquivo: Mapped["MaterialArquivo | None"] = relationship(back_populates="material", cascade="all, delete-orphan")


class MaterialArquivo(Base):
    """Conteúdo persistente, separado dos metadados para evitar leituras desnecessárias."""
    __tablename__ = "materiais_arquivos"
    material_id: Mapped[int] = mapped_column(ForeignKey("materiais.id", ondelete="CASCADE"), primary_key=True)
    conteudo: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    material: Mapped["Material"] = relationship(back_populates="arquivo")


# --------------------------------------------------------------------------
# Sprint 4: participantes presenciais (sem inscrição prévia)
# --------------------------------------------------------------------------
class ParticipantePresencial(Base):
    """
    Pessoa que entrou no evento SEM inscrição prévia e foi cadastrada no dia.

    Fica numa tabela própria, separada de `inscricoes`, para que inscritos e
    não inscritos nunca se misturem. Está sempre associada a um evento (e,
    opcionalmente, a uma sessão desse evento).

    Duplicidade: o e-mail é guardado em minúsculas e o documento (RA/CPF) só
    com letras e números; as constraints únicas por evento são a trava final.
    """

    __tablename__ = "participantes_presenciais"
    __table_args__ = (
        UniqueConstraint("evento_id", "email", name="uq_presencial_evento_email"),
        UniqueConstraint("evento_id", "documento", name="uq_presencial_evento_documento"),
        Index("idx_presenciais_evento", "evento_id", "sessao_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(
        ForeignKey("eventos.id", ondelete="CASCADE"), nullable=False
    )
    sessao_id: Mapped[int | None] = mapped_column(
        ForeignKey("sessoes.id", ondelete="SET NULL"), nullable=True
    )
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(150), nullable=False)
    documento: Mapped[str | None] = mapped_column(String(30), nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    registrado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, nullable=False)
    registrado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )

    evento: Mapped["Evento"] = relationship()
    sessao: Mapped["Sessao | None"] = relationship()
