(() => {
    const form = document.querySelector("#form-contrato");
    const ventana = document.querySelector("#revision-contrato");
    const resumen = document.querySelector("#resumen-contrato");
    const confirmacion = form.elements.confirmar_resumen;
    let url;
    let confirmado = false;
    confirmacion.value = "";
    form.addEventListener("submit", evento => {
        if (confirmado) return;
        evento.preventDefault();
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
    });
})();
