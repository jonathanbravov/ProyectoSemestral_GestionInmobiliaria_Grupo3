from h import *
import json
R={}
p,b=nav()
def avisos(pg): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist, [data-validacion]') if a.inner_text().strip()]
def enviar(pg, sel='form.swgi-form button.btn-primary >> nth=-1'):
    pg.eval_on_selector_all('form','fs=>fs.forEach(f=>f.noValidate=true)')
    pg.eval_on_selector_all('button[disabled]','bs=>bs.forEach(b=>b.disabled=false)')
    pg.click(sel); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(250)
# 1 login inválido
ctx=b.new_context(viewport={'width':1366,'height':900}); pg=ctx.new_page()
pg.goto(BASE+'/acceso/'); pg.fill('#id_identificador','propietario@swgi.test'); pg.fill('#id_password','incorrecta'); pg.press('#id_password','Enter'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(250)
R['1_login_invalido']=avisos(pg); shot(pg,'60_err_login',full=False); ctx.close()
ctx,pg=login(b,'propietario@swgi.test')
# 2 propiedad vacía
pg.goto(BASE+'/propiedades/nueva/'); enviar(pg,'form button.btn-primary >> nth=-1'); R['2_propiedad_vacia']=avisos(pg); shot(pg,'61_err_propiedad_vacia')
# 3 movimiento con monto negativo y fecha futura
pg.goto(BASE+'/movimientos/registrar/?desde_propiedad=3&tipo=EGRESO')
v=pg.eval_on_selector_all('#id_categoria option','os=>os.map(o=>o.value)')[1]; pg.select_option('#id_categoria',v)
pg.eval_on_selector('#id_fecha_efectiva','e=>e.removeAttribute("max")'); pg.fill('#id_fecha_efectiva','2027-02-01'); pg.fill('#id_monto','-5'); pg.fill('#id_descripcion','x'); pg.select_option('#id_tipo_documento','OTRO')
enviar(pg); R['3_movimiento_invalido']=avisos(pg); shot(pg,'62_err_movimiento')
# 4 comprobante con extensión no permitida
pg.goto(BASE+'/movimientos/registrar/?desde_propiedad=3&tipo=EGRESO'); pg.select_option('#id_categoria',v); pg.fill('#id_fecha_efectiva','2026-12-01'); pg.fill('#id_monto','12'); pg.fill('#id_descripcion','archivo malo'); pg.select_option('#id_tipo_documento','OTRO')
pg.set_input_files('#id_archivo','malo.txt'); pg.wait_for_timeout(400); enviar(pg); R['4_archivo_txt']=avisos(pg); shot(pg,'63_err_archivo')
# 5 contrato con fin anterior al inicio
pg.goto(BASE+'/contratos/nuevo/arrendamiento/'); pg.select_option('[name=propiedad]','4'); pg.select_option('[name=inquilino]','1')
for k,vv in {'fecha_firma':'2026-12-01','fecha_inicio':'2026-12-10','fecha_fin':'2026-11-30','pago_mensual':'0','garantia':'-1','dia_pago':'40'}.items(): pg.fill(f'[name={k}]',vv)
pg.keyboard.press('Tab'); pg.wait_for_timeout(1000); R['5a_contrato_cliente']=avisos(pg)
pg.evaluate("document.querySelector('[name=confirmar_resumen]').value='on'")
pg.set_input_files('[name=archivo]','malo.txt'); enviar(pg,'#revisar-contrato'); pg.wait_for_timeout(500)
R['5b_contrato_servidor']=avisos(pg); shot(pg,'64_err_contrato')
# 6 ítem con cantidad 0
pg.goto(BASE+'/inventario/propiedad/5/item/nuevo/'); pg.fill('[name=descripcion]','Silla'); pg.fill('[name=cantidad]','0'); pg.fill('[name=valor_unitario]','-3')
enviar(pg,'form button.btn-primary >> nth=-1'); R['6_item_invalido']=avisos(pg); shot(pg,'65_err_item')
# 7 cobro superior sin elegir tratamiento
pg.goto(BASE+'/movimientos/pagos/nuevo/'); o=pg.eval_on_selector_all('[name=contrato] option','os=>os.map(o=>[o.value,o.textContent])'); c=[x for x in o if 'Local Plaza' in x[1]][0][0]
pg.select_option('[name=contrato]',c); pg.fill('[name=fecha_pago]','2026-12-13'); pg.fill('[name=importe_pagado]','900'); pg.wait_for_timeout(1000)
enviar(pg); R['7_cobro_sin_tratamiento']=avisos(pg); shot(pg,'66_err_cobro')
# 8 404
pg.goto(BASE+'/propiedades/9999/'); R['8_404']=pg.inner_text('main')[:120]
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('logs/rnf12_mensajes.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
