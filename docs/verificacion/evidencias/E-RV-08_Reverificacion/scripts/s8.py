from h import *
import time,statistics,json,subprocess,platform,os
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
pages=['/','/propiedades/','/propiedades/?modalidad=1','/propiedades/1/','/contratos/','/movimientos/?anio=2026&mes=12','/movimientos/?anio=2025&mes=6','/movimientos/?anio=2025&mes=6&propiedad=1&tipo=EGRESO','/inventario/','/inventario/propiedad/5/acta/','/movimientos/pagos/5/recibo/?pdf=1']
R={}
for u in pages:
    t=[]
    for i in range(10):
        a=time.perf_counter(); r=ctx.request.get(BASE+u); t.append(time.perf_counter()-a); st=r.status
    R[u]={'status':st,'min':round(min(t),3),'mediana':round(statistics.median(t),3),'max':round(max(t),3),'bytes':len(r.body())}
# carga completa del navegador (incluye estáticos) para el inicio y la lista de movimientos
for u in ['/','/movimientos/?anio=2025&mes=6']:
    t=[]
    for i in range(3):
        a=time.perf_counter(); pg.goto(BASE+u); pg.wait_for_load_state('load'); t.append(time.perf_counter()-a)
    R['navegador '+u]={'max':round(max(t),3)}
pg.goto(BASE+'/'); shot(pg,'56_rendimiento_inicio_volumen')
env={'nproc':os.cpu_count(),'kernel':platform.release(),'datos':subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',"select (select count(*) from propiedades where id_usuario=1)||' propiedades del propietario; '||(select count(*) from movimientos_financieros)||' movimientos; '||(select count(*) from periodos_mensuales)||' periodos'"],capture_output=True,text=True).stdout.strip()}
R['_entorno']=env
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('logs/rnf04_rendimiento.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
