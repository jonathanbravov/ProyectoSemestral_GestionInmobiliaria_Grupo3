(() => {
    const panel = document.getElementById("previa-canon");
    const estado = document.getElementById("estado-canon");
    const datos = document.getElementById("datos-canon");
    const contrato = document.getElementById("id_contrato");
    const fecha = document.getElementById("id_fecha_pago");
    const importe = document.getElementById("id_importe_pagado");
    const tratamiento = document.getElementById("id_tratamiento");
    const grupo = tratamiento.closest(".mb-3");
    const guardar = tratamiento.form.querySelector('button.btn-primary');
    let solicitud, timer, listo = false;
    const usd = v => new Intl.NumberFormat("es-EC", {style:"currency", currency:"USD"}).format(v);
    function actualizar() {
        clearTimeout(timer);
        solicitud?.abort();
        listo = false;
        guardar.disabled = true;
        datos.replaceChildren();
        grupo.hidden = true;
        tratamiento.required = false;
        if (!contrato.value || !fecha.value) {
            estado.textContent = "Selecciona el contrato y la fecha."
            return;
        }
        estado.textContent = "Calculando el importe pendiente…";
        timer = setTimeout(async () => {
            const actual = new AbortController();
            solicitud = actual;
            const url = new URL(panel.dataset.url, location.href);
            for (const campo of [contrato, fecha, importe]) {
                if (!campo.value) continue;
                url.searchParams.set(({contrato:"contrato", fecha_pago:"fecha", importe_pagado:"importe"})[campo.name], campo.value);
            }
            try {
                const r = await fetch(url, {signal:actual.signal});
                const d = await r.json();
                if (actual.signal.aborted) return;
                if (!r.ok) { estado.textContent = d.error; return; }
                if (d.recibido === undefined) {
                    estado.textContent = `Pendiente del mes en el contrato ${d.contrato_id}: ` + usd(d.pendiente_antes) + ". Ingresa el importe recibido.";
                    return;
                }
                const filas = [["Canon mensual", d.canon], ["Pendiente antes del cobro", d.pendiente_antes],
                    ["Saldo anterior aplicado", d.saldo_aplicado], ["Importe por cubrir en efectivo", d.pendiente_en_efectivo],
                    ["Importe recibido", d.recibido], ["Excedente", d.excedente], ["Pendiente después del cobro", d.pendiente_final]];
                for (const [clave, valor] of filas) {
                    const dt = document.createElement("dt"), dd = document.createElement("dd");
                    dt.textContent = clave; dd.textContent = usd(valor); datos.append(dt, dd);
                }
                // El resumen y el recibo se calculan con los pagos de este contrato únicamente.
                const dtC = document.createElement("dt"), ddC = document.createElement("dd");
                dtC.textContent = "Contrato"; ddC.textContent = `Contrato ${d.contrato_id}`; datos.prepend(dtC, ddC);
                const excedente = Number(d.excedente) > 0;
                grupo.hidden = !excedente;
                tratamiento.required = excedente;
                if (!excedente) tratamiento.value = "";
                estado.textContent = excedente ? "Elige el tratamiento del excedente antes de registrar." : "";
                listo = true;
                guardar.disabled = excedente && !tratamiento.value;
            } catch (error) {
                if (error.name !== "AbortError") estado.textContent = "No se pudo calcular el resumen. Cambia un campo para reintentar.";
            }
        }, 150);
    }
    [contrato, fecha, importe].forEach(campo => campo.addEventListener("input", actualizar));
    tratamiento.addEventListener("change", () => { guardar.disabled = !listo || (tratamiento.required && !tratamiento.value); });
    actualizar();
})();
