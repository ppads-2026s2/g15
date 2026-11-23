/* Materiais dos eventos — envio, gerenciamento e publicação de arquivos.
   Usa funções globais de app.js (api, toast, state, escapeHTML, formatDateTime,
   normalizeError, icons) e de sprint3.js (sprint3, window.canOrganize).
   Deve ser carregado depois dos dois. Tudo fica dentro de uma função para não
   colidir com nomes globais dos outros scripts. */
(() => {
  'use strict';

  const q = selector => document.querySelector(selector);
  const mat = { regras: [], lista: [], miniaturas: new Map() };
  const CATEGORIAS = {
    foto: { rotulo: 'Foto', icone: '🖼' },
    slide: { rotulo: 'Slide', icone: '📊' },
    documento: { rotulo: 'Documento', icone: '📄' },
  };
  // Mesma ordem usada pelo servidor para decidir a categoria de um arquivo.
  const ORDEM_AUTOMATICA = ['foto', 'documento', 'slide'];

  const token = () => sessionStorage.getItem('g15_token');
  const logado = () => Boolean(token() && sprint3.user);
  const organizador = () => window.canOrganize?.() === true;
  const cabecalhos = () => (token() ? { Authorization: `Bearer ${token()}` } : {});

  function formatarBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1).replace('.0', '')} MB`;
  }

  // ---------------------------------------------------------------------
  // Regras de formato e tamanho (vêm da API, que é quem decide)
  // ---------------------------------------------------------------------
  async function carregarRegras() {
    if (!logado() || mat.regras.length) return;
    try {
      mat.regras = await api('/materiais/regras');
    } catch (error) {
      return; // sem as regras, só a validação do servidor vale
    }
    q('#materialRules').textContent = 'Formatos aceitos — ' + mat.regras.map(r =>
      `${r.rotulo}: ${r.extensoes.map(e => '.' + e).join(' ')} (até ${formatarBytes(r.tamanho_maximo_bytes)})`
    ).join(' · ');
    const todas = [...new Set(mat.regras.flatMap(r => r.extensoes))];
    q('#materialUploadForm').elements.arquivos.accept = todas.map(e => '.' + e).join(',');
  }

  function validarLocalmente(arquivo, categoria) {
    if (!mat.regras.length) return null;
    const extensao = arquivo.name.includes('.') ? arquivo.name.split('.').pop().toLowerCase() : '';
    const candidatas = categoria ? [categoria] : ORDEM_AUTOMATICA;
    const regra = candidatas
      .map(c => mat.regras.find(r => r.categoria === c))
      .find(r => r && r.extensoes.includes(extensao));
    if (!regra) return categoria
      ? `.${extensao || '?'} não é aceito como ${CATEGORIAS[categoria].rotulo.toLowerCase()}.`
      : `Formato não permitido (.${extensao || '?'}).`;
    if (arquivo.size === 0) return 'O arquivo está vazio.';
    if (arquivo.size > regra.tamanho_maximo_bytes) {
      return `${formatarBytes(arquivo.size)} excede o limite de ${formatarBytes(regra.tamanho_maximo_bytes)} para ${regra.rotulo.toLowerCase()}.`;
    }
    return null;
  }

  // ---------------------------------------------------------------------
  // Seletores (eventos e sessões)
  // ---------------------------------------------------------------------
  function preencherEventos() {
    const opcoes = state.eventos.map(e => `<option value="${e.id}">${escapeHTML(e.nome)}</option>`).join('');
    for (const [seletor, primeira] of [
      ['#materialUploadForm [name=evento_id]', 'Selecione um evento'],
      ['#materialFilters [name=evento_id]', 'Todos os eventos'],
    ]) {
      const campo = q(seletor);
      const anterior = campo.value;
      campo.innerHTML = `<option value="">${primeira}</option>${opcoes}`;
      campo.value = state.eventos.some(e => String(e.id) === anterior) ? anterior : '';
    }
    preencherSessoes(q('#materialUploadForm [name=evento_id]').value, q('#materialUploadForm [name=sessao_id]'));
  }

  function preencherSessoes(eventoId, campo, selecionada = '') {
    const sessoes = state.sessoes.filter(s => eventoId && String(s.evento_id) === String(eventoId));
    campo.innerHTML = '<option value="">Evento inteiro</option>' +
      sessoes.map(s => `<option value="${s.id}">${escapeHTML(s.titulo)} — ${formatDateTime(s.data_hora_inicio)}</option>`).join('');
    campo.value = sessoes.some(s => String(s.id) === String(selecionada)) ? String(selecionada) : '';
  }

  // ---------------------------------------------------------------------
  // Listagem
  // ---------------------------------------------------------------------
  async function carregarLista() {
    const area = q('#materialList');
    if (!logado()) {
      mat.lista = [];
      area.innerHTML = '<p>Entre na sua conta para ver os materiais publicados dos eventos.</p>';
      return;
    }
    const filtros = q('#materialFilters').elements;
    const params = new URLSearchParams();
    if (filtros.evento_id.value) params.set('evento_id', filtros.evento_id.value);
    if (filtros.categoria.value) params.set('categoria', filtros.categoria.value);
    if (organizador() && filtros.publicado.value) params.set('publicado', filtros.publicado.value);
    try {
      mat.lista = await api(`/materiais${params.size ? '?' + params : ''}`);
      renderizar();
    } catch (error) {
      toast(error.message, true);
    }
  }

  function agruparPorEvento(lista) {
    const grupos = new Map();
    for (const m of lista) {
      if (!grupos.has(m.evento_id)) grupos.set(m.evento_id, { nome: m.evento_nome, itens: [] });
      grupos.get(m.evento_id).itens.push(m);
    }
    return [...grupos.values()];
  }

  function visual(m) {
    const info = CATEGORIAS[m.categoria];
    return m.categoria === 'foto'
      ? `<button type="button" class="mat-thumb" data-mat-preview="${m.id}" aria-label="Ampliar ${escapeHTML(m.titulo)}"><img alt="" data-miniatura="${m.id}"></button>`
      : `<span class="mat-icon" aria-hidden="true">${info.icone}</span>`;
  }

  function linhaOrganizador(m) {
    const info = CATEGORIAS[m.categoria];
    return `<tr>
      <td><div class="mat-cell">${visual(m)}<div class="main-cell"><strong>${escapeHTML(m.titulo)}</strong><small>${escapeHTML(m.nome_original)}</small></div></div></td>
      <td><span class="badge neutral">${info.icone} ${info.rotulo}</span></td>
      <td>${m.sessao_titulo ? escapeHTML(m.sessao_titulo) : '<span class="s3-muted">Evento inteiro</span>'}</td>
      <td>${formatarBytes(m.tamanho_bytes)}</td>
      <td><span class="badge ${m.publicado ? 'success' : 'gold'}">${m.publicado ? 'Publicado' : 'Rascunho'}</span></td>
      <td><div class="mat-actions">
        <button type="button" class="secondary-button" data-mat-download="${m.id}">Baixar</button>
        <button type="button" class="${m.publicado ? 'secondary-button' : 'primary-button'}" data-mat-${m.publicado ? 'unpublish' : 'publish'}="${m.id}">${m.publicado ? 'Despublicar' : 'Publicar'}</button>
        <button type="button" class="row-action" data-mat-edit="${m.id}" aria-label="Editar material">${icons.edit}</button>
        <button type="button" class="row-action delete" data-mat-delete="${m.id}" aria-label="Excluir material">${icons.trash}</button>
      </div></td></tr>`;
  }

  function cartaoParticipante(m) {
    const info = CATEGORIAS[m.categoria];
    const detalhes = [m.sessao_titulo, formatarBytes(m.tamanho_bytes), m.publicado_em ? `publicado em ${formatDateTime(m.publicado_em)}` : null]
      .filter(Boolean).map(escapeHTML).join(' · ');
    return `<article class="session-card mat-card">
      ${visual(m)}
      <span class="badge neutral">${info.icone} ${info.rotulo}</span>
      <h3>${escapeHTML(m.titulo)}</h3>
      ${m.descricao ? `<p>${escapeHTML(m.descricao)}</p>` : ''}
      <p class="s3-muted">${detalhes}</p>
      <button type="button" class="primary-button" data-mat-download="${m.id}">Baixar</button>
    </article>`;
  }

  function renderizar() {
    const area = q('#materialList');
    if (!mat.lista.length) {
      area.innerHTML = organizador()
        ? '<p>Nenhum material encontrado. Use o formulário acima para enviar o primeiro.</p>'
        : '<p>Ainda não há materiais publicados para os filtros escolhidos.</p>';
      return;
    }
    area.innerHTML = agruparPorEvento(mat.lista).map(grupo => {
      const titulo = `<h3 class="mat-group-title">${escapeHTML(grupo.nome)} <small>${grupo.itens.length} material(is)</small></h3>`;
      return titulo + (organizador()
        ? `<div class="table-wrap"><table><thead><tr><th>Material</th><th>Tipo</th><th>Sessão</th><th>Tamanho</th><th>Situação</th><th></th></tr></thead><tbody>${grupo.itens.map(linhaOrganizador).join('')}</tbody></table></div>`
        : `<div class="session-grid">${grupo.itens.map(cartaoParticipante).join('')}</div>`);
    }).join('');
    carregarMiniaturas();
  }

  // ---------------------------------------------------------------------
  // Download e miniaturas (a API exige o token, então o arquivo é buscado com
  // fetch e exibido/baixado a partir de um blob local)
  // ---------------------------------------------------------------------
  async function buscarArquivo(id) {
    const resposta = await fetch(`/materiais/${id}/arquivo`, { headers: cabecalhos() });
    if (!resposta.ok) {
      const corpo = await resposta.json().catch(() => ({}));
      throw new Error(normalizeError(corpo.detail));
    }
    return resposta.blob();
  }

  async function urlDaFoto(id) {
    if (!mat.miniaturas.has(id)) mat.miniaturas.set(id, URL.createObjectURL(await buscarArquivo(id)));
    return mat.miniaturas.get(id);
  }

  async function carregarMiniaturas() {
    for (const img of document.querySelectorAll('#materialList img[data-miniatura]')) {
      try { img.src = await urlDaFoto(Number(img.dataset.miniatura)); }
      catch { img.replaceWith(Object.assign(document.createElement('span'), { textContent: '🖼' })); }
    }
  }

  async function baixar(id) {
    const material = mat.lista.find(m => m.id === id);
    try {
      const blob = await buscarArquivo(id);
      const link = Object.assign(document.createElement('a'), {
        href: URL.createObjectURL(blob),
        download: material?.nome_original || 'material',
      });
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    } catch (error) { toast(error.message, true); }
  }

  async function ampliar(id) {
    const material = mat.lista.find(m => m.id === id);
    try {
      q('#materialPreviewImg').src = await urlDaFoto(id);
      q('#materialPreviewImg').alt = material?.titulo || '';
      q('#materialPreviewTitle').textContent = material?.titulo || '';
      q('#materialPreview').showModal();
    } catch (error) { toast(error.message, true); }
  }

  function limparMiniaturas() {
    mat.miniaturas.forEach(url => URL.revokeObjectURL(url));
    mat.miniaturas.clear();
  }

  // ---------------------------------------------------------------------
  // Envio (com barra de progresso por arquivo)
  // ---------------------------------------------------------------------
  function enviarArquivo(eventoId, arquivo, campos, aoProgredir) {
    return new Promise((resolve, reject) => {
      const dados = new FormData();
      dados.append('arquivo', arquivo);
      for (const [chave, valor] of Object.entries(campos)) {
        if (valor !== '' && valor != null) dados.append(chave, valor);
      }
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `/eventos/${eventoId}/materiais`);
      if (token()) xhr.setRequestHeader('Authorization', `Bearer ${token()}`);
      xhr.upload.onprogress = e => { if (e.lengthComputable) aoProgredir(Math.round((100 * e.loaded) / e.total)); };
      xhr.onload = () => {
        let corpo = {};
        try { corpo = JSON.parse(xhr.responseText); } catch { /* resposta sem JSON */ }
        if (xhr.status >= 200 && xhr.status < 300) resolve(corpo);
        else reject(new Error(corpo.detail ? normalizeError(corpo.detail) : `Erro ${xhr.status} no envio.`));
      };
      xhr.onerror = () => reject(new Error('Falha de conexão durante o envio.'));
      xhr.send(dados);
    });
  }

  async function enviarSelecionados(evento) {
    evento.preventDefault();
    if (!organizador()) return;
    const form = evento.currentTarget;
    const campos = form.elements;
    const arquivos = [...campos.arquivos.files];
    if (!campos.evento_id.value) { toast('Selecione o evento.', true); return; }
    if (!arquivos.length) { toast('Escolha ao menos um arquivo.', true); return; }

    const botao = q('#materialUploadButton');
    botao.disabled = true;
    const status = q('#materialUploadStatus');
    status.innerHTML = '';
    let enviados = 0;

    for (const arquivo of arquivos) {
      const linha = document.createElement('div');
      linha.className = 'mat-upload-line';
      linha.innerHTML = `<span>${escapeHTML(arquivo.name)} (${formatarBytes(arquivo.size)})</span>`;
      status.append(linha);

      const erro = validarLocalmente(arquivo, campos.categoria.value);
      if (erro) { linha.classList.add('erro'); linha.append(`✖ ${erro}`); continue; }

      const barra = Object.assign(document.createElement('progress'), { max: 100, value: 0 });
      linha.append(barra);
      const nomeSemExtensao = arquivo.name.replace(/\.[^.]+$/, '');
      const titulo = (arquivos.length === 1 && campos.titulo.value.trim()) || nomeSemExtensao;
      try {
        await enviarArquivo(campos.evento_id.value, arquivo, {
          titulo: titulo.slice(0, 150),
          descricao: campos.descricao.value.trim(),
          categoria: campos.categoria.value,
          sessao_id: campos.sessao_id.value,
          publicar: campos.publicar.checked ? 'true' : 'false',
        }, pct => { barra.value = pct; });
        enviados += 1;
        barra.remove();
        linha.classList.add('ok');
        linha.append('✔ Enviado');
      } catch (error) {
        barra.remove();
        linha.classList.add('erro');
        linha.append(`✖ ${error.message}`);
      }
    }

    botao.disabled = false;
    if (enviados) {
      campos.arquivos.value = '';
      campos.titulo.value = '';
      campos.descricao.value = '';
      toast(`${enviados} de ${arquivos.length} arquivo(s) enviado(s).${campos.publicar.checked ? '' : ' Publique para liberar aos participantes.'}`);
      await carregarLista();
    } else {
      toast('Nenhum arquivo foi enviado.', true);
    }
  }

  // ---------------------------------------------------------------------
  // Gerenciamento: publicar, editar, excluir
  // ---------------------------------------------------------------------
  async function alterarPublicacao(id, publicar) {
    try {
      await api(publicar ? `/materiais/${id}/publicar` : `/materiais/${id}/despublicar`, { method: 'POST' });
      toast(publicar ? 'Material publicado para os participantes.' : 'Material voltou para rascunho.');
      await carregarLista();
    } catch (error) { toast(error.message, true); }
  }

  async function excluir(id) {
    const material = mat.lista.find(m => m.id === id);
    if (!confirm(`Excluir "${material?.titulo || 'este material'}"? O arquivo será apagado definitivamente.`)) return;
    try {
      await api(`/materiais/${id}`, { method: 'DELETE' });
      const url = mat.miniaturas.get(id);
      if (url) { URL.revokeObjectURL(url); mat.miniaturas.delete(id); }
      toast('Material excluído.');
      await carregarLista();
    } catch (error) { toast(error.message, true); }
  }

  function abrirEdicao(id) {
    const material = mat.lista.find(m => m.id === id);
    if (!material) return;
    const form = q('#materialForm');
    form.reset();
    form.elements.id.value = id;
    form.elements.titulo.value = material.titulo;
    form.elements.descricao.value = material.descricao || '';
    preencherSessoes(material.evento_id, form.elements.sessao_id, material.sessao_id ?? '');
    q('#materialDialogInfo').textContent = `${material.evento_nome} · ${material.nome_original} (o arquivo não pode ser trocado; para isso, exclua e envie de novo).`;
    q('#materialDialog').showModal();
  }

  async function salvarEdicao(evento) {
    evento.preventDefault();
    if (!organizador()) return;
    const form = evento.currentTarget;
    const botao = form.querySelector('button[type=submit]');
    botao.disabled = true;
    try {
      await api(`/materiais/${form.elements.id.value}`, {
        method: 'PATCH',
        body: JSON.stringify({
          titulo: form.elements.titulo.value,
          descricao: form.elements.descricao.value,
          sessao_id: form.elements.sessao_id.value ? Number(form.elements.sessao_id.value) : null,
        }),
      });
      q('#materialDialog').close();
      toast('Material atualizado.');
      await carregarLista();
    } catch (error) { toast(error.message, true); }
    finally { botao.disabled = false; }
  }

  // ---------------------------------------------------------------------
  // Ligações com o restante do painel
  // ---------------------------------------------------------------------
  async function atualizarTela() {
    q('#materiaisIntro').textContent = organizador()
      ? 'Envie fotos, slides e documentos, organize-os por evento e escolha quando publicá-los para os participantes.'
      : 'Fotos, slides e documentos publicados pela organização, agrupados por evento.';
    if (!logado()) limparMiniaturas();
    await carregarRegras();
    await carregarLista();
  }

  document.addEventListener('click', evento => {
    const alvo = chave => evento.target.closest(`[data-mat-${chave}]`);
    if (evento.target.closest('[data-view="materiais"]')) atualizarTela();
    let botao;
    if ((botao = alvo('download'))) baixar(Number(botao.dataset.matDownload));
    else if ((botao = alvo('preview'))) ampliar(Number(botao.dataset.matPreview));
    else if (organizador()) {
      if ((botao = alvo('publish'))) alterarPublicacao(Number(botao.dataset.matPublish), true);
      else if ((botao = alvo('unpublish'))) alterarPublicacao(Number(botao.dataset.matUnpublish), false);
      else if ((botao = alvo('edit'))) abrirEdicao(Number(botao.dataset.matEdit));
      else if ((botao = alvo('delete'))) excluir(Number(botao.dataset.matDelete));
    }
  });

  q('#materialUploadForm').addEventListener('submit', enviarSelecionados);
  q('#materialUploadForm [name=evento_id]').addEventListener('change', e =>
    preencherSessoes(e.target.value, q('#materialUploadForm [name=sessao_id]')));
  q('#materialFilters').addEventListener('change', carregarLista);
  q('#materialFilters').addEventListener('submit', e => e.preventDefault());
  q('#materialForm').addEventListener('submit', salvarEdicao);
  q('#materialPreview').addEventListener('close', () => { q('#materialPreviewImg').removeAttribute('src'); });

  // Eventos e sessões recarregados (app.js) atualizam os seletores.
  const renderAllOriginal = renderAll;
  renderAll = function () { renderAllOriginal(); preencherEventos(); };

  // Login/logout (sprint3.js) refazem a tela para o novo perfil.
  const updateIdentityOriginal = updateIdentity;
  updateIdentity = function () {
    updateIdentityOriginal();
    if (!logado()) mat.regras = [];
    if (document.querySelector('#materiaisView.active')) atualizarTela();
    else if (!logado()) limparMiniaturas();
  };

  preencherEventos();
})();
