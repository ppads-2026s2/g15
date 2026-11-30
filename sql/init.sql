-- Schema inicial do sistema Auditório Inteligente
-- SGBD: PostgreSQL 15+

CREATE TABLE IF NOT EXISTS espacos (
    id              SERIAL PRIMARY KEY,
    nome            VARCHAR(120) NOT NULL,
    tipo            VARCHAR(50)  NOT NULL,          -- ex: auditorio, sala, laboratorio
    capacidade      INTEGER      NOT NULL CHECK (capacidade > 0),
    localizacao     VARCHAR(150),
    recursos        TEXT,                           -- ex: "projetor, som, ar-condicionado"
    ativo           BOOLEAN      NOT NULL DEFAULT TRUE,
    criado_em       TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS eventos (
    id              SERIAL PRIMARY KEY,
    nome            VARCHAR(150) NOT NULL,          -- ex: "Semana da FCI"
    descricao       TEXT,
    data_inicio     DATE         NOT NULL,
    data_fim        DATE         NOT NULL,
    status          VARCHAR(30)  NOT NULL DEFAULT 'planejado', -- planejado, em_andamento, encerrado, cancelado
    criado_em       TIMESTAMP    NOT NULL DEFAULT NOW(),
    CHECK (data_fim >= data_inicio)
);

CREATE TABLE IF NOT EXISTS sessoes (
    id                  SERIAL PRIMARY KEY,
    evento_id           INTEGER NOT NULL REFERENCES eventos(id) ON DELETE CASCADE,
    espaco_id           INTEGER NOT NULL REFERENCES espacos(id) ON DELETE RESTRICT,
    titulo              VARCHAR(150) NOT NULL,       -- ex: "Palestra de Segurança"
    descricao           TEXT,
    tipo                VARCHAR(50),                 -- ex: palestra, workshop, minicurso
    responsavel         VARCHAR(120),
    capacidade_prevista INTEGER CHECK (capacidade_prevista IS NULL OR capacidade_prevista > 0),
    data_hora_inicio    TIMESTAMP NOT NULL,
    data_hora_fim       TIMESTAMP NOT NULL,
    criado_em           TIMESTAMP NOT NULL DEFAULT NOW(),
    CHECK (data_hora_fim > data_hora_inicio)
);

-- Índice para acelerar a checagem de conflito de horário por espaço
CREATE INDEX IF NOT EXISTS idx_sessoes_espaco_horario
    ON sessoes (espaco_id, data_hora_inicio, data_hora_fim);

-- ---------------------------------------------------------------------------
-- Sprint 3: usuários e inscrições
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS usuarios (
    id              SERIAL PRIMARY KEY,
    nome            VARCHAR(120) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,   -- sempre em minúsculas
    senha_hash      VARCHAR(255) NOT NULL,          -- scrypt; nunca a senha em texto
    papel           VARCHAR(20)  NOT NULL DEFAULT 'participante'
                    CHECK (papel IN ('organizador', 'participante', 'voluntario')),
    ativo           BOOLEAN      NOT NULL DEFAULT TRUE,
    criado_em       TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- Uma linha por (usuário, sessão). Cancelar muda o status; reinscrever
-- reativa a mesma linha. A constraint UNIQUE é a trava final contra duplicidade.
CREATE TABLE IF NOT EXISTS inscricoes (
    id              SERIAL PRIMARY KEY,
    usuario_id      INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    sessao_id       INTEGER NOT NULL REFERENCES sessoes(id)  ON DELETE CASCADE,
    status          VARCHAR(20) NOT NULL DEFAULT 'confirmada'
                    CHECK (status IN ('confirmada', 'lista_espera', 'cancelada')),
    entrou_em       TIMESTAMP NOT NULL DEFAULT NOW(),  -- define a ordem da fila de espera
    promovida_em    TIMESTAMP,                         -- quando saiu da fila para confirmada
    cancelada_em    TIMESTAMP,
    criado_em       TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_inscricao_usuario_sessao UNIQUE (usuario_id, sessao_id)
);

-- Contagem de vagas e ordem da fila por sessão
CREATE INDEX IF NOT EXISTS idx_inscricoes_sessao_status
    ON inscricoes (sessao_id, status, entrou_em);

-- ---------------------------------------------------------------------------
-- Sprint 4: gestão de presença
-- ---------------------------------------------------------------------------
-- No máximo um registro por inscrição. A presença fica vinculada ao evento
-- pelo caminho inscrição -> sessão -> evento.
CREATE TABLE IF NOT EXISTS presencas (
    id                  SERIAL PRIMARY KEY,
    inscricao_id        INTEGER NOT NULL UNIQUE REFERENCES inscricoes(id) ON DELETE CASCADE,
    presente            BOOLEAN NOT NULL,
    observacao          VARCHAR(500),
    registrada_em       TIMESTAMP NOT NULL DEFAULT NOW(),
    registrada_por_id   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    atualizada_em       TIMESTAMP,                       -- preenchido na correção
    atualizada_por_id   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    motivo_correcao     VARCHAR(300)
);

-- ---------------------------------------------------------------------------
-- Materiais dos eventos (fotos, slides e documentos)
-- ---------------------------------------------------------------------------
-- O arquivo fica em disco (UPLOAD_DIR/eventos/<evento_id>/<nome_armazenado>);
-- aqui ficam só os metadados. Material novo é rascunho até ser publicado.
CREATE TABLE IF NOT EXISTS materiais (
    id               SERIAL PRIMARY KEY,
    evento_id        INTEGER NOT NULL REFERENCES eventos(id) ON DELETE CASCADE,
    sessao_id        INTEGER REFERENCES sessoes(id) ON DELETE SET NULL,
    titulo           VARCHAR(150) NOT NULL,
    descricao        TEXT,
    categoria        VARCHAR(20) NOT NULL
                     CHECK (categoria IN ('foto', 'slide', 'documento')),
    nome_original    VARCHAR(255) NOT NULL,
    nome_armazenado  VARCHAR(100) NOT NULL UNIQUE,
    tipo_mime        VARCHAR(100) NOT NULL,
    tamanho_bytes    BIGINT NOT NULL CHECK (tamanho_bytes > 0),
    publicado        BOOLEAN NOT NULL DEFAULT FALSE,
    publicado_em     TIMESTAMP,
    enviado_por_id   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    criado_em        TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_materiais_evento_publicado
    ON materiais (evento_id, publicado);

-- Participantes que entraram no evento SEM inscrição prévia (cadastro no dia).
-- Tabela separada de inscricoes: inscritos e não inscritos nunca se misturam.
-- email (minúsculas) e documento (só letras/números) únicos por evento evitam duplicidade.
CREATE TABLE IF NOT EXISTS participantes_presenciais (
    id                  SERIAL PRIMARY KEY,
    evento_id           INTEGER NOT NULL REFERENCES eventos(id) ON DELETE CASCADE,
    sessao_id           INTEGER REFERENCES sessoes(id) ON DELETE SET NULL,
    nome                VARCHAR(120) NOT NULL,
    email               VARCHAR(150) NOT NULL,
    documento           VARCHAR(30),                     -- RA ou CPF, normalizado
    telefone            VARCHAR(30),
    registrado_em       TIMESTAMP NOT NULL DEFAULT NOW(),
    registrado_por_id   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    CONSTRAINT uq_presencial_evento_email UNIQUE (evento_id, email),
    CONSTRAINT uq_presencial_evento_documento UNIQUE (evento_id, documento)
);

CREATE INDEX IF NOT EXISTS idx_presenciais_evento
    ON participantes_presenciais (evento_id, sessao_id);

-- Participação EaD validada por sessão.
CREATE TABLE IF NOT EXISTS codigos_ead (
    sessao_id INTEGER PRIMARY KEY REFERENCES sessoes(id) ON DELETE CASCADE,
    codigo_hash VARCHAR(64) NOT NULL,
    youtube_url VARCHAR(500) NOT NULL,
    abre_em TIMESTAMP NOT NULL,
    fecha_em TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS validacoes_ead (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    sessao_id INTEGER NOT NULL REFERENCES sessoes(id) ON DELETE CASCADE,
    validada_em TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ead_aluno_sessao UNIQUE (usuario_id, sessao_id)
);

-- Atuação da equipe e documentos com dados preservados após a emissão.
CREATE TABLE IF NOT EXISTS atuacoes (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    sessao_id INTEGER NOT NULL REFERENCES sessoes(id) ON DELETE CASCADE,
    tipo VARCHAR(20) NOT NULL,
    confirmada BOOLEAN NOT NULL DEFAULT FALSE,
    evidencia VARCHAR(500) NOT NULL,
    registrada_por_id INTEGER NOT NULL REFERENCES usuarios(id),
    atualizada_em TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_atuacao UNIQUE (usuario_id, sessao_id, tipo)
);
CREATE TABLE IF NOT EXISTS certificados (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(36) NOT NULL UNIQUE,
    origem VARCHAR(60) NOT NULL UNIQUE,
    usuario_id INTEGER,
    evento_id INTEGER NOT NULL,
    sessao_id INTEGER NOT NULL,
    nome VARCHAR(120) NOT NULL,
    evento VARCHAR(150) NOT NULL,
    sessao VARCHAR(150) NOT NULL,
    tipo VARCHAR(20) NOT NULL,
    minutos INTEGER NOT NULL,
    inicio TIMESTAMP NOT NULL,
    fim TIMESTAMP NOT NULL,
    emitido_em TIMESTAMP NOT NULL DEFAULT NOW(),
    revogado_em TIMESTAMP,
    motivo_revogacao VARCHAR(300),
    revogado_por_id INTEGER
);

CREATE TABLE IF NOT EXISTS bloqueios_espacos (
    id SERIAL PRIMARY KEY,
    espaco_id INTEGER NOT NULL REFERENCES espacos(id) ON DELETE CASCADE,
    inicio TIMESTAMP NOT NULL,
    fim TIMESTAMP NOT NULL,
    motivo VARCHAR(300) NOT NULL
);
CREATE TABLE IF NOT EXISTS credenciais_checkin (
    inscricao_id INTEGER PRIMARY KEY REFERENCES inscricoes(id) ON DELETE CASCADE,
    codigo VARCHAR(32) NOT NULL UNIQUE,
    utilizado_em TIMESTAMP
);
CREATE TABLE IF NOT EXISTS materiais_arquivos (
    material_id INTEGER PRIMARY KEY REFERENCES materiais(id) ON DELETE CASCADE,
    conteudo BYTEA NOT NULL
);
