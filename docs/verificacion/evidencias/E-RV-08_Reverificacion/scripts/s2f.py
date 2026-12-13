from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
INA="(select id_estado from estados where entidad_estados='PROPIEDAD' and nombre_estado='Inactiva')"; ACT="(select id_estado from estados where entidad_estados='PROPIEDAD' and nombre_estado='Activa')"
q(f"update propiedades set id_estado={INA} where id_propiedad in (3,5)")
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
def ver(u,n):
    pg.goto(BASE+u); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(200)
    R[u]=[pg.url,[a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert]') if a.inner_text().strip()]]; shot(pg,n,full=False)
ver('/contratos/3/renovar/','68_inactiva_renovacion')
ver('/inventario/item/7/estado/','69_inactiva_cambio_estado')
ver('/inventario/item/8/reponer/','70_inactiva_reposicion')
ver('/inventario/propiedad/5/','71_inactiva_inventario_consulta')
# POST directo al backend: cambio de estado
pg.goto(BASE+'/inventario/propiedad/5/'); tok=[c['value'] for c in ctx.cookies() if c['name']=='csrftoken'][0]
r=ctx.request.post(BASE+'/inventario/item/7/estado/',form={'csrfmiddlewaretoken':tok,'estado':'6','observaciones':'x'},headers={'Referer':BASE+'/inventario/item/7/estado/'},max_redirects=0)
R['post_estado']=[r.status,r.headers.get('location')]
R['estado_item7']=q("select e.nombre_estado from items_inventario i join estados e using(id_estado) where id_item=7")
r=ctx.request.post(BASE+'/contratos/3/renovar/',multipart={'csrfmiddlewaretoken':tok,'fecha_firma':'2026-12-12'},headers={'Referer':BASE+'/contratos/3/renovar/'},max_redirects=0)
R['post_renovar']=[r.status,r.headers.get('location')]
q(f"update propiedades set id_estado={ACT} where id_propiedad in (3,5)")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r2f.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
