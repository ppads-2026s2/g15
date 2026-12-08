/* Sprint 3 v2 — inscrições, autenticação e gestão visual integrada à API. */
const sprint3 = { user: null, authMode: 'login', minhas: [], filtro: {}, catalogo: [], usuarios: [] };
const s3 = selector => document.querySelector(selector);
const safe = value => escapeHTML(value ?? '');
const ativo = i => i.status === 'confirmada' || i.status === 'lista_espera';
const rotulo = status => ({ confirmada: 'Confirmada', lista_espera: 'Fila de espera', cancelada: 'Cancelada' })[status] || status;
window.canOrganize = () => sprint3.user?.papel === 'organizador';
// Organizadores e voluntários podem usar a tela de Controle de presença.
window.canControlAttendance = () => ['organizador', 'voluntario'].includes(sprint3.user?.papel);
const isParticipant = () => ['participante', 'voluntario'].includes(sprint3.user?.papel);
const perfilLabel = papel => ({organizador:'Coordenador', participante:'Aluno', voluntario:'Voluntário'})[papel] || 'Visitante';
function updateIdentity() {
  const organizer = window.canOrganize();
  document.querySelectorAll('.organizer-only').forEach(el => { el.hidden = !organizer; });
  document.querySelectorAll('.participant-only').forEach(el => { el.hidden = !isParticipant(); });
  document.querySelectorAll('.attendance-staff').forEach(el => { el.hidden = !window.canControlAttendance(); });
  s3('#sessionName').textContent = sprint3.user?.nome || 'Visitante';
  s3('#sessionRole').textContent = perfilLabel(sprint3.user?.papel);
  s3('#authButton').textContent = sprint3.user ? 'Sair' : 'Entrar';
  const current = document.querySelector('.view.active');
  if (!current || current.hidden) showView('catalogo');
}
async function restoreSession() {
  if (sessionStorage.getItem('g15_token')) {
    try { sprint3.user = await api('/auth/me'); }
    catch { sessionStorage.removeItem('g15_token'); sprint3.user = null; }
  }
  updateIdentity();
  await refreshRegistrations();
}
function openLogin() {
  sessionStorage.setItem('g15_return_view', document.querySelector('.view.active')?.id.replace(/View$/, '') || 'catalogo');
  window.location.assign('/login');
}
s3('#authButton').addEventListener('click', async () => {
  if (sprint3.user) {
    sessionStorage.removeItem('g15_token'); sprint3.user = null; sprint3.minhas = []; sprint3.usuarios = [];
    s3('#usersResults').textContent = '';
    s3('#managementResults').textContent = '';
    updateIdentity(); renderCatalog(); showView('catalogo'); toast('Sessão encerrada.');
  } else { openLogin(); }
});
function populateSelects() {
  for (const name of ['#catalogFilters [name=evento_id]', '#managementFilters [name=evento_id]']) {
    const el = s3(name); const previous = el.value;
    el.innerHTML = `<option value="">${name.startsWith('#catalog') ? 'Todos os eventos' : 'Selecione um evento'}</option>` +
      state.eventos.map(e => `<option value="${e.id}">${safe(e.nome)}</option>`).join('');
    el.value = previous;
  }
  const el = s3('#managementFilters [name=sessao_id]'); const prev = el.value;
  const selected = s3('#managementFilters [name=evento_id]').value;
  el.innerHTML = '<option value="">Todas as sessões</option>' + state.sessoes.filter(i => !selected || String(i.evento_id) === selected).map(i => `<option value="${i.id}">${safe(i.titulo)}</option>`).join('');
  el.value = prev;
}
async function loadCatalog() {
  const params = new URLSearchParams();
  for (const [key, val] of Object.entries(sprint3.filtro)) { if (val !== '' && val !== false && val != null) params.set(key, val); }
  try { sprint3.catalogo = await api(`/sessoes${params.size ? '?' + params : ''}`); renderCatalog(); }
  catch (error) { toast(error.message, true); }
}
function renderCatalog() {
  const items = sprint3.catalogo;
  s3('#catalogCount').textContent = `(${items.length})`;
  const mine = new Map(sprint3.minhas.filter(ativo).map(i => [i.sessao_id, i]));
  s3('#catalogList').innerHTML = items.length ? items.map(item => {
    const own = mine.get(item.id), available = item.vagas_disponiveis;
    const ended = new Date(item.data_hora_inicio) <= new Date();
    const button = !sprint3.user ? '<button class="primary-button" data-login-required>Entre para se inscrever</button>'
      : !isParticipant() ? '<span class="s3-muted">Inscrições disponíveis para participantes</span>'
      : own ? `<button class="secondary-button" data-cancel-session="${item.id}">Cancelar inscrição</button>`
      : ended ? '<button class="secondary-button" disabled>Sessão iniciada</button>'
      : `<button class="primary-button" data-enroll="${item.id}">${available > 0 ? 'Reservar vaga' : 'Entrar na fila de espera'}</button>`;
    const date = new Date(item.data_hora_inicio);
    return `<article class="session-card"><div class="session-date"><strong>${String(date.getDate()).padStart(2, '0')}</strong><span>${date.toLocaleDateString('pt-BR', {month:'short'}).replace('.', '')} ${date.getFullYear()}</span></div>
      <div class="session-body"><p class="session-event">${safe(item.evento_nome)}</p><h3>${safe(item.titulo)}</h3>${item.descricao || item.tipo ? `<p>${safe(item.descricao || item.tipo)}</p>` : ''}
      <p>${safe(item.espaco_nome)} · ${date.toLocaleTimeString('pt-BR', {hour:'2-digit',minute:'2-digit'})}</p>
      ${own ? `<p class="s3-status">Sua inscrição: ${rotulo(own.status)}${own.posicao_fila ? ` (posição ${own.posicao_fila})` : ''}</p>` : ''}</div>
      <div class="session-action"><span class="badge ${ended ? 'neutral' : available > 0 ? 'success' : 'gold'}">${ended ? 'Inscrições encerradas' : available > 0 ? `${available} vagas disponíveis` : 'Lista de espera'}</span>${button}${item.lista_espera && !ended ? `<small>${item.lista_espera} na lista de espera</small>` : ''}</div></article>`;
  }).join('') : '<p>Nenhuma sessão encontrada. Experimente outros filtros.</p>';
}
async function refreshRegistrations() {
  if (!sprint3.user) { sprint3.minhas = []; renderCatalog(); return; }
  try {
    sprint3.minhas = await api('/inscricoes/minhas?incluir_canceladas=true');
    renderMine(); renderCatalog();
  } catch (error) { toast(`Não foi possível carregar inscrições: ${error.message}`, true); }
}
function renderMine() {
  const canceled = s3('#includeCanceled').checked;
  const list = sprint3.minhas.filter(item => canceled || ativo(item));
  s3('#myRegistrations').innerHTML = list.length ? list.map(item => `<article class="session-card">
    <span class="badge ${item.status === 'confirmada' ? 'success' : item.status === 'cancelada' ? 'neutral' : 'gold'}">${rotulo(item.status)}</span>
    <h3>${safe(item.sessao.titulo)}</h3><p>${safe(item.sessao.evento_nome)} · ${safe(item.sessao.espaco_nome)}</p>
    <p>${formatDateTime(item.sessao.data_hora_inicio)}</p>
    ${item.posicao_fila ? `<p><strong>Posição na fila: ${item.posicao_fila}</strong></p>` : ''}
    ${item.status === 'confirmada' ? `<button class="primary-button" data-checkin-ticket="${item.id}">Ver identificador de check-in</button>` : ''}
    ${ativo(item) ? `<button class="secondary-button" data-cancel-id="${item.id}">Cancelar inscrição</button>` : ''}
    </article>`).join('') : '<p>Nenhuma inscrição para exibir. Explore o catálogo e reserve uma vaga.</p>';
}
async function registrationAction(path, method) {
  if (!confirm(method === 'DELETE' ? 'Deseja cancelar esta inscrição?' : 'Confirma sua inscrição na sessão?')) return;
  try {
    const result = await api(path, { method });
    const message = method === 'POST' ? result.status === 'confirmada' ? 'Inscrição confirmada!' : `Você entrou na fila de espera (posição ${result.posicao_fila}).`
      : result.promovidas_total ? `Inscrição cancelada. ${result.promovidas_total} pessoa(s) promovida(s) da fila.` : 'Inscrição cancelada.';
    await loadCatalog(); await refreshRegistrations();
    if (window.canOrganize()) await loadManagement();
    toast(message);
  } catch (error) { toast(error.message, true); }
}
s3('#catalogFilters').addEventListener('submit', event => {
  event.preventDefault(); const form = new FormData(event.currentTarget);
  sprint3.filtro = Object.fromEntries(form.entries()); sprint3.filtro.apenas_com_vagas = event.currentTarget.elements.apenas_com_vagas.checked;
  loadCatalog();
});
s3('#clearFilters').addEventListener('click', () => { s3('#catalogFilters').reset(); sprint3.filtro = {}; loadCatalog(); });
s3('#includeCanceled').addEventListener('change', renderMine);
s3('#managementFilters [name=evento_id]').addEventListener('change', populateSelects);
s3('#managementFilters').addEventListener('submit', event => { event.preventDefault(); loadManagement(); });
async function loadManagement() {
  if (!window.canOrganize()) return;
  const f = s3('#managementFilters').elements;
  if (!f.evento_id.value) { s3('#managementResults').textContent = 'Selecione um evento.'; return; }
  const params = new URLSearchParams();
  if (f.status.value) params.set('status', f.status.value);
  if (f.sessao_id.value) params.set('sessao_id', f.sessao_id.value);
  if (f.incluir_canceladas.checked || f.status.value === 'cancelada') params.set('incluir_canceladas', 'true');
  try {
    const data = await api(`/eventos/${f.evento_id.value}/inscricoes?${params}`);
    s3('#managementResults').innerHTML = data.length ? `<table><thead><tr><th>Participante</th><th>Sessão</th><th>Status</th><th>Fila</th><th>Ações</th></tr></thead><tbody>${data.map(item => `<tr><td>${safe(item.usuario.nome)}<small>${safe(item.usuario.email)}</small></td><td>${safe(item.sessao.titulo)}</td><td>${rotulo(item.status)}</td><td>${item.posicao_fila || '—'}</td><td>${ativo(item) ? `<button class="secondary-button" data-cancel-id="${item.id}">Cancelar</button>` : '—'}</td></tr>`).join('')}</tbody></table>` : '<p>Nenhuma inscrição encontrada.</p>';
  } catch (error) { toast(error.message, true); }
}
document.addEventListener('click', event => {
  const usersNav = event.target.closest('[data-view="usuarios"]');
  if (usersNav) loadUsers();
  const login = event.target.closest('[data-login-required]');
  if (login) openLogin();
  const enroll = event.target.closest('[data-enroll]');
  if (enroll) registrationAction(`/sessoes/${enroll.dataset.enroll}/inscricao`, 'POST');
  const cancel = event.target.closest('[data-cancel-session]');
  if (cancel) registrationAction(`/sessoes/${cancel.dataset.cancelSession}/inscricao`, 'DELETE');
  const cancelId = event.target.closest('[data-cancel-id]');
  if (cancelId) registrationAction(`/inscricoes/${cancelId.dataset.cancelId}`, 'DELETE');
});
const originalRenderAll = renderAll;
renderAll = function () { originalRenderAll(); populateSelects(); if (!Object.keys(sprint3.filtro).length) sprint3.catalogo = state.sessoes; renderCatalog(); };
restoreSession().then(() => {
  const target = sessionStorage.getItem('g15_return_view');
  sessionStorage.removeItem('g15_return_view');
  const view = target && document.getElementById(`${target}View`);
  showView(view && !view.hidden ? target : window.canOrganize() ? 'dashboard' : 'catalogo');
});

