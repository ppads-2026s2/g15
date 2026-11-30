from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import crud_usuarios, crud_materiais, storage
from app.database import Base, SessionLocal, engine, atualizar_perfis
from app.routers import auth, espacos, eventos, inscricoes, materiais, presencas, presenciais, sessoes
from app.routers import ead, certificados, relatorios, operacao

Base.metadata.create_all(bind=engine)
atualizar_perfis(engine)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Cria o organizador inicial se ORGANIZADOR_EMAIL e ORGANIZADOR_SENHA
    # estiverem definidos no ambiente (ver .env.example). Sem elas, não faz nada.
    db = SessionLocal()
    try:
        crud_usuarios.garantir_organizador_inicial(db)
        crud_materiais.preservar_arquivos(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Auditório Inteligente API",
    description="Gestão de eventos, inscrições, presença, participação EaD, materiais, certificados e relatórios",
    version="0.4.1",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(espacos.router)
app.include_router(eventos.router)
app.include_router(sessoes.router)
app.include_router(inscricoes.router)
app.include_router(presencas.router)
app.include_router(materiais.router)
app.include_router(presenciais.router)
app.include_router(ead.router)
app.include_router(certificados.router)
app.include_router(relatorios.router)
app.include_router(operacao.router)


@app.middleware("http")
async def limitar_tamanho_do_upload(request: Request, call_next):
    """Recusa cedo envios de materiais claramente acima do maior limite."""
    if request.method == "POST" and request.url.path.endswith("/materiais"):
        tamanho = request.headers.get("content-length", "")
        # margem de 1 MB para os campos do formulário multipart
        if tamanho.isdigit() and int(tamanho) > storage.maior_limite() + 1024 * 1024:
            return JSONResponse(
                status_code=413,
                content={"detail": "Arquivo acima do tamanho máximo permitido."},
            )
    return await call_next(request)

frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


@app.get("/", include_in_schema=False)
def frontend():
    return FileResponse(frontend_dir / "index.html")


@app.get("/api/status", tags=["Status"])
def status():
    return {"status": "ok", "servico": "auditorio-inteligente-api"}


@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse(frontend_dir / "login.html")


from fastapi.staticfiles import StaticFiles

app.mount(
    "/painel",
    StaticFiles(directory="frontend", html=True),
    name="painel"
)

