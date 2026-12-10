// Avisa en el momento si el número de factura, recibo o transacción ya está registrado (el servidor lo vuelve a verificar al guardar).
(() => {
  const numero = document.getElementById('id_numero_documento');
  if (!numero || !numero.form?.dataset.verificarNumero) return;
  const form = numero.form;
  const tipo = form.elements.namedItem('tipo_documento');
  let secuencia = 0;
  let espera;
  function limpiar() {
    if (!numero.dataset.errorServidor) return;
    delete numero.dataset.errorServidor;
    numero.dispatchEvent(new Event('focusout', {bubbles: true}));
  }
  function verificar() {
    const actual = ++secuencia;
    clearTimeout(espera);
    limpiar();
    if (!numero.value.trim()) return;
    espera = setTimeout(async () => {
      const datos = new URLSearchParams({numero_documento: numero.value, tipo_documento: tipo?.value || ''});
      try {
        const r = await fetch(form.dataset.verificarNumero, {
          method: 'POST', headers: {'X-CSRFToken': form.elements.csrfmiddlewaretoken.value}, body: datos});
        if (!r.ok || actual !== secuencia) return;
        const {mensaje} = await r.json();
        if (mensaje && actual === secuencia) {
          numero.dataset.errorServidor = mensaje;
          numero.dispatchEvent(new Event('focusout', {bubbles: true}));
        }
      } catch {
        // Django lo verifica de nuevo antes de guardar.
      }
    }, 350);
  }
  numero.addEventListener('input', verificar);
  tipo?.addEventListener('change', verificar);
  if (numero.value.trim()) verificar();
})();
