# Actualización del esquema del SWGI al modelo Respaldo

Esta entrega parte de Ronda 14 INC-12/INC-13. La interfaz y las rutas siguen siendo las del Incremento 1.

- Base nueva: Docker inicializa el esquema con `db/Modelo_Fisico_PostgreSQL_Inmobiliaria.sql`.
- Base existente: al arrancar el backend, `sincronizar_esquema` aplica `db/adaptacion_modelo_respaldo.sql` y traslada los datos heredados. La actualización es transaccional y repetible.
- Antes de actualizar la instalación que contiene datos, respalda PostgreSQL y el volumen de documentos. Prueba primero sobre una copia. Para conservar los datos, mantén el volumen de PostgreSQL y el de documentos y vuelve a construir el backend con `docker compose up -d --build`. El SQL de inicialización contiene las operaciones de reinicio para una base de instalación, por lo que no se debe ejecutar sobre una base con información que haya que conservar.
- Los cierres globales de la versión anterior se trasladan a los propietarios existentes en el momento de actualizar. El autor queda vacío si el esquema anterior no lo registraba.
- Se conservan las marcas y los eventos históricos originales. Los saldos aplicados históricos conservan sus totales y los recibos. Si el sistema anterior no registra qué saldo financió cada pago, no se generan aplicaciones de saldo a partir de suposiciones. Las reposiciones históricas sin referencia comprobable conservan unidades, fecha e ítems, y pueden carecer de vínculo al egreso. Las nuevas reposiciones del flujo de inventario guardan el egreso asociado.
- Las entidades de Incremento 2 están representadas en el esquema. Esta entrega no habilita pantallas ni procesos de Incremento 2.
