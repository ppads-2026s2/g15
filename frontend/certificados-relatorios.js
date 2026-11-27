/* Certificados e relatórios integrados às presenças da Sprint 4. */
const cr = selector => document.querySelector(selector);
const crLabels = {aluno: 'Aluno', palestrante: 'Palestrante', voluntario: 'Voluntário', valido: 'Válido', revogado: 'Revogado', inelegivel: 'Presença inválida', dados_alterados: 'Dados alterados', nao_inscrito: 'Não inscrito', inscrito: 'Inscrito', equipe: 'Equipe', presencial: 'Presencial', ead: 'EaD', hibrida: 'Híbrida', confirmada: 'Confirmada', cancelada: 'Cancelada', lista_espera: 'Fila', pendente: 'Pendente'};
const crLabel = value => escapeHTML(crLabels[value] || value);
function crParams(form) { return new URLSearchParams([...new FormData(form)].filter(([,v]) => v !== '')); }
function crSelect(select, items, label, empty) {
  const previous = select.value;
  select.innerHTML = `<option value="">${empty}</option>` + items.map(r => `<option value="${r.id}">${escapeHTML(label(r))}</option>`).join('');
  if (items.some(r => String(r.id) === previous)) select.value = previous;
}
function crFill() {
  crSelect(cr('#certificateFilters [name=evento_id]'), state.eventos, e => e.nome, 'Todos');
  crSelect(cr('#reportFilters [name=evento_id]'), state.eventos, e => e.nome, 'Todos');
  const eventId = cr('#reportFilters [name=evento_id]').value;
  crSelect(cr('#reportFilters [name=sessao_id]'), state.sessoes.filter(s => !eventId || String(s.evento_id) === eventId), s => s.titulo, 'Todas');
  crSelect(cr('#activityForm [name=sessao_id]'), state.sessoes, s => s.titulo, 'Selecione');
}
async function crDownload(path, filename) {
  const response = await fetch(path, {headers: {Authorization: `Bearer ${sessionStorage.getItem('g15_token') || ''}`}});
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(normalizeError(body.detail)); }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = url; link.download = filename;
  document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function crCertificates() {
  if (!sprint3.user) { cr('#certificateResults').textContent = 'Entre na sua conta para consultar os certificados.'; return; }
  const identity = sprint3.user;
  const data = await api('/certificados?' + crParams(cr('#certificateFilters')));
  if (sprint3.user !== identity) return;
  cr('#certificateResults').innerHTML = data.itens.length ? `<table><thead><tr><th>Pessoa</th><th>Evento / sessão</th><th>Modelo</th><th>Carga</th><th>Situação</th><th>Ações</th></tr></thead><tbody>${data.itens.map(c => `<tr><td>${escapeHTML(c.nome)}</td><td>${escapeHTML(c.evento)}<br>${escapeHTML(c.sessao)}</td><td>${crLabel(c.tipo)}</td><td>${c.minutos} min</td><td>${crLabel(c.status)}</td><td>${c.status === 'valido' ? `<button class="secondary-button" data-certificate-download="${c.id}">Baixar PDF</button>` : ''}${window.canOrganize() && c.status !== 'revogado' ? `<button class="text-button" data-certificate-revoke="${c.id}">Revogar</button>` : ''}</td></tr>`).join('')}</tbody></table>` : '<p>Nenhum certificado disponível.</p>';
  if (data.pendencias.length) cr('#certificateResults').innerHTML += `<details><summary>Participações ainda não elegíveis (${data.pendencias.length})</summary>${data.pendencias.map(r => `<p>${escapeHTML(r.nome)} — ${escapeHTML(r.sessao)}: ${escapeHTML(r.motivo)}</p>`).join('')}</details>`;
  if (window.canOrganize()) {
    const atividades = await api('/atuacoes');
    if (sprint3.user !== identity) return;
    cr('#activityResults').innerHTML = atividades.map(a => `<p>${escapeHTML(a.nome)} — ${escapeHTML(a.sessao)} — ${crLabel(a.tipo)}: ${crLabel(a.situacao)}</p>`).join('') || '<p>Nenhuma atuação registrada.</p>';
  }
}
async function crReport() {
  const identity = sprint3.user;
  const data = await api('/relatorios/participacoes?' + crParams(cr('#reportFilters')));
  if (sprint3.user !== identity) return;
  const r = data.resumo;
  cr('#reportSummary').textContent = `${r.pessoas} pessoas únicas · ${r.registros} participações · ${r.confirmadas} inscrições confirmadas · ${r.fila} na fila · ${r.canceladas} canceladas · ${r.presentes} presentes · ${r.ausentes} ausentes · ${r.pendentes} pendentes · ${r.nao_inscritos} sem inscrição · ${r.ead} EaD`;
  cr('#reportResults').innerHTML = data.itens.length ? `<table><thead><tr><th>Pessoa</th><th>Evento / sessão</th><th>Função / vínculo</th><th>Inscrição</th><th>Presença</th><th>Modalidade</th></tr></thead><tbody>${data.itens.map(i => `<tr><td>${escapeHTML(i.nome)}<br>${escapeHTML(i.email)}</td><td>${escapeHTML(i.evento)}<br>${escapeHTML(i.sessao)}</td><td>${crLabel(i.tipo)} / ${crLabel(i.vinculo)}</td><td>${crLabel(i.situacao)}</td><td>${i.presente === true ? 'Presente' : i.presente === false ? 'Ausente' : 'Pendente'}</td><td>${crLabel(i.modalidade)}</td></tr>`).join('')}</tbody></table>` : '<p>Nenhum registro encontrado para os filtros.</p>';
}
async function crAction(button, action) {
  if (button) button.disabled = true;
  try { await action(); } catch (e) { toast(e.message, true); }
  finally { if (button) button.disabled = false; }
}
cr('#certificateFilters').addEventListener('submit', e => { e.preventDefault(); crAction(e.submitter, crCertificates); });
cr('#reportFilters').addEventListener('submit', e => { e.preventDefault(); crAction(e.submitter, crReport); });
cr('#reportFilters [name=evento_id]').addEventListener('change', crFill);
cr('#downloadReport').addEventListener('click', e => crAction(e.currentTarget, () => crDownload('/relatorios/participacoes?' + crParams(cr('#reportFilters')) + '&formato=csv', 'participacoes.csv')));
cr('#activityForm').addEventListener('submit', e => {
  e.preventDefault(); const f = e.currentTarget.elements;
  crAction(e.submitter, async () => {
    await api('/atuacoes', {method: 'PUT', body: JSON.stringify({usuario_id: Number(f.usuario_id.value), sessao_id: Number(f.sessao_id.value), tipo: f.tipo.value, confirmada: f.confirmada.value === 'true', evidencia: f.evidencia.value})});
    toast('Atuação salva.'); await crCertificates();
  });
});
cr('#verifyCertificate').addEventListener('submit', e => {
  e.preventDefault(); crAction(e.submitter, async () => {
    cr('#certificateVerification').textContent = '';
    const c = await api('/certificados/validar/' + encodeURIComponent(e.target.elements.codigo.value.trim()));
    cr('#certificateVerification').textContent = `${crLabels[c.status]} — ${c.nome} — ${c.evento} — ${c.sessao} — ${c.minutos} minutos`;
  });
});
document.addEventListener('click', e => {
  if (e.target.closest('[data-view="certificados"]')) crAction(null, async () => {
    crFill(); await crCertificates();
    if (window.canOrganize()) crSelect(cr('#activityForm [name=usuario_id]'), (await api('/auth/usuarios')).filter(u => u.ativo), u => `${u.nome} (${u.email})`, 'Selecione');
  });
  if (e.target.closest('[data-view="relatorios"]') && window.canOrganize()) crAction(null, async () => { crFill(); await crReport(); });
  const download = e.target.closest('[data-certificate-download]');
  if (download) crAction(download, () => crDownload(`/certificados/${download.dataset.certificateDownload}/pdf`, `certificado-${download.dataset.certificateDownload}.pdf`));
  const revoke = e.target.closest('[data-certificate-revoke]');
  if (revoke) {
    cr('#revokeCertificateForm').elements.certificado_id.value = revoke.dataset.certificateRevoke;
    cr('#revokeCertificateDialog').showModal();
  }
});
cr('#revokeCertificateForm').addEventListener('submit', e => {
  e.preventDefault(); const f = e.currentTarget.elements;
  crAction(e.submitter, async () => {
    await api(`/certificados/${f.certificado_id.value}/revogar`, {method: 'POST', body: JSON.stringify({motivo: f.motivo.value})});
    cr('#revokeCertificateDialog').close(); e.target.reset(); await crCertificates(); toast('Certificado revogado.');
  });
});
cr('#authButton').addEventListener('click', () => {
  for (const id of ['certificateResults', 'activityResults', 'reportResults', 'reportSummary', 'eadMinhas', 'eadResultados', 'eadCodigoGerado']) cr('#' + id).textContent = '';
  cr('#activityForm').reset(); cr('#activityForm [name=usuario_id]').innerHTML = '';
});
