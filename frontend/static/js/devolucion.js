(() => {
    const pago = document.querySelector("#id_pago");
    const salida = document.querySelector("#monto-devolucion");
    const montos = JSON.parse(document.querySelector("#montos-devolucion").textContent);
    const moneda = new Intl.NumberFormat("es-EC", {style:"currency", currency:"USD"});
    function mostrar() { salida.value = montos[pago.value] ? moneda.format(montos[pago.value]) : "Selecciona el pago original."; }
    pago.addEventListener("change", mostrar);
    mostrar();
})();
