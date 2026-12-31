"""Junta as páginas do site local em um HTML navegável, para o GitHub Pages."""
import re,os,shutil,urllib.request as u
from urllib.parse import quote
from html.parser import HTMLParser
U="http://localhost:8000";PUBLICO="https://atnee.github.io/abc-regiao-metropolitana/";O=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"docs");shutil.rmtree(O,ignore_errors=True);os.makedirs(O)
get=lambda p:u.urlopen(U+p).read()
ok=lambda p:p.startswith("/") and not re.match(r"/(painel|rss|media|static|busca|sitemap|documentos)",p)
fila=["/"];pag={}
while fila:
    p=fila.pop(0)
    if p in pag: continue
    h=get(p).decode();pag[p]=h
    fila+=[x for x in re.findall(r'href="(/[^"#?]*)"',h) if ok(x) and x not in pag]
hid=lambda p:"capa" if p=="/" else re.sub(r"[^a-z0-9]+","-",p.strip("/"))
img=set();V=[]
def troca(h):
    def src(m):
        x=m[0];n=x.split("/")[-1];d="img/" if x.startswith("/media") else "";f=d+n
        if f not in img:
            img.add(f);os.makedirs(O+"/img",exist_ok=True)
            open(O+"/"+f,"wb").write(get(x))
        return f
    h=re.sub(r'/(?:media/images|static/redacao/marca)/[^"\s,]+',src,h)
    h=h.replace('href="/busca/"','href="#busca"').replace('action="/busca/"','')
    h=re.sub(r'href="(/[^"#?]*)"',lambda m:f'href="#{hid(m[1])}"' if m[1] in pag else 'href="#capa"',h)
    return h
menu=None
for p,h in pag.items():
    t=re.search(r"<title>(.*?)</title>",h,re.S)[1].strip();c=re.search(r'<body class="([^"]+)"',h)[1]
    m=re.search(r'<main id="conteudo">(.*?)</main>',h,re.S)[1]
    m=re.sub(r'(id|aria-labelledby)="(t-[^"]+)"',r'\1="\2"',m)
    m=re.sub(r'(wa\.me/\?text=[^"]*?%20)http[^"]*',lambda x:x[1]+quote(PUBLICO+"#"+hid(p),safe=""),m)
    pai=p.strip("/").split("/");sec=f' data-s="{pai[0]}"' if len(pai)>=2 and pai[0] not in("autor","lugar","assunto") else ""
    lg=re.search(r'<a class="marca"[^>]*><img src="([^"]+)" alt="([^"]+)"',h);lg=f' data-l="{troca(lg[1])}" data-a="{lg[2]}"'
    V.append(f'<main class="{c}" data-v="{hid(p)}" data-t="{t}"{sec}{lg}{"" if p=="/" else " hidden"}>{troca(m)}</main>')
