# Runs the site in a browser with stand-ins for Claude's storage, lookup and photo reading.
# See README.md for setup. No real library data is used.
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright
os.chdir(Path(__file__).parent)
L=["0001101","0011001","0010011","0111101","0100011","0110001","0101111","0111011","0110111","0001011"]
P=["LLLLLL","LLGLGG","LLGGLG","LLGGGL","LGLLGG","LGGLLG","LGGGLL","LGLGLG","LGLGGL","LGGLGL"]
inv=lambda s:''.join('10'[int(c)] for c in s)
def ean(code,path,rot=0,blur=0):
    c=code.zfill(13); s="101"
    for ch,p in zip(c[1:7],P[int(c[0])]): s+=L[int(ch)] if p=="L" else inv(L[int(ch)])[::-1]
    s+="01010"+''.join(inv(L[int(x)]) for x in c[7:])+"101"
    im=Image.new("RGB",(3000,2200),(120,90,80)); d=ImageDraw.Draw(im)
    d.rectangle((800,700,2200,1500),fill="white"); m=10
    for i,b in enumerate(s):
        if b=="1": d.rectangle((1000+i*m,800,1000+i*m+m-1,1400),fill="black")
    im=im.rotate(rot,expand=True,fillcolor=(120,90,80)).filter(ImageFilter.GaussianBlur(blur)); im.save(path,quality=85)
ean("9780140328721","a.jpg",4,3); ean("883929247318","b.jpg",90,2)

STUB="""
(()=>{const C={items:new Map(),libraries:new Map([['home',{name:'Home library',members:[{id:'alex',name:'Alex'},{id:'sam',name:'Sam'}],created:'1'}]])},L={items:[],libraries:[]};window.__m=C.items;window.__l=C.libraries;window.__calls=0;let n=0;
const snap=k=>({docs:[...C[k]].map(([id,b])=>({id,exists:true,data:()=>Object.freeze({...b})})),metadata:{fromCache:false}}),fire=k=>L[k].forEach(f=>f(snap(k)));
const db={collection:k=>({doc:(id='d'+(++n)+'x')=>({id,set:async b=>{C[k].set(id,b);fire(k)},update:async b=>{C[k].set(id,{...C[k].get(id),...b});fire(k)},delete:async()=>{C[k].delete(id);fire(k)}}),onSnapshot:f=>{L[k].push(f);setTimeout(()=>f(snap(k)),20)}})};
const s=()=>{};s.limits=async()=>({webSearch:{},images:{}});s.json=async(p,o)=>{__calls++;await new Promise(r=>setTimeout(r,60));if(o.images)return window.__r;
if(p.includes('9780140328721'))return{found:true,title:'Alpha',type:'book',format:'Paperback',confidence:'high'};if(p.includes('883929247318'))return{found:true,title:'Beta',type:'movie',format:'DVD',confidence:'high'};return{found:false}};
window.claude={use:async k=>k=='db'?db:k=='sample'?s:k=='user'?{can:async()=>window.__ro?false:true}:k=='downloads'?{save:async x=>{window.__csv=x.data}}:null}})()"""
html=open('../site/index.html',encoding='utf-8').read()
with sync_playwright() as p:
    b=p.chromium.launch()
    def new(extra=''):
        c=b.new_context(viewport={'width':390,'height':844});g=c.new_page();g.errs=[];g.on('pageerror',lambda e:g.errs.append(str(e)))
        def ro(r):
            u=r.request.url
            if u=='https://t.test/': r.fulfill(body=html,content_type='text/html')
            elif 'zxing' in u: r.fulfill(path='node_modules/@zxing/library/umd/index.min.js',content_type='text/javascript')
            else: r.abort()
        g.route('**/*',ro);g.add_init_script(extra+STUB);g.goto('https://t.test/');g.wait_for_timeout(300);return g
    g=new()
    def code(x,w=350): g.fill('#code',x);g.press('#code','Enter');g.wait_for_timeout(w);print(x[-4:],'|',g.inner_text('#msg'),'|',g.inner_text('#anyway') if g.is_visible('#anyway') else '-','| n',g.evaluate('__m.size'))
    g.click('#scan');g.screenshot(path='w.png');g.click('#wholist >> text=Sam')
    code('9780140328721');code('9780140328721');code('036000291452')
    g.click('#sclose');g.select_option('#me','home/alex');g.click('#scan')
    code('9780140328721');g.click('#anyway');g.wait_for_timeout(200);print('after add:',g.inner_text('#msg'),g.evaluate('__m.size'),'calls',g.evaluate('__calls'))
    g.evaluate("window.__r={found:true,title:'Alpha',type:'audiobook',format:'Audiobook CD',confidence:'high'}");g.set_input_files('#snap','a.jpg');g.wait_for_timeout(500);print('audio cover:',g.inner_text('#msg'))
    g.check('#only');code('883929247318');g.screenshot(path='s1.png');code('9780140328721');g.set_input_files('#snap','a.jpg');g.wait_for_timeout(500);print('check cover:',g.inner_text('#msg'))
    g.click('#sclose');g.wait_for_timeout(50)
    g.click('#import');g.fill('#itext','Title,Authors,Release date\n"Gamma, the second","A. Writer",2019-04-01\nAlpha,Someone,2001-01-01\nDelta,B,\nDelta,B,');print(g.inner_text('#prev'),'|',g.inner_text('#igo'));g.click('#igo');g.wait_for_timeout(200);print(g.inner_text('#prev'))
    g.fill('#itext','Epsilon\tC. Person\nZeta\tD');print('paste:',g.inner_text('#prev'));g.click('#iclose')
    g.click('#manage');g.click('#newlib');f=g.locator('#liblist form').nth(1);f.locator('input').nth(0).fill('The Smiths');f.locator('input').nth(1).fill('Dave');f.locator('text=Save').click();g.wait_for_timeout(100);print(g.inner_text('#lmsg'));g.screenshot(path='s2.png')
    g.locator('#liblist form').nth(0).locator('text=Remove').nth(1).click();print(g.inner_text('#lmsg'));g.click('#lclose')
    dv=g.evaluate("[...__l.entries()].filter(([k])=>k!='home').map(([k,v])=>k+'/'+v.members[0].id)[0]");g.select_option('#me',dv);g.click('#scan');g.uncheck('#only');code('9780140328721');g.click('#sclose')
    print(g.locator('#people button').all_inner_texts(),g.locator('#lib option').all_inner_texts());g.select_option('#lib','home');print(g.locator('#people button').all_inner_texts(),g.locator('#chips button').all_inner_texts());g.click('#people >> text=Sam');print(g.locator('#list b').all_inner_texts(),g.inner_text('#count'));g.click('#people >> text=Everyone')
    g.click('#list button >> nth=0');g.select_option('#f_owner','home/sam');g.click('#save');g.wait_for_timeout(100);print(g.locator('#people button').all_inner_texts(),'ov',g.evaluate('document.documentElement.scrollWidth'))
    g.click('#csv');print(g.evaluate("__csv.split('\\r\\n').slice(0,2)"));g.evaluate('scrollTo(0,0)');g.screenshot(path='s3.png',full_page=True);print(g.errs)
    v=new('window.__ro=true;');v.click('#scan');v.fill('#code','036000291452');v.press('#code','Enter');v.wait_for_timeout(300);print('viewer:',v.inner_text('#msg'),v.is_visible('#anyway'),v.is_visible('#only'),v.evaluate('__m.size'),v.errs)
    b.close()
