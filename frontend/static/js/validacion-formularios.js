(() => {
  const seleccion = 'input:not([type=hidden]), select, textarea';
  const tocados = new WeakSet();
  const campo = (form, name) => form.elements.namedItem(name);
  const valor = (form, name) => campo(form, name)?.value || '';
  // Sin distinguir mayúsculas, minúsculas ni espacios repetidos (igual que el servidor).
  const normalizar = texto => texto.trim().split(/\s+/).join(' ').toLocaleLowerCase('es');
  // Correo: misma forma que acepta el servidor (nombre@dominio.ext, sin puntos dobles ni al borde del nombre).
  const CORREO = /^(?!\.)(?!.*\.\.)[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}(?<!\.)@(?:[\p{L}\p{N}](?:[\p{L}\p{N}-]{0,61}[\p{L}\p{N}])?\.)+\p{L}{2,63}$/u;
  const compareOrden = (a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1;
  const etiqueta = el => (document.querySelector(`label[for="${el.id}"]`)?.textContent || el.name).replace(/\s*\*\s*$/, '').trim().toLocaleLowerCase('es')
    .replace(/^(.)/, 'la $1');
  function regla(el) {
    const {form, name, value} = el;
    if (el.dataset.errorServidor) return el.dataset.errorServidor;
    // Número de predio y clave catastral: el formato lo fija territorio.js según el tipo elegido (data-patron) y se muestra su explicación.
    // Un identificador antiguo que no se modifica se conserva sin marcarlo, igual que en el servidor.
    if (el.dataset.identificador && value && el.dataset.patron) {
      const tipo = form.querySelector('input[name="tipo_identificador"]:checked')?.value;
      const sinCambios = el.dataset.original !== undefined && value === el.dataset.original && tipo === el.dataset.tipoOriginal;
      if (!sinCambios) {
        if (!new RegExp(`^(?:${el.dataset.patron})$`, 'u').test(value)) return el.title || 'El formato no es válido.';
        if (!/[1-9]/.test(value)) return 'El identificador no puede ser solo ceros.';
      }
    }
    if (el.dataset.letras && value && !/^[\p{L}\p{M}\s]+$/u.test(value)) return 'Usa solo letras y espacios.';
    // Cuentas (crear cuenta, perfil, usuarios): las mismas reglas del servidor, para avisar mientras se escribe.
    if (el.dataset.regla === 'usuario' && value.trim()) {
      const limpio = value.trim().replace(/\s+/g, ' ');
      if (limpio.length < 3) return 'El nombre de usuario debe tener al menos 3 caracteres.';
      if (limpio.includes('@')) return 'El nombre de usuario no puede llevar «@» (así se distingue del correo).';
    }
    if (el.dataset.regla === 'email' && value.trim() && !CORREO.test(value.trim())) return 'Escribe un correo válido, por ejemplo nombre@gmail.com.';
    if (el.dataset.regla === 'clave' && value) {
      if (value.length < 8) return 'Esta contraseña es demasiado corta. Debe contener por lo menos 8 caracteres.';
      if (/^\d+$/.test(value)) return 'Esta contraseña es completamente numérica.';
    }
    if (el.dataset.igual && value) {
      const otro = valor(form, el.dataset.igual);
      if (!otro) return 'Escribe primero la contraseña de arriba.';
      if (value !== otro) return 'Las contraseñas no coinciden.';
    }
    if (el.dataset.actual && !value) {
      const correoCampo = campo(form, 'email');
      const cambiaCorreo = correoCampo && correoCampo.value.trim().toLowerCase() !== (correoCampo.dataset.original || '');
      if (cambiaCorreo || valor(form, 'nueva')) return 'Escribe tu contraseña actual para cambiar el correo o la contraseña.';
    }
    if (name === 'telefonos') {
      const incorrecto = value.split(/[\n,;]+/).map(t => t.trim()).find(t => t && !/^[0-9]{10}$/.test(t.replace(/[\s-]/g, '')));
      if (incorrecto) return `Cada teléfono debe tener exactamente 10 dígitos: ${incorrecto}`;
    }
    if (el.dataset.distinto && value.trim()) {
      const propio = normalizar(value);
      const repetido = [...form.querySelectorAll(`[data-distinto="${el.dataset.distinto}"]`)]
        .find(otro => otro !== el && compareOrden(otro, el) < 0 && normalizar(otro.value) === propio);
      if (repetido) return `No puede ser igual a ${etiqueta(repetido)}.`;
    }
    if ((name === 'es_inquilino' || name === 'es_administrador') && el.dataset.unTipo && campo(form, 'es_inquilino')?.checked && campo(form, 'es_administrador')?.checked)
      return 'Elige solo un tipo: inquilino o administrador externo.';
    if (el.type === 'file' && el.files[0]) {
      if (el.files[0].size > 10 * 1024 * 1024) return 'El archivo debe pesar como máximo 10 MB.';
      if (el.accept && !el.accept.split(',').some(tipo => {
        tipo = tipo.trim();
        return tipo.startsWith('.') ? el.files[0].name.toLowerCase().endsWith(tipo) :
          tipo.endsWith('/*') ? el.files[0].type.startsWith(tipo.slice(0, -1)) : el.files[0].type === tipo;
      })) return 'Elige un archivo del formato indicado.';
    }
    if (name === 'fecha_adquisicion' && value && valor(form, 'fecha_incorporacion') && value > valor(form, 'fecha_incorporacion')) return 'La adquisición debe ser anterior o igual a la incorporación.';
    if (name === 'fecha_firma' && value && valor(form, 'fecha_inicio') && value > valor(form, 'fecha_inicio')) return 'La firma no puede ser posterior al inicio.';
    if (name === 'fecha_fin' && value && valor(form, 'fecha_inicio') && value <= valor(form, 'fecha_inicio')) return 'El vencimiento debe ser posterior al inicio.';
    return '';
  }
  function validar(el) {
    if (!el.willValidate) return true;
    const mensaje = regla(el);
    el.setCustomValidity(mensaje);
    const invalido = !el.validity.valid;
    el.classList.toggle('is-invalid', invalido);
    if (invalido) el.setAttribute('aria-invalid', 'true');
    else el.removeAttribute('aria-invalid');
    const texto = el.closest('.mb-3')?.querySelector('[data-validacion]');
    if (texto) {
      texto.textContent = invalido ? el.validationMessage : '';
      texto.classList.toggle('d-block', invalido);
      if (!texto.id && el.id) texto.id = el.id + '-validacion';
      if (texto.id) {
        const ids = new Set((el.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean));
        if (invalido) ids.add(texto.id);
        else ids.delete(texto.id);
        if (ids.size) el.setAttribute('aria-describedby', [...ids].join(' '));
        else el.removeAttribute('aria-describedby');
      }
    }
    return !invalido;
  }
  // Nombre de usuario y correo: además de las reglas del navegador se consulta al servidor (disponibilidad y dominio del correo).
  const pendientes = new WeakMap();
  function comprobarEnServidor(el) {
    clearTimeout(pendientes.get(el));
    if (!el.dataset.validarUrl || !el.value.trim() || regla(el)) return;
    pendientes.set(el, setTimeout(async () => {
      const enviado = el.value;
      try {
        const r = await fetch(el.dataset.validarUrl, {method: 'POST', headers: {'X-CSRFToken': el.form.elements.csrfmiddlewaretoken?.value || ''},
          body: new URLSearchParams({campo: el.dataset.regla, valor: enviado})});
        if (r.status === 400) return;
        const {error} = await r.json();
        if (el.value !== enviado) return;
        if (error) el.dataset.errorServidor = error; else delete el.dataset.errorServidor;
        validar(el);
      } catch {
        // Sin conexión: el servidor vuelve a comprobarlo al guardar.
      }
    }, 450));
  }
  for (const form of document.querySelectorAll('form[method=post]')) {
    for (const evento of ['input', 'change', 'focusout']) form.addEventListener(evento, ({target}) => {
      if (!target.matches?.(seleccion)) return;
      tocados.add(target);
      if (evento === 'input' && target.dataset.validarUrl) delete target.dataset.errorServidor;
      validar(target);
      comprobarEnServidor(target);
      const relaciones = {fecha_incorporacion:['fecha_adquisicion'], fecha_inicio:['fecha_firma','fecha_fin'],
        calle_principal:['calle_secundaria','direccion'], calle_secundaria:['direccion'],
        es_inquilino:['es_administrador'], es_administrador:['es_inquilino'],
        password:['password2'], nueva:['repetir','actual'], email:['actual']};
      for (const name of relaciones[target.name] || []) {
        const relacionado = campo(form, name);
        if (relacionado && (tocados.has(relacionado) || relacionado.value || relacionado.dataset.actual)) validar(relacionado);
      }
    });
    form.addEventListener('invalid', e => validar(e.target), true);
    form.addEventListener('submit', e => {
      if (e.submitter?.formNoValidate) return;
      const errores = [...form.querySelectorAll(seleccion)].filter(el => !validar(el));
      if (errores.length) {
        e.preventDefault();
        e.stopImmediatePropagation();
        errores[0].focus();
      }
    }, true);
  }
  // Nuevo inquilino / administrador: los dos tipos se excluyen; al marcar uno se desmarca el otro.
  document.addEventListener('change', ({target}) => {
    if (!target.dataset?.unTipo || !target.checked) return;
    const otro = campo(target.form, target.name === 'es_inquilino' ? 'es_administrador' : 'es_inquilino');
    if (otro?.dataset.unTipo && otro.checked) {
      otro.checked = false;
      validar(otro);
      validar(target);
    }
  });
})();
