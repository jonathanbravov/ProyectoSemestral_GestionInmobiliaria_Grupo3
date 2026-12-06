// Solo se ofrecen las categorías que corresponden al tipo elegido (Ingreso / Egreso).
const tipo = document.getElementById('id_tipo'), cat = document.getElementById('id_categoria');
function filtrar() {
  const prefijo = tipo.value === 'INGRESO' ? 'Ingreso ·' : 'Egreso ·';
  for (const o of cat.options) { if (!o.value) continue; const ok = o.text.startsWith(prefijo); o.hidden = !ok; o.disabled = !ok; }
  if (cat.selectedIndex >= 0 && cat.options[cat.selectedIndex].disabled) cat.value = '';
}
if (tipo && cat) { tipo.addEventListener('change', filtrar); filtrar(); }