b=pag["/"];hd=troca(re.search(r'<header class="cabeca.*?</header>\s*<div class="menu">.*?</nav></div>',b,re.S)[0]);ft=re.sub(r'<li class="so-no-servidor">.*?</li>','',troca(re.search(r'<footer class="rodape">.*?</footer>\s*(?=<|$)',b[b.index('<footer class="rodape">'):],re.S)[0]),flags=re.S)
css=get("/static/redacao/site.css").decode()
import base64
css=re.sub(r'url\((fontes/[^)]+)\)',lambda m:"url(data:font/woff2;base64,"+base64.b64encode(get("/static/redacao/"+m[1])).decode()+")",css)
open(O+"/site.css","w").write(css)
busca='<main class="cor-vermelho" data-v="busca" data-t="Busca | ABC" hidden><div class="largura lista"><div class="titulo-secao"><h1>Busca</h1></div><form id="fb" role="search"><label class="oculto" for="q">Buscar notícias</label><input id="q" type="search" placeholder="Assunto, cidade ou palavra"><button>Buscar</button></form><p class="apoio" id="nb"></p><div id="rb"></div></div></main>'
js='''{
const vs=[...document.querySelectorAll("main[data-v]")],bar=document.querySelector(".menu");
const ir=()=>{const h=location.hash.slice(1)||"capa",v=vs.find(x=>x.dataset.v===h)||vs[0];
 vs.forEach(x=>x.hidden=x!==v);document.title=v.dataset.t;document.body.className=v.className;
 const lg=document.querySelector(".marca img");if(v.dataset.l){lg.src=v.dataset.l;lg.alt=v.dataset.a}else{lg.src=vs[0].dataset.l;lg.alt=vs[0].dataset.a}
 bar.querySelectorAll("nav a").forEach(a=>a.getAttribute("href")==="#"+(v.dataset.s||v.dataset.v)?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current"));
 scrollTo(0,0);if(h==="busca")document.getElementById("q").focus()};
addEventListener("hashchange",ir);ir();
// Data de Belém, sempre a de hoje; as notícias da demonstração andam junto, em dias inteiros.
const DIA=864e5,ts=[...document.querySelectorAll("time[datetime]")].filter(t=>/\\d\\d\\/\\d\\d\\/\\d{4}/.test(t.textContent)),
 base=ts.map(t=>Date.parse(t.getAttribute("datetime"))),ultima=Math.max(...base),fuso={timeZone:"America/Belem"};
const datas=()=>{const agora=Date.now(),n=Math.max(0,Math.floor((agora-ultima)/DIA))*DIA;
 document.querySelector(".data").textContent="Belém, "+new Intl.DateTimeFormat("pt-BR",{...fuso,weekday:"long",day:"numeric",month:"long",year:"numeric"}).format(agora);
 document.querySelector(".rodape .ano").textContent=new Intl.DateTimeFormat("pt-BR",{...fuso,year:"numeric"}).format(agora);
 ts.forEach((t,i)=>t.textContent=t.textContent.replace(/\\d\\d\\/\\d\\d\\/\\d{4}/,new Intl.DateTimeFormat("pt-BR",{...fuso,day:"2-digit",month:"2-digit",year:"numeric"}).format(base[i]+n)))};
datas();setInterval(datas,6e4);
document.querySelector(".ao-topo").addEventListener("click",e=>{e.preventDefault();scrollTo(0,0)});
const lim=s=>s.normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").toLowerCase(),q=document.getElementById("q");
const achar=e=>{e&&e.preventDefault();const t=lim(q.value.trim()),r=document.getElementById("rb"),vistos=new Set;r.replaceChildren();
 if(t)document.querySelectorAll('main:not([data-v="busca"]) .item').forEach(c=>{const l=c.querySelector("h3 a").getAttribute("href");
  if(!vistos.has(l)&&lim(c.textContent).includes(t)){vistos.add(l);const n=c.cloneNode(true);r.append(n)}});
 document.getElementById("nb").textContent=t?(vistos.size?vistos.size+(vistos.size>1?" matérias encontradas":" matéria encontrada"):"Nenhuma matéria encontrada."):""};
document.getElementById("fb").addEventListener("submit",achar);q.addEventListener("input",()=>achar());
}'''
open(O+"/index.html","w").write(f'''<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>ABC</title><link rel="icon" href="icone.svg" type="image/svg+xml">
<meta name="robots" content="noindex"><meta name="description" content="Protótipo navegável do site do jornal ABC, com home, uma página inicial por editoria, matérias e busca. Logo abc em azul e vermelho, com a bandeira do Pará, uma cor por editoria, e área própria para Carajás. As notícias são fictícias.">
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="site.css">
<style>[hidden]{{display:none!important}}:root{{color-scheme:light}}</style></head><body class="cor-vermelho">
<p class="aviso">Demonstração: notícias fictícias e imagens ilustrativas.</p>
{hd}
{chr(10).join(V)}
{busca}
{ft}
<script>{js}</script>
</body></html>''')
open(O+"/.nojekyll","w").close()
open(O+"/icone.svg","wb").write(get("/static/redacao/marca/icone.svg"))
print(len(pag),"páginas",len(img),"imagens",re.findall(r'(?:src|href)="/[^"]*"',open(O+"/index.html").read())[:5])
from versao_dos_arquivos import versionar
versionar()
