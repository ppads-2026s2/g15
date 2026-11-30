/* Agenda, check-in e carga horária de participações validadas. */
(() => {
  const el = selector => document.querySelector(selector);
  const formData = form => Object.fromEntries(new FormData(form));
  async function run(button, action) {
    if (button) button.disabled = true;
    try { await action(); } catch (error) { toast(error.message, true); }
    finally { if (button) button.disabled = false; }
  }
  function selects() {
    const target = el('#blockForm [name=espaco_id]'); const previous = target.value;
    target.innerHTML = '<option value="">Selecione um espaço</option>' + state.espacos.map(s => `<option value="${s.id}">${escapeHTML(s.nome)}</option>`).join('');
    target.value = previous;
    const checkin = el('#checkinForm [name=sessao_id]'); const selected = checkin.value;
    checkin.innerHTML = '<option value="">Selecione uma sessão</option>' + state.sessoes.map(s => `<option value="${s.id}">${escapeHTML(entityName('eventos', s.evento_id))} — ${escapeHTML(s.titulo)}</option>`).join('');
    checkin.value = selected;
  }
  async function listBlocks() {
    const sid = el('#blockForm [name=espaco_id]').value;
    if (!sid) { el('#blockResults').textContent = 'Selecione um espaço para consultar os bloqueios.'; return; }
    const data = await api(`/espacos/${sid}/bloqueios`);
    if (!window.canOrganize()) return;
    el('#blockResults').innerHTML = data.length ? data.map(b => `<div class="operation-row"><span><strong>${escapeHTML(b.motivo)}</strong><small>${formatDateTime(b.inicio)} — ${formatDateTime(b.fim)}</small></span><button class="secondary-button" data-release-block="${b.id}">Liberar período</button></div>`).join('') : '<p class="s3-muted">Nenhum bloqueio cadastrado.</p>';
  }
  el('#availabilityForm').addEventListener('submit', event => {
    event.preventDefault(); const data = formData(event.target);
    run(event.submitter, async () => {
      const spaces = await api('/disponibilidade?' + new URLSearchParams(data));
      if (!window.canOrganize()) return;
      el('#availabilityResults').innerHTML = spaces.length ? spaces.map(s => `<div class="operation-row"><span><strong>${escapeHTML(s.nome)}</strong><small>${s.capacidade} lugares · ${escapeHTML(s.localizacao || 'Localização não informada')}</small></span><button type="button" class="secondary-button" data-reserve-space="${s.id}">Agendar sessão</button></div>`).join('') : '<p>Nenhum espaço atende ao período e à capacidade informados.</p>';
    });
  });
  el('#blockForm [name=espaco_id]').addEventListener('change', () => run(null, listBlocks));
  el('#blockForm').addEventListener('submit', event => {
    event.preventDefault(); const data = formData(event.target); const id = data.espaco_id; delete data.espaco_id;
    run(event.submitter, async () => { await api(`/espacos/${id}/bloqueios`, {method:'POST',body:JSON.stringify(data)}); await listBlocks(); el('#availabilityResults').textContent = ''; toast('Período bloqueado.'); });
  });
  el('#checkinForm').addEventListener('submit', event => {
    event.preventDefault(); const data = formData(event.target); data.sessao_id = Number(data.sessao_id);
    el('#checkinResult').textContent = '';
    run(event.submitter, async () => {
      try {
        const result = await api('/checkins', {method:'POST',body:JSON.stringify(data)});
        el('#checkinResult').textContent = `${result.mensagem}: ${result.participante} — ${result.sessao}.`;
        event.target.elements.codigo.value = ''; await loadAttendance();
      } catch (error) { el('#checkinResult').textContent = error.message; throw error; }
    });
  });
  el('#copyTicket').addEventListener('click', () => run(null, async () => {
    await navigator.clipboard.writeText(el('#ticketCode').textContent); toast('Identificador copiado.');
  }));
  el('#loadHours').addEventListener('click', event => run(event.currentTarget, async () => {
    const identity = sprint3.user;
    const rows = await api('/relatorios/horas');
    if (sprint3.user !== identity) return;
    el('#hoursResults').innerHTML = rows.length ? `<table><thead><tr><th>Pessoa</th><th>Evento</th><th>Funções</th><th>Sessões</th><th>Carga validada</th></tr></thead><tbody>${rows.map(r => `<tr><td>${escapeHTML(r.nome)}</td><td>${escapeHTML(r.evento)}</td><td>${r.funcoes.map(crLabel).join(', ')}</td><td>${r.sessoes}</td><td>${Math.floor(r.minutos/60)}h ${String(r.minutos%60).padStart(2,'0')}min</td></tr>`).join('')}</tbody></table>` : '<p>Nenhuma carga horária validada disponível.</p>';
  }));
  function capacityHint() {
    const space = state.espacos.find(s => String(s.id) === el('#sessaoForm [name=espaco_id]').value);
    const input = el('#sessaoForm [name=capacidade_prevista]');
    if (space) { input.max = String(space.capacidade); input.placeholder = `Até ${space.capacidade} lugares`; }
    else { input.removeAttribute('max'); input.placeholder = 'Capacidade do espaço'; }
  }
  el('#sessaoForm [name=espaco_id]').addEventListener('change', capacityHint);
  document.addEventListener('click', event => {
    if (event.target.closest('[data-view="espacos"]') || event.target.closest('[data-view="presenca"]')) { selects(); run(null, listBlocks); }
    if (event.target.closest('[data-open="sessao"]') || event.target.closest('[data-edit="sessao"]')) capacityHint();
    const reserve = event.target.closest('[data-reserve-space]');
    if (reserve) {
      const values = formData(el('#availabilityForm')); openEntity('sessao');
      el('#sessaoForm [name=espaco_id]').value = reserve.dataset.reserveSpace;
      el('#sessaoForm [name=data_hora_inicio]').value = values.inicio;
      el('#sessaoForm [name=data_hora_fim]').value = values.fim;
      capacityHint();
    }
    const release = event.target.closest('[data-release-block]');
    if (release) run(release, async () => { await api(`/bloqueios/${release.dataset.releaseBlock}`,{method:'DELETE'}); await listBlocks(); el('#availabilityResults').textContent = ''; toast('Período liberado.'); });
    const ticket = event.target.closest('[data-checkin-ticket]');
    if (ticket) run(ticket, async () => {
      const identity = sprint3.user;
      const data = await api(`/inscricoes/${ticket.dataset.checkinTicket}/checkin`);
      if (sprint3.user !== identity) return;
      el('#ticketDescription').textContent = `${data.participante} · ${data.evento} · ${data.sessao}`;
      el('#ticketCode').textContent = data.codigo;
      el('#ticketStatus').textContent = data.utilizado ? 'Check-in já registrado.' : 'Identificador disponível para validação.';
      el('#checkinDialog').showModal();
    });
  });
  el('#authButton').addEventListener('click', () => {
    ['availabilityResults','blockResults','checkinResult','hoursResults','ticketDescription','ticketCode','ticketStatus'].forEach(id => { el('#' + id).textContent = ''; });
    el('#checkinForm').reset(); el('#checkinDialog').close();
  });
})();
