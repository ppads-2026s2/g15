/* Sprint 4 — gestão de presença dos inscritos (organizadores e voluntários).
   Usa funções globais de app.js (api, toast, state, escapeHTML, formatDateTime)
   e de sprint3.js (window.canControlAttendance). Deve ser carregado depois dos dois. */
const presenca = { lista: null };
const p4 = selector => document.querySelector(selector);
const situacaoLabel = s => ({ presente: 'Presente', ausente: 'Ausente', pendente: 'Pendente' })[s] || s;
const situacaoClass = s => ({ presente: 'success', ausente: 'red', pendente: 'gold' })[s] || 'neutral';

// ---------------------------------------------------------------------------
// Filtros: evento e sessão
// ---------------------------------------------------------------------------
function populateAttendanceSelects() {
  const form = p4('#attendanceFilters');
  const evento = form.elements.evento_id;
  const sessao = form.elements.sessao_id;
  const eventoAnterior = evento.value;
  const sessaoAnterior = sessao.value;
  evento.innerHTML = '<option value="">Selecione um evento</option>' +
    state.eventos.map(e => `<option value="${e.id}">${escapeHTML(e.nome)}</option>`).join('');
  evento.value = eventoAnterior;
  const sessoes = state.sessoes.filter(s => evento.value && String(s.evento_id) === evento.value);
  sessao.innerHTML = '<option value="">Todas as sessões</option>' +
    sessoes.map(s => `<option value="${s.id}">${escapeHTML(s.titulo)} — ${formatDateTime(s.data_hora_inicio)}</option>`).join('');
  sessao.value = sessoes.some(s => String(s.id) === sessaoAnterior) ? sessaoAnterior : '';
}

// ---------------------------------------------------------------------------
// Consulta da lista de inscritos do evento com a situação de presença
// ---------------------------------------------------------------------------
async function loadAttendance() {
  if (!window.canControlAttendance()) return;
  const f = p4('#attendanceFilters').elements;
  if (!f.evento_id.value) {
    presenca.lista = null;
    p4('#attendanceSummary').innerHTML = '';
    p4('#attendanceResults').innerHTML = '<p>Selecione um evento para consultar a lista de presença.</p>';
    return;
  }
  const params = new URLSearchParams();
  if (f.sessao_id.value) params.set('sessao_id', f.sessao_id.value);
  if (f.situacao.value) params.set('situacao', f.situacao.value);
  try {
    presenca.lista = await api(`/eventos/${f.evento_id.value}/presencas${params.size ? '?' + params : ''}`);
    renderAttendance();
  } catch (error) { toast(error.message, true); }
}

function renderAttendance() {
  const { resumo, itens } = presenca.lista;
  const pct = n => (resumo.total_inscritos ? Math.round((100 * n) / resumo.total_inscritos) : 0);
  p4('#attendanceSummary').innerHTML = `
    <div class="attendance-card"><small>Inscritos confirmados</small><strong>${resumo.total_inscritos}</strong></div>
    <div class="attendance-card"><small>Presentes</small><strong>${resumo.presentes}</strong><span class="badge success">${pct(resumo.presentes)}%</span></div>
    <div class="attendance-card"><small>Ausentes</small><strong>${resumo.ausentes}</strong><span class="badge red">${pct(resumo.ausentes)}%</span></div>
    <div class="attendance-card"><small>Pendentes</small><strong>${resumo.pendentes}</strong><span class="badge gold">${pct(resumo.pendentes)}%</span></div>`;
  p4('#attendanceResults').innerHTML = itens.length
    ? `<table><thead><tr><th>Participante</th><th>Sessão</th><th>Situação</th><th>Registro</th><th>Ações</th></tr></thead><tbody>${itens.map(attendanceRow).join('')}</tbody></table>`
    : '<p>Nenhum inscrito confirmado encontrado com esses filtros.</p>';
}

function attendanceRow(item) {
  const p = item.presenca;
  const registro = !p ? '—'
    : `Registrado em ${formatDateTime(p.registrada_em)}` +
      (p.observacao ? `<small>Obs.: ${escapeHTML(p.observacao)}</small>` : '') +
      (p.atualizada_em ? `<small>Corrigido em ${formatDateTime(p.atualizada_em)} — motivo: ${escapeHTML(p.motivo_correcao)}</small>` : '');
  const acoes = !p
    ? `<div class="row-actions">
         <button type="button" class="primary-button" data-attendance="${item.sessao.id}:${item.inscricao_id}:true">Presente</button>
         <button type="button" class="secondary-button" data-attendance="${item.sessao.id}:${item.inscricao_id}:false">Ausente</button>
       </div>`
    : `<button type="button" class="secondary-button" data-attendance-fix="${p.id}">Corrigir</button>`;
  return `<tr>
    <td>${escapeHTML(item.usuario.nome)}<small>${escapeHTML(item.usuario.email)}</small></td>
    <td>${escapeHTML(item.sessao.titulo)}<small>${formatDateTime(item.sessao.data_hora_inicio)}</small></td>
    <td><span class="badge ${situacaoClass(item.situacao)}">${situacaoLabel(item.situacao)}</span></td>
    <td>${registro}</td>
    <td>${acoes}</td></tr>`;
}

