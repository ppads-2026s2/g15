"""Armazenamento e validação dos arquivos de materiais dos eventos.

Regras de segurança aplicadas a todo upload:

* só extensões da lista de permitidas (nada de .html, .svg, .exe, .js...);
* tamanho máximo por categoria, conferido enquanto o arquivo é copiado;
* o conteúdo precisa bater com a extensão (assinatura/"magic bytes"), então um
  executável renomeado para .pdf é recusado;
* o nome gravado em disco é gerado pelo servidor (UUID), nunca o enviado;
* os arquivos ficam organizados por evento: <UPLOAD_DIR>/eventos/<id>/.
"""

from __future__ import annotations

import os
import re
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

MB = 1024 * 1024

CATEGORIA_FOTO = "foto"
CATEGORIA_SLIDE = "slide"
CATEGORIA_DOCUMENTO = "documento"

# Regras por categoria. Os testes ajustam `max_bytes` com monkeypatch.
REGRAS: dict[str, dict] = {
    CATEGORIA_FOTO: {
        "rotulo": "Fotos",
        "extensoes": ("jpg", "jpeg", "png", "gif", "webp"),
        "max_bytes": 10 * MB,
    },
    CATEGORIA_SLIDE: {
        "rotulo": "Slides",
        "extensoes": ("pdf", "ppt", "pptx", "odp"),
        "max_bytes": 50 * MB,
    },
    CATEGORIA_DOCUMENTO: {
        "rotulo": "Documentos",
        "extensoes": ("pdf", "doc", "docx", "odt", "xls", "xlsx", "csv", "txt"),
        "max_bytes": 20 * MB,
    },
}

MIME_POR_EXTENSAO = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "odt": "application/vnd.oasis.opendocument.text",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "txt": "text/plain",
}

_CHUNK = 1024 * 256
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # .doc / .ppt / .xls antigos


class ArquivoInvalidoError(Exception):
    """Arquivo recusado. `status_code` já indica o erro HTTP adequado."""

    def __init__(self, status_code: int, mensagem: str):
        self.status_code = status_code
        self.mensagem = mensagem
        super().__init__(mensagem)


@dataclass
class ArquivoSalvo:
    categoria: str
    nome_original: str
    nome_armazenado: str
    tipo_mime: str
    tamanho_bytes: int


# --------------------------------------------------------------------------
# Localização dos arquivos
# --------------------------------------------------------------------------
def raiz() -> Path:
    """Pasta base dos uploads (variável de ambiente UPLOAD_DIR)."""
    padrao = Path(__file__).resolve().parent.parent / "uploads"
    return Path(os.getenv("UPLOAD_DIR", str(padrao))).resolve()


def pasta_do_evento(evento_id: int) -> Path:
    return raiz() / "eventos" / str(int(evento_id))


def caminho(evento_id: int, nome_armazenado: str) -> Path:
    return pasta_do_evento(evento_id) / nome_armazenado


def remover_arquivo(evento_id: int, nome_armazenado: str) -> None:
    try:
        caminho(evento_id, nome_armazenado).unlink(missing_ok=True)
    except OSError:
        pass  # o registro já saiu do banco; sobra de disco não deve gerar erro


def remover_pasta_do_evento(evento_id: int) -> None:
    pasta = pasta_do_evento(evento_id)
    if not pasta.is_dir():
        return
    for arquivo in pasta.iterdir():
        try:
            arquivo.unlink()
        except OSError:
            pass
    try:
        pasta.rmdir()
    except OSError:
        pass


# --------------------------------------------------------------------------
# Regras públicas (a interface exibe isto antes do envio)
# --------------------------------------------------------------------------
def regras_publicas() -> list[dict]:
    return [
        {
            "categoria": categoria,
            "rotulo": regra["rotulo"],
            "extensoes": list(regra["extensoes"]),
            "tamanho_maximo_bytes": regra["max_bytes"],
        }
        for categoria, regra in REGRAS.items()
    ]


def maior_limite() -> int:
    return max(regra["max_bytes"] for regra in REGRAS.values())


def _formatar_mb(valor: int) -> str:
    mb = valor / MB
    return f"{mb:.0f} MB" if mb >= 1 and mb == int(mb) else f"{mb:.1f} MB"


def _todas_extensoes() -> list[str]:
    return sorted({ext for regra in REGRAS.values() for ext in regra["extensoes"]})


# --------------------------------------------------------------------------
# Nome e categoria
# --------------------------------------------------------------------------
def limpar_nome(nome: str | None) -> str:
    """Nome para exibição: sem pastas, sem caracteres de controle, até 255."""
    nome = (nome or "").replace("\\", "/").split("/")[-1]
    nome = "".join(c for c in nome if unicodedata.category(c)[0] != "C").strip()
    return re.sub(r"\s+", " ", nome)[:255]


def extensao_de(nome: str) -> str:
    return nome.rsplit(".", 1)[-1].lower() if "." in nome else ""


