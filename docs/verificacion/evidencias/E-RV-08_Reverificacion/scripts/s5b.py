from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
def msgs(): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
pg.goto(BASE+'/movimientos/11/adjuntar/'); pg.wait_for_load_state('networkidle')
pg.set_input_files('[name=archivo]','comprobante_v.pdf'); pg.select_option('[name=tipo_documento]','COMPROBANTE_PAGO'); pg.wait_for_timeout(400)
R['req']=pg.eval_on_selector('[name=numero_documento]','e=>e.required')
pg.fill('[name=numero_documento]','TRF-2026-0412'); pg.wait_for_timeout(1200)
shot(pg,'35_adjuntar_documento_form',full=False)
pg.click('button:has-text("Adjuntar documento")'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['adjuntar']=[pg.url,msgs()]; shot(pg,'36_documento_adjuntado')
R['doc_bd']=q("select m.id_movimiento, d.id_documento, d.tipo_documento, d.ruta_archivo from movimientos_financieros m join documentos d using(id_documento) where m.id_movimiento=11")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r5b.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
