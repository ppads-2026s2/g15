/* Acesso e cadastro em página independente. */
const form = document.querySelector('#loginForm');
const submit = document.querySelector('#submitLogin');
const errorBox = document.querySelector('#loginError');
let register = false;
function setMode(value) {
  register = value;
  document.querySelector('#nameField').hidden = !value;
  document.querySelector('#roleField').hidden = !value;
  form.elements.perfil.disabled = !value;
  form.elements.nome.disabled = !value; form.elements.nome.required = value;
  form.elements.senha.autocomplete = value ? 'new-password' : 'current-password';
  document.querySelector('#loginTitle').textContent = value ? 'Faça parte.' : 'Bom ter você aqui.';
  document.querySelector('#loginSubtitle').textContent = value ? 'Crie sua conta e encontre novas possibilidades.' : 'Entre para acompanhar suas atividades.';
  document.querySelector('#accountPrompt').textContent = value ? 'Já tem uma conta?' : 'Ainda não tem uma conta?';
  document.querySelector('#switchMode').textContent = value ? 'Entrar' : 'Criar conta';
  submit.querySelector('span').textContent = value ? 'Criar conta' : 'Entrar';
  errorBox.hidden = true;
  document.title = `${value ? 'Criar conta' : 'Entrar'} | Auditório Inteligente`;
}
document.querySelector('#switchMode').addEventListener('click', () => setMode(!register));
document.querySelector('#showPassword').addEventListener('click', event => {
  const button = event.currentTarget; const visible = form.elements.senha.type === 'password';
  form.elements.senha.type = visible ? 'text' : 'password';
  button.setAttribute('aria-label', visible ? 'Ocultar senha' : 'Mostrar senha');
  button.setAttribute('aria-pressed', String(visible));
});
async function request(path, payload) {
  const response = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : Array.isArray(body.detail) ? body.detail.map(i => i.msg).join('; ') : 'Não foi possível concluir. Tente novamente.');
  return body;
}
form.addEventListener('submit', async event => {
  event.preventDefault(); if (submit.disabled) return;
  errorBox.hidden = true;
  const payload = {email:form.elements.email.value.trim(), senha:form.elements.senha.value};
  const creating = register;
  submit.disabled = true; form.setAttribute('aria-busy','true');
  document.querySelector('#switchMode').disabled = true;
  submit.querySelector('span').textContent = creating ? 'Criando sua conta…' : 'Entrando…';
  try {
    if (creating) {
      await request('/auth/registro', {...payload, nome:form.elements.nome.value.trim(), perfil:form.elements.perfil.value});
      setMode(false);
    }
    const data = await request('/auth/login', payload);
    sessionStorage.setItem('g15_token', data.access_token);
    window.location.replace('/');
  } catch (error) {
    errorBox.textContent = error instanceof TypeError ? 'Não foi possível conectar. Verifique sua conexão e tente novamente.' : error.message;
    errorBox.hidden = false;
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) errorBox.animate([{opacity:0,transform:'translateY(-5px)'},{opacity:1,transform:'translateY(0)'}],{duration:250});
  } finally {
    submit.disabled = false; form.removeAttribute('aria-busy'); document.querySelector('#switchMode').disabled = false;
    submit.querySelector('span').textContent = register ? 'Criar conta' : 'Entrar';
  }
});
