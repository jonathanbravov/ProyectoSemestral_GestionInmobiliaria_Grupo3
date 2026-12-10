// Botón de «ojo» en cada campo de contraseña: al pulsarlo se muestra o se oculta lo escrito (cada vez que se pulsa).
(() => {
  const OJO = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
  const OJO_TACHADO = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M3 3l18 18"/><path d="M10.6 5.1A10.6 10.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.5 6.6C3.8 8.4 2 12 2 12s3.6 7 10 7a10.5 10.5 0 0 0 4.3-.9"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
  function preparar(campo) {
    if (campo.dataset.ojo) return;
    campo.dataset.ojo = '1';
    const envoltura = document.createElement('div');
    envoltura.className = 'swgi-campo-clave';
    campo.parentNode.insertBefore(envoltura, campo);
    envoltura.appendChild(campo);
    const boton = document.createElement('button');
    boton.type = 'button';
    boton.className = 'swgi-ojo';
    const actualizar = (visible) => {
      campo.type = visible ? 'text' : 'password';
      boton.innerHTML = visible ? OJO_TACHADO : OJO;
      boton.setAttribute('aria-pressed', visible ? 'true' : 'false');
      boton.setAttribute('aria-label', visible ? 'Ocultar la contraseña' : 'Mostrar la contraseña');
      boton.title = visible ? 'Ocultar la contraseña' : 'Mostrar la contraseña';
    };
    actualizar(false);
    boton.addEventListener('click', () => { actualizar(campo.type === 'password'); campo.focus(); });
    envoltura.appendChild(boton);
    // Al enviar el formulario la contraseña vuelve a ocultarse (no queda visible si la página se conserva en el historial).
    campo.form?.addEventListener('submit', () => actualizar(false));
  }
  const iniciar = () => document.querySelectorAll('input[type="password"]').forEach(preparar);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
