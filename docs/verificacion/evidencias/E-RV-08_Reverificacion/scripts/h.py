import re, json, time, os
from playwright.sync_api import sync_playwright
BASE='http://127.0.0.1:8080'
CL='Swgi2026!'
CAP='/home/user/ev/capturas'
def nav():
    p=sync_playwright().start()
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox','--no-proxy-server'])
    return p,b
def login(b, email):
    ctx=b.new_context(viewport={'width':1366,'height':900}, locale='es-EC')
    pg=ctx.new_page()
    pg.goto(BASE+'/acceso/'); pg.fill('#id_identificador',email); pg.fill('#id_password',CL)
    pg.press('#id_password','Enter'); pg.wait_for_load_state('networkidle')
    return ctx,pg
def shot(pg,name,full=True):
    pg.screenshot(path=f'{CAP}/{name}.png', full_page=full); return name
def campos(pg):
    return pg.eval_on_selector_all('form input, form select, form textarea', 'els=>els.map(e=>[e.tagName,e.name,e.type,e.id])')
