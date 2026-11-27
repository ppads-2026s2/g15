# Sprint 4 — Certificados e relatórios

## Certificados (Thiago)

O menu **Certificados** consulta e emite automaticamente os documentos elegíveis.
A emissão ocorre na consulta autenticada; não depende de um processo agendado nem
de autorização manual individual. Repetir a consulta não duplica documentos.
O organizador consulta todos; cada usuário consulta e baixa apenas os próprios.

Há três modelos PDF: aluno/participante, palestrante e voluntário. Todos incluem
nome, evento, sessão, função, período, carga horária, data de emissão e código
aleatório de autenticidade. A identidade visual segue vermelho e branco.

### Critérios adotados

- Emissão por sessão, após seu término, com duração de pelo menos um minuto.
- Evento cancelado não permite emissão nem download de documento antes emitido.
- Aluno inscrito: inscrição confirmada e presença presencial positiva **ou**
  validação EaD. Estar apenas inscrito, na fila ou cancelado não basta.
- Validações presencial e EaD da mesma inscrição geram um certificado, com
  modalidade híbrida no relatório, sem duplicar a carga horária.
- Não inscrito: cadastro presencial com sessão vinculada. O registro de entrada
  feito pela organização é a evidência de presença. Cadastro apenas no evento
  aparece no relatório, mas não gera carga horária presumida nem certificado.
- Palestrante/voluntário: conta cadastrada, função por sessão e evidência da atuação
  atestada pelo organizador após o término. O texto livre de responsável na sessão
  não é usado como prova automática de identidade.
- A carga horária corresponde à duração programada da sessão, em minutos inteiros.
  O sistema atual registra presença binária, sem entrada/saída; portanto não mede
  permanência nem aplica um percentual fictício de frequência.

Os dados emitidos são congelados. Correções de presença e cancelamentos são
reavaliados na consulta, download e validação. Se nome, horário ou outros dados
do documento mudarem, ele fica indisponível como `dados_alterados`, sem alterar
silenciosamente um documento já distribuído. A revogação registra motivo,
responsável e data, e não é desfeita por consultas posteriores.

A consulta pública exige o código completo (UUID) e não divulga e-mail, documentos
pessoais nem motivo interno de revogação. Para não inscritos sem conta, o
organizador baixa e entrega o PDF; não há associação automática por e-mail.
O código verifica o registro no sistema; o PDF não possui assinatura digital ICP-Brasil.

### Uso

1. Registre as presenças em **Controle de presença**, as entradas em
   **Participantes presenciais**, ou valide a participação em **Participação EaD**.
2. Para equipe, abra **Certificados → Palestrantes e voluntários**, selecione a
   pessoa e sessão, informe função, situação e evidência. Salvar a mesma combinação
   atualiza a confirmação, permitindo corrigir a atuação.
3. Após a sessão, consulte **Certificados** e use **Baixar PDF**.
4. Para invalidar uma emissão, use **Revogar** e informe o motivo.
5. O código impresso pode ser consultado em **Verificar autenticidade**, sem login.

## Relatórios e integração (André)

O menu **Relatórios** reúne inscrições confirmadas, fila e cancelamentos, presença
dos inscritos, entradas sem inscrição, validações EaD e atuações da equipe.
Somente organizadores acessam esses dados e a exportação CSV.

Filtros combináveis: evento, sessão, nome/e-mail, função (aluno, palestrante,
voluntário), vínculo (inscrito, não inscrito, equipe), modalidade e presença.
O filtro EaD também inclui participações híbridas. O CSV aplica os mesmos filtros
e neutraliza fórmulas em células provenientes de textos cadastrados.

O resumo distingue **pessoas únicas** (e-mail normalizado) de **participações**
(pessoa/sessão/função). Uma pessoa em duas sessões aparece em duas linhas, mas conta
uma vez no total de pessoas. Presença pendente não é tratada como ausência.
Os relatórios preservam o histórico de inscrições canceladas, incluindo eventual
presença previamente registrada. Participações canceladas não geram certificados.
Não se exportam senhas, RA/CPF ou telefones.

A integração restaura os modelos, rotas e tela EaD que haviam ficado desconectados
no merge anterior, preservando os contratos de presença, materiais e não inscritos.

## API

| Método | Rota | Acesso |
|---|---|---|
| GET | `/certificados?evento_id=` | Usuário: próprios; organizador: todos |
| GET | `/certificados/{id}/pdf` | Dono ou organizador; somente válidos |
| GET | `/certificados/validar/{codigo}` | Público, com código completo |
| POST | `/certificados/{id}/revogar` | Organizador; corpo `motivo` |
| GET | `/atuacoes?evento_id=` | Organizador |
| PUT | `/atuacoes` | Organizador; usuário, sessão, tipo, confirmação e evidência |
| GET | `/relatorios/participacoes` | Organizador; filtros e `formato=json|csv` |

## Instalação e validação

Instale `requirements-dev.txt` para desenvolvimento e testes, ou `requirements.txt`
para executar. O PDF usa ReportLab e é gerado em memória; não depende de disco
persistente no Render. Metadados dos certificados e atuações ficam no banco.

As tabelas novas (`certificados`, `atuacoes`, `codigos_ead`, `validacoes_ead`) são
criadas no início pelo mecanismo `Base.metadata.create_all` já usado no projeto.
Não é necessário apagar dados nem alterar colunas das tabelas existentes.

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest tests -q --basetemp=.tmp/pytest-sprint4
```

Os testes de integração cobrem emissão idempotente, três modelos PDF, conteúdo do
documento, elegibilidade, isolamento entre contas, revogação, correção de presença,
EaD, não inscritos, relatórios, filtros, resumos e exportação CSV.

Nenhum deploy ou envio ao GitHub faz parte da instalação local.
