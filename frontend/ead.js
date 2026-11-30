const eadEl = selector => document.querySelector(selector);
const eadSafe = value => escapeHTML(value ?? '');

async function eadAtualizar() {
  if (!sprint3.user) return;
  try {
    const configuradas = await api('/ead/sessoes');
    const select = eadEl('#eadValidateForm [name=sessao_id]');
    select.innerHTML = '<option value="">Selecione</option>' + configuradas.map(s =>
      `<option value="${s.sessao_id}">${eadSafe(s.evento)} — ${eadSafe(s.sessao)}</option>`).join('');
    const selectAdmin = eadEl('#eadConfigForm [name=sessao_id]');
    selectAdmin.innerHTML = '<option value="">Selecione</option>' + state.sessoes.map(s =>
      `<option value="${s.id}">${eadSafe(s.titulo)}</option>`).join('');
    eadEl('#eadLinks').innerHTML = configuradas.map(s =>
      `<p>${eadSafe(s.sessao)}: <a href="${eadSafe(s.youtube_url)}" target="_blank" rel="noopener noreferrer">Assistir no YouTube</a></p>`).join('');
    eadEl('#eadConsultaForm [name=evento_id]').innerHTML = '<option value="">Todos</option>' +
      state.eventos.map(e => `<option value="${e.id}">${eadSafe(e.nome)}</option>`).join('');
    if (['participante','voluntario'].includes(sprint3.user.papel)) {
      const registros = await api('/ead/minhas');
      eadEl('#eadMinhas').innerHTML = registros.length
        ? `<table><thead><tr><th>Evento</th><th>Sessão</th><th>Validada em</th></tr></thead><tbody>${registros.map(r =>
            `<tr><td>${eadSafe(r.evento)}</td><td>${eadSafe(r.sessao)}</td><td>${eadSafe(r.validada_em)}</td></tr>`).join('')}</tbody></table>`
        : '<p>Nenhuma participação validada.</p>';
    }
  } catch (e) { toast(e.message, true); }
}

eadEl('#eadValidateForm').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.currentTarget;
  try {
    const sessaoId = form.elements.sessao_id.value;
    await api(`/ead/sessoes/${sessaoId}/validar`, {
      method: 'POST', body: JSON.stringify({ codigo: form.elements.codigo.value })
    });
    toast('Participação validada com sucesso!');
    form.elements.codigo.value = '';
    await eadAtualizar();
  } catch (err) { toast(err.message, true); }
});

eadEl('#eadConfigForm').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.currentTarget;
  try {
    const resultado = await api(`/ead/sessoes/${form.elements.sessao_id.value}/configurar`, {
      method: 'POST', body: JSON.stringify({
        youtube_url: form.elements.youtube_url.value,
        abre_em: form.elements.abre_em.value,
        fecha_em: form.elements.fecha_em.value
      })
    });
    eadEl('#eadCodigoGerado').textContent = `Código para exibir na transmissão: ${resultado.codigo} (guarde agora)`;
    toast('Código gerado com sucesso!');
    await eadAtualizar();
  } catch (err) { toast(err.message, true); }
});

eadEl('#eadConsultaForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    const id = e.currentTarget.elements.evento_id.value;
    const registros = await api('/ead/participacoes' + (id ? `?evento_id=${id}` : ''));
    eadEl('#eadResultados').innerHTML = registros.length
      ? `<table><thead><tr><th>Aluno</th><th>E-mail</th><th>Evento</th><th>Sessão</th><th>Data da validação</th></tr></thead><tbody>${registros.map(r =>
          `<tr><td>${eadSafe(r.aluno)}</td><td>${eadSafe(r.email)}</td><td>${eadSafe(r.evento)}</td><td>${eadSafe(r.sessao)}</td><td>${eadSafe(r.validada_em)}</td></tr>`).join('')}</tbody></table>`
      : '<p>Nenhuma participação validada.</p>';
  } catch (err) { toast(err.message, true); }
});

document.addEventListener('click', e => {
  if (e.target.closest('[data-view="ead"]')) eadAtualizar();
});
