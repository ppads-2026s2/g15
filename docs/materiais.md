# Inserção e publicação de materiais dos eventos

Permite que o organizador envie fotos, slides e documentos de um evento, escolha quando
publicá-los e que os participantes acessem apenas o que foi publicado.

## O que foi entregue

| Item | Onde está |
|---|---|
| Envio de materiais relacionados aos eventos | `POST /eventos/{evento_id}/materiais` (`app/routers/materiais.py`) |
| Upload de fotos, slides e documentos | formulário **Enviar materiais** (`frontend/materiais.js`), com envio de vários arquivos e barra de progresso |
| Visualização e gerenciamento dos materiais | menu **Materiais dos eventos**: tabela do organizador (baixar, publicar/despublicar, editar, excluir) e miniaturas/ampliação de fotos |
| Publicação para os participantes | `POST /materiais/{id}/publicar` e `/despublicar`; participante só enxerga o que está publicado |
| Organização por evento | cada material pertence a um evento (e, opcionalmente, a uma sessão dele); listas agrupadas por evento; arquivos em `uploads/eventos/<id>/` |
| Controle de formatos e tamanhos | `app/storage.py` (ver abaixo) |
| Testes de envio, armazenamento e publicação | `tests/test_materiais.py` |

## Formatos e tamanhos

| Categoria | Extensões aceitas | Tamanho máximo |
|---|---|---|
| Foto | jpg, jpeg, png, gif, webp | 10 MB |
| Slide | pdf, ppt, pptx, odp | 50 MB |
| Documento | pdf, doc, docx, odt, xls, xlsx, csv, txt | 20 MB |

Os limites ficam em `REGRAS` (`app/storage.py`) e a interface os lê de `GET /materiais/regras`.
Cada envio passa por estas verificações; se qualquer uma falhar, **nada fica gravado**:

1. **Extensão permitida** (senão `415`). SVG e HTML ficam de fora de propósito, pois podem executar scripts.
2. **Tamanho**, conferido enquanto o arquivo é copiado (senão `413`). Envios muito acima do limite são barrados antes, por `Content-Length`.
3. **Arquivo não vazio** (senão `422`).
4. **Conteúdo compatível com a extensão** (senão `422`): assinatura de imagens e PDF, estrutura interna de `.docx/.pptx/.xlsx/.odt/.odp` e cabeçalho dos formatos antigos do Office. Um executável renomeado para `.pdf` é recusado.
5. O nome gravado em disco é gerado pelo servidor (UUID); o nome original só é guardado para exibição, já sem pastas ou caracteres de controle.

PDF pode ser slide ou documento: sem escolha explícita, vale como documento (20 MB); o organizador pode marcar **Slide** no envio.

## Regras de negócio

- Só o **organizador** envia, edita, publica, despublica e exclui.
- Todo material novo é **rascunho**, a menos que o envio marque "Publicar assim que enviar".
- Usuários logados que não são organizadores veem e baixam **apenas materiais publicados**. Rascunhos respondem `404` para eles (a existência não é revelada) e o filtro `publicado=false` não os expõe.
- É preciso estar logado para consultar ou baixar; visitantes recebem `401`.
- A sessão do material, se informada, precisa ser do mesmo evento (senão `422`).
- Excluir um material apaga o registro e o arquivo. Excluir um **evento** apaga seus materiais e a pasta dele. Excluir uma **sessão** mantém o material no evento (só perde o vínculo com a sessão).
- O arquivo não pode ser trocado; para substituir, exclua e envie de novo. Dá para editar título, descrição e sessão.

## Endpoints

```
GET    /materiais/regras                       formatos e limites
POST   /eventos/{evento_id}/materiais          multipart: arquivo, titulo, descricao?, categoria?, sessao_id?, publicar?
GET    /eventos/{evento_id}/materiais          ?sessao_id=&categoria=&publicado=
GET    /materiais                              ?evento_id=&sessao_id=&categoria=&publicado=
GET    /materiais/{id}                         metadados
GET    /materiais/{id}/arquivo                 conteúdo (foto: inline; demais: download)
PATCH  /materiais/{id}                         {"titulo", "descricao", "sessao_id"}
POST   /materiais/{id}/publicar
POST   /materiais/{id}/despublicar
DELETE /materiais/{id}
```

Como o download exige o token de login, a interface busca o arquivo com `fetch` e o entrega
a partir de um blob local; um link direto sem o cabeçalho `Authorization` retornaria `401`.

## Armazenamento

- Os arquivos ficam em `UPLOAD_DIR` (padrão `./uploads`, já no `.gitignore`), em `eventos/<id>/`. O banco guarda só os metadados (tabela `materiais`, em `sql/init.sql` e `app/models.py`). Bancos existentes ganham a tabela automaticamente na inicialização (`create_all`).
- **Render (plano gratuito):** o disco é efêmero — os arquivos somem a cada novo deploy ou reinício. Para uma apresentação isso costuma bastar; para uso real, anexe um *Persistent Disk* ao serviço e aponte `UPLOAD_DIR` para ele (ou migre o armazenamento para um serviço de objetos, como S3).

## Como testar manualmente

1. Entre como organizador, crie um evento e abra **Materiais dos eventos**.
2. Selecione o evento, escolha uma foto e um PDF e clique em **Enviar**. Tente também um `.exe`: deve ser recusado.
3. Os itens aparecem como **Rascunho**. Clique em **Publicar** na foto.
4. Em outra aba anônima, entre como participante: só a foto aparece, e é possível ampliá-la ou baixá-la.
5. Volte ao organizador e use **Despublicar**, **Editar** e **Excluir**.

## Testes automáticos

```
python -m pytest tests/test_materiais.py -q
```

Cobrem envio e gravação por evento, todos os formatos aceitos, formatos proibidos, conteúdo falso,
arquivo vazio, limite de tamanho (inclusive no valor exato), categoria, permissões por perfil,
rascunho × publicado, download e cabeçalhos, edição, exclusão (material, evento e sessão) e a
integração da interface.
