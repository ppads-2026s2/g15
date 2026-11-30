import re
from datetime import datetime, date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

StatusInscricao = Literal["confirmada", "lista_espera", "cancelada"]


# --------------------------------------------------------------------------
# Espaços
# --------------------------------------------------------------------------
class EspacoBase(BaseModel):
    nome: str
    tipo: str
    capacidade: int
    localizacao: str | None = None
    recursos: str | None = None
    ativo: bool = True

    @field_validator("capacidade")
    @classmethod
    def capacidade_positiva(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("capacidade deve ser maior que zero")
        return v


class EspacoCreate(EspacoBase):
    pass


class EspacoUpdate(BaseModel):
    nome: str | None = None
    tipo: str | None = None
    capacidade: int | None = None
    localizacao: str | None = None
    recursos: str | None = None
    ativo: bool | None = None


class EspacoOut(EspacoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --------------------------------------------------------------------------
# Eventos
# --------------------------------------------------------------------------
class EventoBase(BaseModel):
    nome: str
    descricao: str | None = None
    data_inicio: date
    data_fim: date
    status: str = "planejado"

    @field_validator("data_fim")
    @classmethod
    def fim_apos_inicio(cls, v: date, info):
        inicio = info.data.get("data_inicio")
        if inicio and v < inicio:
            raise ValueError("data_fim não pode ser anterior a data_inicio")
        return v


class EventoCreate(EventoBase):
    pass


class EventoUpdate(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    data_inicio: date | None = None
    data_fim: date | None = None
    status: str | None = None


class EventoOut(EventoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# --------------------------------------------------------------------------
# Sessões
# --------------------------------------------------------------------------
class SessaoBase(BaseModel):
    evento_id: int
    espaco_id: int
    titulo: str
    descricao: str | None = None
    tipo: str | None = None
    responsavel: str | None = None
    capacidade_prevista: int | None = None
    data_hora_inicio: datetime
    data_hora_fim: datetime

    @field_validator("capacidade_prevista")
    @classmethod
    def capacidade_prevista_positiva(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("capacidade_prevista deve ser maior que zero")
        return v

    @field_validator("data_hora_fim")
    @classmethod
    def fim_apos_inicio(cls, v: datetime, info):
        inicio = info.data.get("data_hora_inicio")
        if inicio and v <= inicio:
            raise ValueError("data_hora_fim deve ser posterior a data_hora_inicio")
        return v


class SessaoCreate(SessaoBase):
    pass


class SessaoUpdate(BaseModel):
    titulo: str | None = None
    descricao: str | None = None
    tipo: str | None = None
    responsavel: str | None = None
    capacidade_prevista: int | None = None
    espaco_id: int | None = None
    data_hora_inicio: datetime | None = None
    data_hora_fim: datetime | None = None

    @field_validator("capacidade_prevista")
    @classmethod
    def capacidade_prevista_positiva(cls, v: int | None) -> int | None:
        if v is not None and v <= 0:
            raise ValueError("capacidade_prevista deve ser maior que zero")
        return v


class SessaoOut(SessaoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


class SessaoCatalogoOut(SessaoOut):
    """Sessão como aparece no catálogo: inclui a situação das vagas."""

    evento_nome: str | None = None
    espaco_nome: str | None = None
    capacidade_total: int
    vagas_ocupadas: int
    vagas_disponiveis: int
    lista_espera: int


# --------------------------------------------------------------------------
# Usuários / autenticação
# --------------------------------------------------------------------------
class UsuarioCreate(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=150)
    senha: str = Field(min_length=6, max_length=128)

    @field_validator("nome")
    @classmethod
    def nome_nao_vazio(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("nome não pode ser vazio")
        return v

    @field_validator("email")
    @classmethod
    def email_valido(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("e-mail inválido")
        return v


class CadastroPublico(UsuarioCreate):
    perfil: Literal["aluno", "voluntario"] = "aluno"


class LoginIn(BaseModel):
    email: str
    senha: str


class PerfilUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    papel: Literal["organizador", "participante", "voluntario"]


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    email: str
    papel: str
    ativo: bool


class UsuarioResumoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nome: str
    email: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioOut


# --------------------------------------------------------------------------
# Inscrições
# --------------------------------------------------------------------------
class InscricaoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_id: int
    sessao_id: int
    status: StatusInscricao
    entrou_em: datetime
    promovida_em: datetime | None = None
    cancelada_em: datetime | None = None
    # Só preenchido quando status == "lista_espera" (1 = próximo a ser promovido)
    posicao_fila: int | None = None


class SessaoResumoOut(BaseModel):
    id: int
    titulo: str
    tipo: str | None = None
    evento_id: int
    evento_nome: str
    espaco_id: int
    espaco_nome: str
    data_hora_inicio: datetime
    data_hora_fim: datetime


class InscricaoMinhaOut(InscricaoOut):
    """Item da área "Minhas inscrições"."""

    sessao: SessaoResumoOut


class InscricaoGestaoOut(InscricaoOut):
    """Item das listagens do organizador."""

    usuario: UsuarioResumoOut
    sessao: SessaoResumoOut


class CancelamentoOut(BaseModel):
    inscricao: InscricaoOut
    # Quantas pessoas da lista de espera foram promovidas por causa do cancelamento
    promovidas_total: int


# --------------------------------------------------------------------------
# Sprint 4: gestão de presença
# --------------------------------------------------------------------------
SituacaoPresenca = Literal["presente", "ausente", "pendente"]


class PresencaRegistroItem(BaseModel):
    """Uma linha da chamada: a inscrição e se a pessoa compareceu."""

    model_config = ConfigDict(extra="forbid")
    inscricao_id: int
    presente: bool
    observacao: str | None = Field(default=None, max_length=500)


class PresencaLoteCreate(BaseModel):
    """Registro de presença de uma ou várias inscrições da mesma sessão."""

    model_config = ConfigDict(extra="forbid")
    registros: list[PresencaRegistroItem] = Field(min_length=1)


class PresencaCorrecao(BaseModel):
    """Correção de um registro já feito. O motivo é obrigatório (auditoria)."""

    model_config = ConfigDict(extra="forbid")
    presente: bool
    observacao: str | None = Field(default=None, max_length=500)
    motivo: str = Field(min_length=3, max_length=300)

    @field_validator("motivo")
    @classmethod
    def motivo_nao_vazio(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Informe o motivo da correção (mínimo de 3 caracteres)")
        return v


class PresencaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    inscricao_id: int
    presente: bool
    observacao: str | None = None
    registrada_em: datetime
    registrada_por_id: int | None = None
    atualizada_em: datetime | None = None
    atualizada_por_id: int | None = None
    motivo_correcao: str | None = None


class PresencaInscritoOut(BaseModel):
    """Uma linha da lista de presença: inscrito + situação da presença."""

    inscricao_id: int
    usuario: UsuarioResumoOut
    sessao: SessaoResumoOut
    situacao: SituacaoPresenca
    presenca: PresencaOut | None = None


class ResumoPresencaOut(BaseModel):
    total_inscritos: int
    presentes: int
    ausentes: int
    pendentes: int


class ListaPresencaEventoOut(BaseModel):
    evento_id: int
    evento_nome: str
    resumo: ResumoPresencaOut
    itens: list[PresencaInscritoOut]


# --------------------------------------------------------------------------
# Materiais dos eventos
# --------------------------------------------------------------------------
CategoriaMaterial = Literal["foto", "slide", "documento"]


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    evento_id: int
    evento_nome: str
    sessao_id: int | None = None
    sessao_titulo: str | None = None
    titulo: str
    descricao: str | None = None
    categoria: CategoriaMaterial
    nome_original: str
    tipo_mime: str
    tamanho_bytes: int
    publicado: bool
    publicado_em: datetime | None = None
    criado_em: datetime


class MaterialUpdate(BaseModel):
    """Edição dos dados do material (o arquivo em si não é substituído)."""

    titulo: str | None = None
    descricao: str | None = None
    sessao_id: int | None = None

    @field_validator("titulo")
    @classmethod
    def titulo_valido(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("titulo não pode ficar em branco")
        if len(v) > 150:
            raise ValueError("titulo deve ter no máximo 150 caracteres")
        return v


class RegraArquivoOut(BaseModel):
    categoria: CategoriaMaterial
    rotulo: str
    extensoes: list[str]
    tamanho_maximo_bytes: int


# --------------------------------------------------------------------------
# Sprint 4: participantes presenciais (sem inscrição prévia)
# --------------------------------------------------------------------------
def normalizar_documento(valor: str | None) -> str | None:
    """RA/CPF só com letras e números, em maiúsculas ('123.456.789-00' -> '12345678900')."""
    limpo = re.sub(r"[^0-9A-Za-z]", "", valor or "").upper()
    return limpo or None


class ParticipantePresencialCreate(BaseModel):
    """Dados preenchidos na entrada do evento por quem não tinha inscrição."""

    model_config = ConfigDict(extra="forbid")
    evento_id: int
    sessao_id: int | None = None
    nome: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=150)
    documento: str | None = Field(default=None, max_length=30)
    telefone: str | None = Field(default=None, max_length=30)

    @field_validator("nome")
    @classmethod
    def nome_valido(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Informe o nome completo do participante")
        return v

    @field_validator("email")
    @classmethod
    def email_valido(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("e-mail inválido")
        return v

    @field_validator("documento")
    @classmethod
    def documento_valido(cls, v: str | None) -> str | None:
        documento = normalizar_documento(v)
        if v and v.strip() and (documento is None or len(documento) < 4):
            raise ValueError("documento inválido (informe RA ou CPF)")
        return documento

    @field_validator("telefone")
    @classmethod
    def telefone_valido(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if len(re.sub(r"\D", "", v)) < 8:
            raise ValueError("telefone inválido")
        return v


class ParticipantePresencialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    evento_id: int
    evento_nome: str
    sessao_id: int | None = None
    sessao_titulo: str | None = None
    nome: str
    email: str
    documento: str | None = None
    telefone: str | None = None
    # Sempre "nao_inscrito": separa estes registros dos inscritos (Usuario/Inscricao).
    tipo: Literal["nao_inscrito"] = "nao_inscrito"
    registrado_em: datetime
    registrado_por_id: int | None = None


class ListaParticipantesPresenciaisOut(BaseModel):
    evento_id: int
    evento_nome: str
    total: int
    itens: list[ParticipantePresencialOut]
