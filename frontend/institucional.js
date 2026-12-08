/* Navegação e apresentação institucional. */
(() => {
  const paths = {
    dashboard: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
    espacos: 'M4 21V3h11v18 M15 9h5v12 M8 7h3 M8 11h3 M8 15h3 M2 21h20',
    eventos: 'M4 5h16v16H4z M8 2v6 M16 2v6 M4 11h16',
    sessoes: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 7v5l4 2',
    catalogo: 'M3 4h7v7H3z M14 4h7v7h-7z M3 15h7v6H3z M14 15h7v6h-7z',
    materiais: 'M14 3H5v18h14V8z M14 3v5h5 M8 12h8 M8 16h6',
    minhas: 'M4 4h16v16H4z M8 10l3 3 5-5 M8 17h8',
    gestao: 'M9 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6 M3 21v-4a6 6 0 0 1 12 0v4 M17 4a3 3 0 0 1 0 6 M19 14a5 5 0 0 1 3 5v2',
    presenca: 'M4 4h16v17H4z M8 2v4 M16 2v4 M8 13l3 3 5-6',
    presenciais: 'M3 21h18 M5 21V3h12v18 M11 12h2 M18 10l3 3-3 3',
    usuarios: 'M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M4 22v-3a8 8 0 0 1 16 0v3',
    certificados: 'M5 3h14v12H5z M8 7h8 M9 11h6 M8 15v7l4-3 4 3v-7',
    ead: 'M3 4h18v13H3z M8 21h8 M12 17v4 M10 8l5 3-5 3z',
    relatorios: 'M4 3v18h17 M8 16v-5 M13 16V7 M18 16V4'
  };
  const nav = document.querySelector('.main-nav');
  const groups = [
    ['Programação', ['catalogo', 'ead', 'materiais']],
    ['Minha participação', ['minhas', 'certificados']],
    ['Organização', ['dashboard', 'eventos', 'sessoes', 'espacos', 'gestao', 'presenca', 'presenciais', 'relatorios', 'usuarios']]
  ];
  for (const [title, views] of groups) {
    const group = document.createElement('div'); group.className = 'nav-group';
    // O grupo aparece para organizadores e voluntários; cada item dentro dele
    // continua com sua própria restrição (organizer-only ou attendance-staff).
    if (title === 'Organização') group.classList.add('attendance-staff');
    const label = document.createElement('p'); label.className = 'nav-group-title'; label.textContent = title; group.append(label);
    for (const view of views) {
      const button = nav.querySelector(`[data-view="${view}"]`);
      const text = button.textContent.trim();
      button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[view]}"/></svg><span>${text}</span>`;
      group.append(button);
    }
    nav.append(group);
  }
  const original = showView;
  showView = function(name) {
    original(name);
    document.querySelector('#mobileMenu').setAttribute('aria-expanded', 'false');
    const active = nav.querySelector(`[data-view="${name}"]`);
    document.querySelector('#currentSection').textContent = active?.textContent.trim() || 'Programação';
    nav.querySelectorAll('[data-view]').forEach(button => {
      if (button === active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current');
    });
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const section = document.getElementById(`${name}View`);
      if (section) {
        section.getAnimations().forEach(animation => animation.cancel());
        section.animate([{opacity:0,transform:'translateY(12px)'},{opacity:1,transform:'translateY(0)'}],{duration:400,easing:'cubic-bezier(.2,.8,.2,1)'});
      }
    }
  };
  updateIdentity();
  const active = document.querySelector('.view.active');
  if (active) showView(active.id.replace(/View$/, ''));
  document.querySelector('.brand').addEventListener('click', event => { event.preventDefault(); showView('catalogo'); });
  const closeMenu = () => {
    document.querySelector('.sidebar').classList.remove('open');
    document.querySelector('#mobileMenu').setAttribute('aria-expanded', 'false');
  };
  document.querySelector('#closeNavigation').addEventListener('click', closeMenu);
  document.querySelector('#mobileMenu').addEventListener('click', event => event.currentTarget.setAttribute('aria-expanded', String(document.querySelector('.sidebar').classList.contains('open'))));
  document.addEventListener('keydown', event => { if (event.key === 'Escape') closeMenu(); });
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const reveal = new IntersectionObserver(entries => {
      entries.forEach((entry, index) => {
        if (!entry.isIntersecting) return;
        entry.target.animate([{opacity:0,transform:'translateY(18px)'},{opacity:1,transform:'translateY(0)'}],
          {duration:500,delay:Math.min(index * 55, 165),easing:'cubic-bezier(.2,.8,.2,1)',fill:'backwards'});
        reveal.unobserve(entry.target);
      });
    }, {threshold:.08});
    const observeCards = () => document.querySelectorAll('.session-card').forEach(card => reveal.observe(card));
    observeCards();
    new MutationObserver(observeCards).observe(document.querySelector('#catalogList'), {childList:true});
  }
})();
