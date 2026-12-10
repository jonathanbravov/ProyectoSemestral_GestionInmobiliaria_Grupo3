const catalogo = JSON.parse(document.getElementById('catalogo-ecuador').textContent);
const provincia = document.querySelector('[data-territorio="provincia"]');
const canton = document.querySelector('[data-territorio="ciudad"]');
const parroquia = document.querySelector('[data-territorio="parroquia"]');

function opciones(select, valores) {
  select.replaceChildren(new Option('---------', ''), ...valores.sort().map(nombre => new Option(nombre, nombre)));
}

provincia.addEventListener('change', () => {
  opciones(canton, Object.keys(catalogo[provincia.value] || {}));
  opciones(parroquia, []);
});
canton.addEventListener('change', () => {
  opciones(parroquia, [...(catalogo[provincia.value]?.[canton.value] || [])]);
});


const formPropiedad = provincia.form;
const identificador = formPropiedad.elements.identificador;
const tiposIdentificador = [...formPropiedad.querySelectorAll('input[name="tipo_identificador"]')];
const etiquetaIdentificador = formPropiedad.querySelector(`label[for="${identificador.id}"]`);
const textoEtiqueta = {predio: 'Número de predio', clave_catastral: 'Clave catastral'};

// Primero se elige el tipo (número de predio o clave catastral); después se habilita el campo del valor.
// Formato de cada tipo (la misma tabla que valida el servidor): solo dígitos; la clave catastral admite grupos separados.
let formatos = {};
try { formatos = JSON.parse(identificador.dataset.formatos || '{}'); } catch { formatos = {}; }

function ajustarIdentificador() {
  const tipo = tiposIdentificador.find(opcion => opcion.checked)?.value;
  identificador.disabled = !tipo;
  const formato = formatos[tipo];
  if (formato) {
    identificador.dataset.patron = formato.pattern;
    identificador.title = formato.title;
    identificador.maxLength = formato.maxlength;
  } else {
    delete identificador.dataset.patron;
    identificador.removeAttribute('title');
  }
  identificador.placeholder = formato ? `Ejemplo: ${formato.ejemplo}` : 'Primero elige una opción';
  if (identificador.value) identificador.dispatchEvent(new Event('focusout', {bubbles: true}));
  if (etiquetaIdentificador) {
    const obligatorio = identificador.required ? ' *' : '';
    etiquetaIdentificador.textContent = (textoEtiqueta[tipo] || 'Número de predio o clave catastral') + obligatorio;
  }
}
for (const opcion of tiposIdentificador) opcion.addEventListener('change', () => {
  ajustarIdentificador();
  identificador.focus();
  verificarCatastro();
});
ajustarIdentificador();

let comprobacion = 0;
let espera;
function verificarCatastro() {
  const secuencia = ++comprobacion;
  clearTimeout(espera);
  if (identificador.dataset.errorServidor) {
    delete identificador.dataset.errorServidor;
    identificador.dispatchEvent(new Event('focusout', {bubbles: true}));
  }
  const tipo = tiposIdentificador.find(opcion => opcion.checked)?.value;
  if (!provincia.value || !canton.value || !tipo || !identificador.value.trim()) return;
  espera = setTimeout(async () => {
    const datos = new URLSearchParams();
    for (const campo of [provincia, canton, identificador]) datos.set(campo.name, campo.value);
    datos.set('tipo_identificador', tipo);
    try {
      const r = await fetch(formPropiedad.dataset.verificarCatastro, {
        method: 'POST', headers: {'X-CSRFToken': formPropiedad.elements.csrfmiddlewaretoken.value}, body: datos,
      });
      if (!r.ok || secuencia !== comprobacion) return;
      const {errores} = await r.json();
      if (secuencia !== comprobacion) return;
      if (errores.identificador) {
        identificador.dataset.errorServidor = errores.identificador;
        identificador.dispatchEvent(new Event('focusout', {bubbles: true}));
      }
    } catch {
      // Django verifica nuevamente antes de guardar.
    }
  }, 350);
}
identificador.addEventListener('input', verificarCatastro);
for (const campo of [provincia, canton]) campo.addEventListener('change', verificarCatastro);
