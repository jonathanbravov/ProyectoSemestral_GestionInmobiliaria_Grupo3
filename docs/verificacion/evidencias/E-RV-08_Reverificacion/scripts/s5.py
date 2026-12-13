from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav()
ctx,pg=login(b,'admin@swgi.test')
def msgs(): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
pg.goto(BASE+'/movimientos/categorias/'); pg.wait_for_load_state('networkidle')
pg.select_option('[name=entidad]','EGRESO'); pg.fill('[name=nombre]','Jardinería'); pg.fill('[name=descripcion]','Mantenimiento de áreas verdes (verificación)')
pg.click('button:has-text("Crear categoría")'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['cat_alta']=msgs(); shot(pg,'32_categoria_creada')
R['cat_bd']=q("select id_categoria,entidad_categoria,nombre_categoria from categorias where nombre_categoria='Jardinería'")
ctx.close()
ctx,pg=login(b,'propietario@swgi.test')
def gasto(pid,cat,monto,desc,nombre):
    pg.goto(BASE+f'/movimientos/registrar/?desde_propiedad={pid}&tipo=EGRESO'); pg.wait_for_load_state('networkidle')
    if pg.query_selector('#id_tipo') and pg.is_enabled('#id_tipo'): pg.select_option('#id_tipo','EGRESO')
    v=[o for o in pg.eval_on_selector_all('#id_categoria option','os=>os.map(o=>[o.value,o.textContent.trim()])') if o[1].endswith(cat)][0][0]
    pg.select_option('#id_categoria',v); pg.fill('#id_fecha_efectiva','2026-12-12'); pg.fill('#id_monto',monto); pg.fill('#id_descripcion',desc)
    pg.select_option('#id_tipo_documento','OTRO'); pg.wait_for_timeout(500)
    pg.click('form.swgi-form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
    shot(pg,nombre); return msgs()
R['g1']=gasto(3,'Jardinería','45.00','Poda de jardín (verificación)','33_gasto_categoria_nueva')
R['g2']=gasto(3,'Internet','30.00','Internet diciembre (verificación anulación)','34_gasto_para_anular')
ids=q("select id_movimiento, descripcion_movimiento from movimientos_financieros where descripcion_movimiento like '%(verificación%' and id_propiedad=3 order by 1")
R['ids']=ids
g1=[l.split('|')[0] for l in ids.splitlines() if 'Poda' in l][0]; g2=[l.split('|')[0] for l in ids.splitlines() if 'Internet' in l][0]
# adjuntar
pg.goto(BASE+f'/movimientos/{g1}/adjuntar/'); pg.wait_for_load_state('networkidle')
pg.set_input_files('[name=archivo]','comprobante_v.pdf'); pg.select_option('[name=tipo_documento]','COMPROBANTE_PAGO'); pg.wait_for_timeout(400)
shot(pg,'35_adjuntar_documento_form',full=False)
pg.click('button:has-text("Adjuntar documento")'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['adjuntar']=[pg.url,msgs()]; shot(pg,'36_documento_adjuntado')
R['doc_bd']=q(f"select m.id_movimiento, d.id_documento, d.* from movimientos_financieros m join documentos d using(id_documento) where m.id_movimiento={g1}")
# anular
pg.goto(BASE+f'/movimientos/{g2}/anular/'); pg.wait_for_load_state('networkidle')
pg.fill('[name=motivo]','Registro duplicado durante la verificación'); pg.check('[name=confirmar]')
pg.click('button:has-text("Confirmar y anular")'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['anular']=[pg.url,msgs()]; shot(pg,'37_movimiento_anulado')
R['anul_bd']=q(f"select m.id_movimiento, e.nombre_estado, m.fecha_anulacion is not null, m.motivo_anulacion from movimientos_financieros m join estados e using(id_estado) where id_movimiento={g2}")
pg.goto(BASE+'/movimientos/?propiedad=3&mes=12&anio=2026'); pg.wait_for_load_state('networkidle'); shot(pg,'38_movimientos_p3_listado')
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r5.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
