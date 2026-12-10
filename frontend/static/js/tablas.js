// En pantallas angostas las tablas se muestran como tarjetas: cada celda toma como etiqueta el texto de su encabezado.
(() => {
  for (const tabla of document.querySelectorAll('.swgi-main table.table')) {
    const titulos = [...tabla.querySelectorAll(':scope > thead > tr > th')].map(th => th.textContent.trim());
    if (!titulos.length) continue;
    for (const fila of tabla.querySelectorAll(':scope > tbody > tr')) {
      [...fila.children].forEach((celda, i) => {
        if (titulos[i] && !celda.hasAttribute('colspan') && !celda.dataset.label) celda.dataset.label = titulos[i];
      });
    }
  }
})();

// Mensajes breves al pasar el cursor (o al enfocar con el teclado / tocar en el celular).
(() => {
  if (!window.bootstrap?.Tooltip) return;
  for (const el of document.querySelectorAll('[data-bs-toggle="tooltip"]')) {
    bootstrap.Tooltip.getOrCreateInstance(el, {trigger: 'hover focus', container: 'body'});
  }
})();
