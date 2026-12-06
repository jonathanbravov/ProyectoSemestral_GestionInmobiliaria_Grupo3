const g = JSON.parse(document.getElementById('datos-grafico').textContent);
const dinero = v => '$ ' + Number(v).toLocaleString('es-EC', {minimumFractionDigits: 2, maximumFractionDigits: 2});
new Chart(document.getElementById('graf'), {
  type: 'bar',
  data: {labels: g.etiquetas, datasets: [
    {label: 'Ingresos', data: g.ingresos, backgroundColor: '#087f75', borderRadius: 6, barThickness: 14},
    {label: 'Egresos', data: g.egresos, backgroundColor: '#b8c8cd', borderRadius: 6, barThickness: 14}]},
  options: {indexAxis: 'y', maintainAspectRatio: false,
    plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => c.dataset.label + ': ' + dinero(c.parsed.x)}}},
    scales: {x: {beginAtZero: true, grid: {display: false}, ticks: {callback: dinero}}, y: {grid: {display: false}}}}
});