def inferir_categoria(extensao: str) -> str | None:
    """PDF é ambíguo (slide ou documento): sem informação, vira documento."""
    for categoria in (CATEGORIA_FOTO, CATEGORIA_DOCUMENTO, CATEGORIA_SLIDE):
        if extensao in REGRAS[categoria]["extensoes"]:
            return categoria
    return None


# --------------------------------------------------------------------------
# Conferência do conteúdo
# --------------------------------------------------------------------------
def _conteudo_confere(arquivo: Path, extensao: str) -> bool:
    with arquivo.open("rb") as f:
        cabecalho = f.read(2048)

    if extensao in ("jpg", "jpeg"):
        return cabecalho.startswith(b"\xff\xd8\xff")
    if extensao == "png":
        return cabecalho.startswith(b"\x89PNG\r\n\x1a\n")
    if extensao == "gif":
        return cabecalho.startswith((b"GIF87a", b"GIF89a"))
    if extensao == "webp":
        return cabecalho[:4] == b"RIFF" and cabecalho[8:12] == b"WEBP"
    if extensao == "pdf":
        return b"%PDF-" in cabecalho[:1024]
    if extensao in ("doc", "ppt", "xls"):
        return cabecalho.startswith(_OLE)
    if extensao in ("docx", "pptx", "xlsx"):
        pasta = {"docx": "word/", "pptx": "ppt/", "xlsx": "xl/"}[extensao]
        return _zip_tem(arquivo, "[Content_Types].xml", pasta)
    if extensao in ("odt", "odp"):
        esperado = (
            b"application/vnd.oasis.opendocument.text"
            if extensao == "odt"
            else b"application/vnd.oasis.opendocument.presentation"
        )
        return _zip_mimetype(arquivo) == esperado
    if extensao in ("txt", "csv"):
        return b"\x00" not in cabecalho  # texto não tem bytes nulos
    return False


def _zip_tem(arquivo: Path, obrigatorio: str, prefixo: str) -> bool:
    try:
        with zipfile.ZipFile(arquivo) as z:
            nomes = z.namelist()
    except (zipfile.BadZipFile, OSError):
        return False
    return obrigatorio in nomes and any(n.startswith(prefixo) for n in nomes)


def _zip_mimetype(arquivo: Path) -> bytes | None:
    try:
        with zipfile.ZipFile(arquivo) as z:
            info = z.getinfo("mimetype")
            if info.file_size > 200:
                return None
            return z.read("mimetype")
    except (KeyError, zipfile.BadZipFile, OSError):
        return None


# --------------------------------------------------------------------------
# Gravação
# --------------------------------------------------------------------------
def salvar_upload(
    upload: UploadFile, evento_id: int, categoria: str | None = None
) -> ArquivoSalvo:
    """Valida e grava o arquivo. Em qualquer recusa nada fica em disco."""
    nome_original = limpar_nome(upload.filename)
    extensao = extensao_de(nome_original)
    permitidas = ", ".join(f".{e}" for e in _todas_extensoes())

    if not nome_original or extensao not in _todas_extensoes():
        raise ArquivoInvalidoError(
            415, f"Formato não permitido. Envie um arquivo {permitidas}."
        )

    if categoria is None:
        categoria = inferir_categoria(extensao)
    elif categoria not in REGRAS:
        raise ArquivoInvalidoError(
            422, "Categoria inválida. Use: foto, slide ou documento."
        )
    regra = REGRAS[categoria]
    if extensao not in regra["extensoes"]:
        aceitas = ", ".join(f".{e}" for e in regra["extensoes"])
        raise ArquivoInvalidoError(
            415,
            f"A categoria '{categoria}' aceita apenas {aceitas}.",
        )

    pasta = pasta_do_evento(evento_id)
    pasta.mkdir(parents=True, exist_ok=True)
    temporario = pasta / f".{uuid.uuid4().hex}.tmp"
    limite = regra["max_bytes"]
    total = 0
    try:
        with temporario.open("wb") as destino:
            while bloco := upload.file.read(_CHUNK):
                total += len(bloco)
                if total > limite:
                    raise ArquivoInvalidoError(
                        413,
                        f"Arquivo acima do limite de {_formatar_mb(limite)} "
                        f"para {regra['rotulo'].lower()}.",
                    )
                destino.write(bloco)
        if total == 0:
            raise ArquivoInvalidoError(422, "O arquivo enviado está vazio.")
        if not _conteudo_confere(temporario, extensao):
            raise ArquivoInvalidoError(
                422, f"O conteúdo do arquivo não corresponde ao formato .{extensao}."
            )
        nome_armazenado = f"{uuid.uuid4().hex}.{extensao}"
        temporario.replace(pasta / nome_armazenado)
    except BaseException:
        temporario.unlink(missing_ok=True)
        raise

    return ArquivoSalvo(
        categoria=categoria,
        nome_original=nome_original,
        nome_armazenado=nome_armazenado,
        tipo_mime=MIME_POR_EXTENSAO[extensao],
        tamanho_bytes=total,
    )
