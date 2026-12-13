from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
def msgs(): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
def pago(contrato, fecha, importe, trat, nombre):
    pg.goto(BASE+'/movimientos/pagos/nuevo/'); pg.wait_for_load_state('networkidle')
    pg.select_option('[name=contrato]',contrato); pg.fill('[name=fecha_pago]',fecha); pg.fill('[name=importe_pagado]',importe)
    pg.wait_for_timeout(1200)
    if trat:
        pg.select_option('[name=tratamiento]',trat)
    pg.wait_for_timeout(600); shot(pg,nombre+'_form',full=False)
    pg.click('form.swgi-form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(400)
    shot(pg,nombre); return {'url':pg.url,'msgs':msgs(),'main':pg.inner_text('main')[:900]}
def contrato(url, d, pdf, nombre):
    pg.goto(BASE+url); pg.wait_for_load_state('networkidle')
    for k,v in d.items():
        if pg.eval_on_selector(f'[name={k}]','e=>e.tagName')=='SELECT': pg.select_option(f'[name={k}]',v)
        else: pg.fill(f'[name={k}]',v)
    pg.set_input_files('[name=archivo]',pdf)
    pg.keyboard.press('Tab'); pg.wait_for_timeout(1200)
    if not pg.is_enabled('#revisar-contrato'):
        m=msgs()+[t.inner_text().strip() for t in pg.query_selector_all('[data-validacion]') if t.inner_text().strip()]
        shot(pg,nombre,full=True); return pg.url,['BOTON_DESHABILITADO']+m
    pg.click('#revisar-contrato'); pg.wait_for_timeout(800)
    shot(pg,nombre+'_resumen',full=False)
    if pg.is_visible('#confirmar-contrato'):
        pg.click('#confirmar-contrato'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(500)
    m=msgs(); shot(pg,nombre,full=False); return pg.url,m
R['contrato10']=contrato('/contratos/nuevo/arrendamiento/',{'propiedad':'10','inquilino':'1','fecha_firma':'2026-10-28','fecha_inicio':'2026-11-01','fecha_fin':'2027-10-31','pago_mensual':'400','garantia':'400','dia_pago':'5','dias_alerta':'30'},'contrato_v.pdf','25b_contrato_p10_registrado')
pg.goto(BASE+'/movimientos/pagos/nuevo/')
C=[o for o in pg.eval_on_selector_all('[name=contrato] option','os=>os.map(o=>[o.value,o.textContent])') if 'Propiedad de prueba 10' in o[1]][0][0]
R['ca']=C
R['p1_parcial']=pago(C,'2026-11-05','150',None,'26_pago_parcial')
R['p2_excedente_saldo']=pago(C,'2026-11-20','300','SALDO','27_pago_excedente_saldo')
R['p3_excedente_devolucion']=pago(C,'2026-12-05','380','DEVOLUCION','28_pago_excedente_devolucion')
R['saldos']=q("select * from saldos_favor")
R['pagos']=q("select p.id_pago_arrendamiento, p.numero_recibo, p.fecha_pago, p.importe_pagado, m.monto, m.tipo_movimiento from pago_arrendamiento p join movimientos_financieros m using(id_movimiento) order by 1")
# devolucion
pg.goto(BASE+'/movimientos/devoluciones/nueva/'); pg.wait_for_load_state('networkidle')
opts=pg.eval_on_selector_all('[name=pago] option','os=>os.map(o=>[o.value,o.textContent.trim()])'); R['dev_opts']=opts
if len(opts)>1:
    pg.select_option('[name=pago]',opts[-1][0]); pg.fill('[name=fecha]','2026-12-13'); pg.fill('[name=observacion]','Devolución del excedente al arrendatario (verificación)')
    pg.wait_for_timeout(500); shot(pg,'30_devolucion_form',full=False)
    pg.click('form.swgi-form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(400)
    R['devolucion']={'url':pg.url,'msgs':msgs()}; shot(pg,'31_devolucion_registrada')
    pg.goto(BASE+'/movimientos/devoluciones/nueva/'); R['dev_opts_despues']=pg.eval_on_selector_all('[name=pago] option','os=>os.map(o=>o.textContent.trim())')
R['egresos_dev']=q("select id_movimiento,tipo_movimiento,monto,descripcion_movimiento from movimientos_financieros where id_propiedad=10 order by 1")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r4.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
