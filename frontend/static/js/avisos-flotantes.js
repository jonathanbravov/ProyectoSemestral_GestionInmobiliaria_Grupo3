// Avisos flotantes: se cierran solos tras unos segundos (data-duracion, en ms).
// El tiempo se detiene mientras el puntero o el foco están sobre el aviso.
(() => {
    const cerrar = aviso => {
        if (aviso.classList.contains('saliendo')) return;
        aviso.classList.add('saliendo');
        const quitar = () => {
            const grupo = aviso.parentElement;
            aviso.remove();
            if (grupo?.classList.contains('swgi-avisos') && !grupo.children.length) grupo.remove();
        };
        aviso.addEventListener('transitionend', quitar, {once: true});
        setTimeout(quitar, 800);
    };

    document.querySelectorAll('.swgi-aviso-flotante').forEach(aviso => {
        const duracion = Math.min(Math.max(Number(aviso.dataset.duracion) || 7000, 5000), 10000);
        aviso.style.setProperty('--aviso-duracion', duracion + 'ms');

        let restante = duracion;
        let inicio = 0;
        let temporizador;
        let pausas = 0;
        const correr = () => {
            clearTimeout(temporizador);
            inicio = Date.now();
            temporizador = setTimeout(() => cerrar(aviso), restante);
        };
        const pausar = () => {
            if (pausas++ === 0) {
                clearTimeout(temporizador);
                restante = Math.max(restante - (Date.now() - inicio), 600);
            }
        };
        const reanudar = () => {
            pausas = Math.max(pausas - 1, 0);
            if (pausas === 0) correr();
        };

        aviso.addEventListener('mouseenter', pausar);
        aviso.addEventListener('mouseleave', reanudar);
        aviso.addEventListener('focusin', pausar);
        aviso.addEventListener('focusout', reanudar);
        aviso.querySelector('.swgi-aviso-cerrar')?.addEventListener('click', () => {
            clearTimeout(temporizador);
            cerrar(aviso);
        });
        correr();
    });
})();
