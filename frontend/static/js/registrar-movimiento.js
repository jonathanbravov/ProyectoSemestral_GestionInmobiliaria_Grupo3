// Solo se ofrecen las categorías que corresponden al tipo elegido (Ingreso / Egreso).
const tipo = document.getElementById('id_tipo'), cat = document.getElementById('id_categoria');
function filtrar() {
  const prefijo = tipo.value === 'INGRESO' ? 'Ingreso ·' : 'Egreso ·';
  for (const o of cat.options) { if (!o.value) continue; const ok = o.text.startsWith(prefijo); o.hidden = !ok; o.disabled = !ok; }
  if (cat.selectedIndex >= 0 && cat.options[cat.selectedIndex].disabled) cat.value = '';
}
if (tipo && cat) { tipo.addEventListener('change', filtrar); filtrar(); }

// El número de la factura o del recibo es obligatorio solo cuando el documento es una factura o un recibo.
const tipoDoc = document.getElementById('id_tipo_documento'), numero = document.getElementById('id_numero_documento');
function numeroObligatorio() {
  const obligatorio = ['FACTURA', 'RECIBO'].includes(tipoDoc.value);
  numero.required = obligatorio;
  const nodo = [...(document.querySelector('label[for="id_numero_documento"]')?.childNodes || [])].find((n) => n.nodeType === 3);
  if (nodo) nodo.textContent = nodo.textContent.replace(/ \*$/, '') + (obligatorio ? ' *' : '');
  if (!obligatorio) numero.dispatchEvent(new Event('focusout', {bubbles: true}));
}
if (tipoDoc && numero) { tipoDoc.addEventListener('change', numeroObligatorio); numeroObligatorio(); }
