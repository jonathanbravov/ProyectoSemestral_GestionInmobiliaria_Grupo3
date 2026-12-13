// Aviso de acción bloqueada: aparece pegado al botón que se pulsó (encima o, si no cabe, debajo),
// resalta ese botón y se desvanece solo a los 7 s. Se reubica si cambia el tamaño de la ventana.
(() => {
    const aviso = document.getElementById('swgi-aviso-bloqueo');
    if (!aviso) return;

    const DURACION = 7000;
    const MARGEN = 12;
    let temporizador;
    let control = null;

    const colocar = () => {
        if (!control) return;
        const caja = control.getBoundingClientRect();
        const ancho = aviso.offsetWidth;
        const alto = aviso.offsetHeight;
        const vista = document.documentElement.clientWidth;
        const centro = caja.left + caja.width / 2;
        const izquierda = Math.min(Math.max(centro - ancho / 2, MARGEN), vista - ancho - MARGEN);
        const debajo = caja.top - alto - MARGEN < MARGEN;
        const arriba = debajo ? caja.bottom + MARGEN : caja.top - alto - MARGEN;
        aviso.classList.toggle('debajo', debajo);
        aviso.style.left = (izquierda + window.scrollX) + 'px';
        aviso.style.top = (arriba + window.scrollY) + 'px';
        aviso.style.setProperty('--flecha', (centro - izquierda) + 'px');
    };

    const ocultar = () => {
        clearTimeout(temporizador);
        aviso.classList.remove('visible');
        control?.classList.remove('swgi-accion-resaltada');
        control = null;
    };

    document.addEventListener('click', evento => {
        const pulsado = evento.target.closest('[data-aviso-bloqueo]');
        if (!pulsado) {
            if (control && !aviso.contains(evento.target)) ocultar();
            return;
        }
        ocultar();
        control = pulsado;
        aviso.innerHTML = '<span class="swgi-aviso-icono" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2l6.2 11H1.8z"/><path d="M8 6.5v3M8 11.5v.01"/></svg></span><span class="swgi-aviso-bloqueo-texto"></span>';
        aviso.querySelector('.swgi-aviso-bloqueo-texto').textContent = pulsado.dataset.avisoBloqueo;
        colocar();
        void aviso.offsetWidth;   // reinicia la animación aunque se pulse el mismo botón otra vez
        aviso.classList.add('visible');
        control.classList.add('swgi-accion-resaltada');
        temporizador = setTimeout(ocultar, DURACION);
    });

    document.addEventListener('keydown', evento => { if (evento.key === 'Escape') ocultar(); });
    window.addEventListener('resize', colocar);
})();
