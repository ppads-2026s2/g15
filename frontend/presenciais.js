/* Sprint 4 — participantes presenciais, sem inscrição prévia (área do organizador).
   Usa funções globais de app.js (api, toast, state, escapeHTML, formatDateTime)
   e de sprint3.js (window.canOrganize). Deve ser carregado depois dos dois. */
const walkin = { lista: null };
const w4 = selector => document.querySelector(selector);

// ---------------------------------------------------------------------------
// Selects de evento e sessão (formulário de cadastro e filtros da lista)
// ---------------------------------------------------------------------------
function fillEventSessionSelects(form, textoSessaoVazia) {
  const evento = form.elements.evento_id;
  const sessao = form.elements.sessao_id;
  const eventoAnterior = evento.value;
  const sessaoAnterior = sessao.value;
  evento.innerHTML = '<option value="">Selecione um evento</option>' +
    state.eventos
      .filter(e => e.status !== 'cancelado' || form.id === 'walkinFilters')
      .map(e => `<option value="${e.id}">${escapeHTML(e.nome)}</option>`).join('');
  evento.value = eventoAnterior;
  const sessoes = state.sessoes.filter(s => evento.value && String(s.evento_id) === evento.value);
  sessao.innerHTML = `<option value="">${textoSessaoVazia}</option>` +
    sessoes.map(s => `<option value="${s.id}">${escapeHTML(s.titulo)} — ${formatDateTime(s.data_hora_inicio)}</option>`).join('');
  sessao.value = sessoes.some(s => String(s.id) === sessaoAnterior) ? sessaoAnterior : '';
}

function populateWalkinSelects() {
  fillEventSessionSelects(w4('#walkinForm'), 'Evento todo');
  fillEventSessionSelects(w4('#walkinFilters'), 'Todas as sessões');
}

// ---------------------------------------------------------------------------
// Consulta dos participantes presenciais do evento
// ---------------------------------------------------------------------------
function clearWalkinList() {
  walkin.lista = null;
  w4('#walkinCount').textContent = '';
  w4('#walkinResults').innerHTML = '<p>Selecione um evento para consultar os participantes presenciais.</p>';
}

async function loadWalkins() {
  if (!window.canOrganize()) return;
  const f = w4('#walkinFilters').elements;
  if (!f.evento_id.value) { clearWalkinList(); return; }
  const params = new URLSearchParams();
  if (f.sessao_id.value) params.set('sessao_id', f.sessao_id.value);
  if (f.busca.value.trim()) params.set('busca', f.busca.value.trim());
  try {
    walkin.lista = await api(`/eventos/${f.evento_id.value}/participantes-presenciais${params.size ? '?' + params : ''}`);
    renderWalkins();
  } catch (error) { toast(error.message, true); }
}

function renderWalkins() {
  const { total, itens } = walkin.lista;
  w4('#walkinCount').textContent = `(${total})`;
  w4('#walkinResults').innerHTML = itens.length
    ? `<table><thead><tr><th>Participante</th><th>Documento</th><th>Sessão</th><th>Tipo</th><th>Cadastrado em</th></tr></thead><tbody>${itens.map(walkinRow).join('')}</tbody></table>`
    : '<p>Nenhum participante presencial encontrado com esses filtros.</p>';
}

function walkinRow(item) {
  return `<tr>
    <td>${escapeHTML(item.nome)}<small>${escapeHTML(item.email)}${item.telefone ? ' · ' + escapeHTML(item.telefone) : ''}</small></td>
    <td>${item.documento ? escapeHTML(item.documento) : '—'}</td>
    <td>${item.sessao_titulo ? escapeHTML(item.sessao_titulo) : 'Evento todo'}</td>
    <td><span class="badge gold">Não inscrito</span></td>
    <td>${formatDateTime(item.registrado_em)}</td></tr>`;
}

// ---------------------------------------------------------------------------
// Cadastro de participante sem inscrição
// ---------------------------------------------------------------------------
w4('#walkinForm').addEventListener('submit', async event => {
  event.preventDefault();
  if (!window.canOrganize()) return;
  const form = event.currentTarget;
  const f = form.elements;
  if (!f.evento_id.value) { toast('Selecione o evento.', true); return; }
  if (!f.nome.value.trim()) { toast('Informe o nome do participante.', true); return; }
  if (!f.email.value.trim()) { toast('Informe o e-mail do participante.', true); return; }
  const botao = w4('#walkinSubmit');
  botao.disabled = true;
  try {
    const criado = await api('/participantes-presenciais', {
      method: 'POST',
      body: JSON.stringify({
        evento_id: Number(f.evento_id.value),
        sessao_id: f.sessao_id.value ? Number(f.sessao_id.value) : null,
        nome: f.nome.value.trim(),
        email: f.email.value.trim(),
        documento: f.documento.value.trim() || null,
        telefone: f.telefone.value.trim() || null
      })
    });
    toast(`${criado.nome} cadastrado(a) no evento.`);
    // Mantém evento e sessão para agilizar o próximo cadastro na porta.
    ['nome', 'email', 'documento', 'telefone'].forEach(campo => { f[campo].value = ''; });
    f.nome.focus();
    // Mostra a lista do evento recém-usado.
    const filtros = w4('#walkinFilters').elements;
    filtros.evento_id.value = String(criado.evento_id);
    populateWalkinSelects();
    filtros.sessao_id.value = '';
    filtros.busca.value = '';
    await loadWalkins();
  } catch (error) { toast(error.message, true); }
  finally { botao.disabled = false; }
});

w4('#walkinForm [name=evento_id]').addEventListener('change', populateWalkinSelects);
w4('#walkinClear').addEventListener('click', () => {
  const form = w4('#walkinForm');
  form.reset();
  populateWalkinSelects();
});

// ---------------------------------------------------------------------------
// Eventos da página
// ---------------------------------------------------------------------------
document.addEventListener('click', event => {
  if (event.target.closest('[data-view="presenciais"]')) { populateWalkinSelects(); loadWalkins(); }
});
w4('#walkinFilters [name=evento_id]').addEventListener('change', () => { populateWalkinSelects(); loadWalkins(); });
w4('#walkinFilters').addEventListener('submit', event => { event.preventDefault(); loadWalkins(); });
// Ao entrar ou sair da conta, limpa a lista para não mostrar dados de outra pessoa.
w4('#authButton').addEventListener('click', () => {
  clearWalkinList();
  w4('#walkinForm').reset();
});
