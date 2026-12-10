// Día o noche según la hora del dispositivo (de 6:00 a 17:59 es de día). Se carga en <head> para que no parpadee al abrir la página.
(() => {
  const poner = () => { const h = new Date().getHours(); document.documentElement.dataset.momento = (h >= 6 && h < 18) ? 'dia' : 'noche'; };
  poner();
  setInterval(poner, 5 * 60 * 1000);
})();
