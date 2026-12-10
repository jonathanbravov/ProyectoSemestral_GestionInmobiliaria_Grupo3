(() => {
    const form = document.querySelector("#form-contrato");
    const ventana = document.querySelector("#revision-contrato");
    const resumen = document.querySelector("#resumen-contrato");
    const confirmacion = form.elements.confirmar_resumen;
    let url;
    let confirmado = false;
    confirmacion.value = "";
    // Cruce de vigencias con otro contrato de arrendamiento de la misma propiedad (el servidor vuelve a validarlo).
    const datosRangos = document.querySelector("#rangos-ocupados");
    const rangos = datosRangos ? JSON.parse(datosRangos.textContent) : {};
    const aviso = document.querySelector("#aviso-superposicion");
    const fecha = texto => new Date(texto + "T00:00:00").toLocaleDateString("es-EC");
    const superposicion = () => {
        const inicio = form.elements.fecha_inicio?.value, fin = form.elements.fecha_fin?.value;
        const propiedad = form.elements.propiedad?.value;
        if (!aviso || !inicio || !propiedad) return null;
        const hasta = fin && fin > inicio ? fin : inicio;
        return (rangos[propiedad] || []).find(r => r.inicio <= hasta && inicio <= r.fin) || null;
    };
    const revisarSuperposicion = () => {
        const cruce = superposicion();
        if (!aviso) return false;
        aviso.hidden = !cruce;
        aviso.textContent = cruce ? "No se puede registrar el contrato porque la propiedad ya tiene otro contrato de arrendamiento " +
            `con una vigencia superpuesta. Contrato ${cruce.contrato} (${cruce.estado}): ${fecha(cruce.inicio)} al ${fecha(cruce.fin)}.` : "";
        document.querySelector("#revisar-contrato").disabled = Boolean(cruce);
        return Boolean(cruce);
    };
    for (const nombre of ["propiedad", "fecha_inicio", "fecha_fin"]) {
        for (const evento of ["input", "change"]) form.elements[nombre]?.addEventListener(evento, revisarSuperposicion);
    }
    revisarSuperposicion();
    form.addEventListener("submit", evento => {
        if (confirmado) return;
        evento.preventDefault();
        if (revisarSuperposicion()) {
            aviso.scrollIntoView({block: "center"});
            return;
        }
        resumen.replaceChildren();
        for (const campo of form.elements) {
            const label = campo.labels?.[0];
            if (!label || campo.type === "hidden" || campo.type === "submit") continue;
            const titulo = document.createElement("dt");
            const dato = document.createElement("dd");
            titulo.textContent = label.textContent.trim().replace(/\s*\*$/, "");
            dato.textContent = campo.type === "file" ? campo.files[0]?.name :
                campo.tagName === "SELECT" ? campo.selectedOptions[0]?.textContent : campo.value;
            if (!dato.textContent || dato.textContent === "undefined") dato.textContent = "Sin dato";
            resumen.append(titulo, dato);
        }
        const archivo = form.elements.archivo.files[0];
        if (!archivo) return;
        url = URL.createObjectURL(archivo);
        document.querySelector("#pdf-revision").src = url;
        document.querySelector("#abrir-pdf-revision").href = url;
        ventana.showModal();
    });
    document.querySelector("#volver-contrato").addEventListener("click", () => ventana.close());
    document.querySelector("#confirmar-contrato").addEventListener("click", evento => {
        evento.currentTarget.disabled = true;
        confirmado = true;
        confirmacion.value = "true";
        form.requestSubmit();
    });
    ventana.addEventListener("close", () => {
        if (url) URL.revokeObjectURL(url);
        document.querySelector("#pdf-revision").removeAttribute("src");
    });
    window.addEventListener("pageshow", () => {
        confirmado = false;
        confirmacion.value = "";
        document.querySelector("#confirmar-contrato").disabled = false;
        if (ventana.open) ventana.close();
        revisarSuperposicion();
    });
})();


// Preserva los campos de la ficha al registrar su contraparte.
(() => {
  const formulario = document.getElementById('form-contrato');
  const alta = formulario?.querySelector('[data-agregar-contraparte]');
  if (!alta) return;
  const url = new URL(location.href);
  const clave = 'swgi:contrato:' + url.pathname + ':' + (url.searchParams.get('propiedad') || '');
  const campos = [...formulario.querySelectorAll('input:not([type=hidden]):not([type=file]), select, textarea')]
    .filter(campo => campo.name && !campo.disabled);
  try {
    const borrador = sessionStorage.getItem(clave);
    if (borrador && !formulario.querySelector('.is-invalid, .alert-danger[role=alert]:not([hidden])')) {
      const {valores, pdf} = JSON.parse(borrador);
      const elNuevo = url.searchParams.has('contraparte') ? (url.pathname.includes('administracion') ? 'administrador' : 'inquilino') : '';
      for (const campo of campos) {
        if (campo.name !== elNuevo && Object.hasOwn(valores, campo.name)) campo.value = valores[campo.name];
      }
      if (pdf) {
        const aviso = document.createElement('p');
        aviso.className = 'alert alert-info';
        aviso.textContent = 'Vuelve a seleccionar el PDF del contrato.';
        formulario.prepend(aviso);
      }
      sessionStorage.removeItem(clave);
    }
    alta.addEventListener('click', () => sessionStorage.setItem(clave, JSON.stringify({
      valores: Object.fromEntries(campos.map(campo => [campo.name, campo.value])),
      pdf: Boolean(formulario.querySelector('input[type=file]')?.files.length),
    })));
  } catch {
    // El alta contextual funciona aunque el navegador desactive el almacenamiento local.
  }
})();