async function loadUsers() {
  if (!window.canOrganize()) return;
  s3('#usersResults').textContent = 'Carregando usuários…';
  try {
    sprint3.usuarios = await api('/auth/usuarios');
    renderUsers();
  } catch (error) {
    sprint3.usuarios = [];
    s3('#usersResults').textContent = error.message;
  }
}

function renderUsers() {
  const term = s3('#searchUsers').value.trim().toLowerCase();
  const users = sprint3.usuarios.filter(u => `${u.nome} ${u.email}`.toLowerCase().includes(term));
  s3('#usersResults').innerHTML = users.length ? `<table><thead><tr><th>Nome</th><th>E-mail</th><th>Situação</th><th>Perfil</th><th>Ação</th></tr></thead><tbody>${users.map(u => `<tr>
    <td>${safe(u.nome)}${u.id === sprint3.user.id ? ' (você)' : ''}</td><td>${safe(u.email)}</td>
    <td>${u.ativo ? 'Ativo' : 'Inativo'}</td><td><select class="profile-select" aria-label="Perfil de ${safe(u.nome)}" data-user-profile="${u.id}" ${u.id === sprint3.user.id ? 'disabled' : ''}>
      <option value="participante" ${u.papel === 'participante' ? 'selected' : ''}>Aluno</option>
      <option value="voluntario" ${u.papel === 'voluntario' ? 'selected' : ''}>Voluntário</option>
      <option value="organizador" ${u.papel === 'organizador' ? 'selected' : ''}>Coordenador</option>
    </select></td><td><button type="button" class="secondary-button" data-save-profile="${u.id}" ${u.id === sprint3.user.id ? 'disabled' : ''}>Salvar perfil</button></td></tr>`).join('')}</tbody></table>` : '<p>Nenhum usuário encontrado.</p>';
}

