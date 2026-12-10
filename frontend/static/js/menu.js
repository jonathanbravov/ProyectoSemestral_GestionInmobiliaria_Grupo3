(() => {
  const boton = document.querySelector('.swgi-menu-control');
  if (!boton) return;
  const panel = document.getElementById(boton.getAttribute('aria-controls'));
  const lateral = boton.closest('aside');
  lateral.setAttribute('data-listo', '');
  function mostrar(visible) {
    panel.classList.toggle('mostrar', visible);
    boton.setAttribute('aria-expanded', String(visible));
  }
  boton.addEventListener('click', () => mostrar(!panel.classList.contains('mostrar')));
  lateral.addEventListener('keydown', evento => {
    if (evento.key === 'Escape' && panel.classList.contains('mostrar')) {
      mostrar(false);
      boton.focus();
    }
  });
})();
