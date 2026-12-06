(() => {
    const formulario = document.getElementById("lectura-documento");
    const dialogo = document.getElementById("dialogo-lectura");
    const aviso = document.getElementById("estado-lectura");
    const archivo = formulario.querySelector('input[type="file"]');
    const boton = formulario.querySelector("button");
    const mensajes = [
        "Extrayendo la información del documento…",
        "Identificando si corresponde a un ingreso o un egreso…",
        "Preparando los datos para tu revisión…",
        "Esperando la respuesta del servicio de IA…"
    ];
    let temporizador;
    let enviando = false;

    dialogo.addEventListener("cancel", evento => evento.preventDefault());
    formulario.addEventListener("submit", evento => {
        if (enviando || !archivo.files.length) {
            evento.preventDefault();
            if (!enviando) archivo.reportValidity();
            return;
        }
        enviando = true;
        boton.disabled = true;
        dialogo.showModal();
        let paso = 0;
        temporizador = window.setInterval(() => {
            aviso.textContent = mensajes[paso++];
            if (paso === mensajes.length) window.clearInterval(temporizador);
        }, 2200);
    });
    window.addEventListener("pageshow", () => {
        window.clearInterval(temporizador);
        enviando = false;
        boton.disabled = false;
        if (dialogo.open) dialogo.close();
        aviso.textContent = "Enviando el archivo…";
    });
})();
