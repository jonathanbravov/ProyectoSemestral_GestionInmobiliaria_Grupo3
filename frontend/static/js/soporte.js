const soporte = document.getElementById('solicitud-soporte');
const catalogos = JSON.parse(document.getElementById('campos-soporte').textContent);
const {modulo, catalogo, opcion} = soporte.elements;
const ubicacion = document.getElementById('ubicacion-soporte');

// Cada módulo muestra solo sus listas; al elegir la lista se indica dónde aparecerá la opción.
function listas() {
  const elegido = catalogo.value;
  const disponibles = catalogos[modulo.value] || [];
  catalogo.replaceChildren(new Option('---------', ''), ...disponibles.map(c => new Option(c.etiqueta, c.clave)));
  if (disponibles.some(c => c.clave === elegido)) catalogo.value = elegido;
  catalogo.disabled = !modulo.value;
  mostrarUbicacion();
}
function mostrarUbicacion() {
  const datos = (catalogos[modulo.value] || []).find(c => c.clave === catalogo.value);
  ubicacion.hidden = !datos;
  ubicacion.querySelector('[data-uso]').textContent = datos ? datos.uso : '';
  const porcentaje = catalogo.value === 'porcentaje_comision';
  opcion.inputMode = porcentaje ? 'decimal' : 'text';
  opcion.placeholder = porcentaje ? 'Por ejemplo: 15' : '';
}
modulo.addEventListener('change', listas);
catalogo.addEventListener('change', mostrarUbicacion);
listas();