s3('#searchUsers').addEventListener('input', renderUsers);
s3('#refreshUsers').addEventListener('click', loadUsers);
let pendingProfile = null;
document.addEventListener('click', event => {
  const button = event.target.closest('[data-save-profile]');
  if (!button || !window.canOrganize()) return;
  const id = Number(button.dataset.saveProfile);
  const user = sprint3.usuarios.find(u => u.id === id);
  if (!user) return;
  const papel = s3(`[data-user-profile="${id}"]`).value;
  if (papel === user.papel) { toast('O usuário já possui esse perfil.'); return; }
  const label = perfilLabel(papel);
  pendingProfile = {id, papel};
  s3('#profileDescription').textContent = `Alterar o perfil de ${user.nome} (${user.email}) para ${label}? ${papel === 'organizador' ? 'Essa conta poderá criar, alterar e excluir espaços, eventos, sessões e gerenciar inscrições.' : 'Essa conta passará a ter acesso somente às funções de participante.'}`;
  s3('#profileDialog').showModal();
});
s3('#profileForm').addEventListener('submit', async event => {
  event.preventDefault();
  if (!pendingProfile || !window.canOrganize()) return;
  const {id, papel} = pendingProfile;
  const button = event.currentTarget.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await api(`/auth/usuarios/${id}/perfil`, {method:'PATCH',body:JSON.stringify({papel})});
    pendingProfile = null;
    s3('#profileDialog').close();
    await loadUsers();
    toast('Perfil atualizado. A pessoa deve atualizar a página para ver os menus.');
  } catch (error) { toast(error.message,true); }
  finally { button.disabled = false; }
});
