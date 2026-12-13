from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav()
def msgs(pg): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
def intento(ident):
    ctx=b.new_context(viewport={'width':1366,'height':900}); pg=ctx.new_page()
    pg.goto(BASE+'/acceso/'); pg.fill('#id_identificador',ident); pg.fill('#id_password',CL); pg.press('#id_password','Enter'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
    return ctx,pg
# A
for i,ident in enumerate(['externo.heredado@swgi.test','externo.heredado']):
    ctx,pg=intento(ident); R[f'externo_{ident}']=[pg.url,msgs(pg)]; shot(pg,f'48_login_externo_rechazado_{i+1}',full=False); ctx.close()
# B admin
ctx,pg=login(b,'admin@swgi.test')
pg.goto(BASE+'/usuarios/'); pg.wait_for_load_state('networkidle'); shot(pg,'49_usuarios_sin_externo')
R['usuarios_lista']=[r.inner_text().replace('\n',' | ')[:150] for r in pg.query_selector_all('table tbody tr')]
pg.goto(BASE+'/usuarios/nuevo/'); pg.wait_for_load_state('networkidle')
R['roles_form']=pg.eval_on_selector_all('[name=rol] option','os=>os.map(o=>o.textContent.trim())')
pg.fill('[name=nombre]','Pedro'); pg.fill('[name=apellido]','Salas'); pg.fill('[name=usuario]','pedro.salas'); pg.fill('[name=email]','pedro.salas@swgi.test'); pg.select_option('[name=rol]','1'); pg.fill('[name=password]',CL)
pg.wait_for_timeout(500); pg.click('form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['alta_pedro']=[pg.url,msgs(pg)]; ctx.close()
pedro=q("select id_usuario from usuarios where nombre_usuario='pedro.salas'"); R['pedro']=pedro
out=subprocess.run(['docker','exec','-i','swgi-backend-1','python','manage.py','shell'],input=f"""
from apps.nucleo.models import Propiedad
from django.forms.models import model_to_dict
b=Propiedad.objects.get(pk=10)
b.pk=None; b.id=None; b.usuario_id={pedro}; b.nombre_propiedad='Departamento de Pedro (otro propietario)'
for f in ('codigo_catastral','clave_catastral'):
    if hasattr(b,f): setattr(b,f,None)
b.save(); print('PROP',b.pk)
""",capture_output=True,text=True); R['prop_pedro_out']=out.stdout[-200:]+out.stderr[-400:]
pp=q(f"select max(id_propiedad) from propiedades where id_usuario={pedro}"); R['prop_pedro']=pp
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r7a.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