// ---------------------------------------------------------------------------
// Confirmação de presença (individual ou todos os pendentes da sessão)
// ---------------------------------------------------------------------------
async function registerAttendance(sessaoId, registros, mensagem, botao) {
  if (botao) botao.disabled = true;
  try {
    await api(`/sessoes/${sessaoId}/presencas`, { method: 'POST', body: JSON.stringify({ registros }) });
    toast(mensagem);
    await loadAttendance();
  } catch (error) {
    toast(error.message, true);
    if (botao) botao.disabled = false;
  }
}

p4('#markAllPresent').addEventListener('click', event => {
  if (!window.canControlAttendance()) return;
  const sessaoId = p4('#attendanceFilters').elements.sessao_id.value;
  if (!sessaoId) { toast('Selecione uma sessão para marcar os pendentes de uma vez.', true); return; }
  const pendentes = (presenca.lista?.itens || [])
    .filter(i => i.situacao === 'pendente' && String(i.sessao.id) === sessaoId);
  if (!pendentes.length) { toast('Não há inscritos pendentes nesta sessão. Clique em Consultar para atualizar a lista.'); return; }
  if (!confirm(`Marcar ${pendentes.length} participante(s) como presente(s)?`)) return;
  registerAttendance(
    sessaoId,
    pendentes.map(i => ({ inscricao_id: i.inscricao_id, presente: true })),
    `${pendentes.length} presença(s) registrada(s).`,
    event.currentTarget
  );
});

// ---------------------------------------------------------------------------
// Atualização e correção de um registro
// ---------------------------------------------------------------------------
function openAttendanceFix(presencaId) {
  const item = presenca.lista?.itens.find(i => i.presenca?.id === presencaId);
  if (!item) return;
  const form = p4('#presencaForm');
  form.reset();
  form.elements.presenca_id.value = presencaId;
  form.elements.presente.value = String(!item.presenca.presente); // sugere a situação oposta
  form.elements.observacao.value = item.presenca.observacao || '';
  p4('#presencaDescription').textContent =
    `${item.usuario.nome} — ${item.sessao.titulo}. Situação atual: ${situacaoLabel(item.situacao)}.`;
  p4('#presencaDialog').showModal();
}

p4('#presencaForm').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const botao = form.querySelector('button[type="submit"]');
  botao.disabled = true;
  try {
    await api(`/presencas/${form.elements.presenca_id.value}`, {
      method: 'PUT',
      body: JSON.stringify({
        presente: form.elements.presente.value === 'true',
        observacao: form.elements.observacao.value,
        motivo: form.elements.motivo.value.trim()
      })
    });
    p4('#presencaDialog').close();
    toast('Registro de presença corrigido.');
    await loadAttendance();
  } catch (error) { toast(error.message, true); }
  finally { botao.disabled = false; }
});

// ---------------------------------------------------------------------------
// Eventos da página
// ---------------------------------------------------------------------------
document.addEventListener('click', event => {
  if (event.target.closest('[data-view="presenca"]')) { populateAttendanceSelects(); loadAttendance(); }
  const marcar = event.target.closest('[data-attendance]');
  if (marcar && window.canControlAttendance()) {
    const [sessaoId, inscricaoId, presente] = marcar.dataset.attendance.split(':');
    registerAttendance(
      sessaoId,
      [{ inscricao_id: Number(inscricaoId), presente: presente === 'true' }],
      presente === 'true' ? 'Presença confirmada.' : 'Ausência registrada.',
      marcar
    );
  }
  const corrigir = event.target.closest('[data-attendance-fix]');
  if (corrigir && window.canControlAttendance()) openAttendanceFix(Number(corrigir.dataset.attendanceFix));
});
p4('#attendanceFilters [name=evento_id]').addEventListener('change', () => { populateAttendanceSelects(); loadAttendance(); });
p4('#attendanceFilters').addEventListener('submit', event => { event.preventDefault(); loadAttendance(); });
// Ao entrar ou sair da conta, limpa a lista para não mostrar dados de outra pessoa.
p4('#authButton').addEventListener('click', () => {
  presenca.lista = null;
  p4('#attendanceSummary').innerHTML = '';
  p4('#attendanceResults').innerHTML = '<p>Selecione um evento para consultar a lista de presença.</p>';
});
