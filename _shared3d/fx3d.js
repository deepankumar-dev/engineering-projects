(function(){if(window.__fx3d)return;window.__fx3d=1;
function ready(f){document.readyState!=='loading'?f():document.addEventListener('DOMContentLoaded',f)}
ready(function(){
/* detect the page's own theme: explicit light backdrop -> light mode, otherwise dark */
var light=false;(function(){var qs=[[.5,.5],[.5,.85],[.2,.3],[.8,.3],[.5,.15]],v=0;
 qs.forEach(function(q){var els=document.elementsFromPoint(innerWidth*q[0],innerHeight*q[1]);
  for(var i=0;i<els.length;i++){var st=getComputedStyle(els[i]),b=pl(st.backgroundColor);
   if(b&&b.a>.5){v+=b.l>.5?1:-1;return}
   var gi=st.backgroundImage;if(gi&&gi!=='none'){var m=gi.match(/rgba?\([^)]*\)/);var g=m&&pl(m[0]);if(g&&g.a>.5){v+=g.l>.5?1:-1;return}}}});
 if(v===0){var bc=pl(getComputedStyle(document.body).color);var raw=getComputedStyle(document.body).color;
  /* nothing painted a backdrop: dark text that isn't plain default black means a styled light site */
  light=!!(bc&&bc.l<.25&&raw!=='rgb(0, 0, 0)')}else light=v>0})();
document.documentElement.classList.add(light?'fx3d-light':'fx3d-dark');
/* 3D particle field background */
var c=document.createElement('canvas');c.id='fx3d-bg';document.body.insertBefore(c,document.body.firstChild);
var x=c.getContext('2d'),W,H,mx=0,my=0,N=150,P=[];
function rs(){W=c.width=innerWidth;H=c.height=innerHeight}rs();addEventListener('resize',rs);
for(var i=0;i<N;i++)P.push({x:(Math.random()-.5)*2400,y:(Math.random()-.5)*1600,z:Math.random()*1400,h:180+Math.random()*140});
addEventListener('mousemove',function(e){mx=(e.clientX/W-.5);my=(e.clientY/H-.5)});
var t=0;(function loop(){t+=.004;x.clearRect(0,0,W,H);var ca=Math.cos(t+mx),sa=Math.sin(t+mx),pts=[];
for(var i=0;i<N;i++){var p=P[i];p.z-=2.2;if(p.z<1)p.z=1400;
 var rx=p.x*ca-p.z*sa*.3,ry=p.y+my*200,f=520/(p.z+200),sx=W/2+rx*f,sy=H/2+ry*f;
 pts.push([sx,sy,f,p.h]);x.beginPath();x.fillStyle='hsla('+p.h+',90%,'+(light?45:70)+'%,'+Math.min(1,f*1.1)+')';
 x.arc(sx,sy,Math.max(.4,f*2.6),0,6.283);x.fill()}
for(var a=0;a<N;a++)for(var b=a+1;b<N;b++){var dx=pts[a][0]-pts[b][0],dy=pts[a][1]-pts[b][1],d=dx*dx+dy*dy;
 if(d<9000){x.strokeStyle='hsla('+pts[a][3]+',80%,65%,'+(.18*(1-d/9000))+')';x.beginPath();x.moveTo(pts[a][0],pts[a][1]);x.lineTo(pts[b][0],pts[b][1]);x.stroke()}}
requestAnimationFrame(loop)})();
/* tag panels for 3D card + entrance animation */
var sel='.card,.panel,.box,.tile,.stat,.widget,section,article,form,aside,[class*="card"],[class*="panel"],[class*="tile"],[data-testid="stMetric"],[data-testid="stVerticalBlockBorderWrapper"]';
var seen=new WeakSet(),n=0,spa=!!(document.getElementById('root')||document.getElementById('__next'));
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('fx3d-vis');io.unobserve(e.target)}})},{threshold:.03});
function tag(){document.querySelectorAll(sel).forEach(function(el){
 if(seen.has(el)||el.id==='fx3d-bg'||el.closest('nav,header')||el.offsetWidth<90||el.offsetHeight<40)return;
 if(el.offsetHeight>innerHeight*1.2||el.querySelectorAll(sel).length>6)return; /* skip page-sized wrappers */
 seen.add(el);n++;el.classList.add('fx3d-card');if(!spa){el.classList.add('fx3d-in');el.style.setProperty('--d',((n%8)*0.07)+'s');io.observe(el)}});
 if(!spa)document.querySelectorAll('h1,h2,h3,tbody tr,li').forEach(function(el){if(!seen.has(el)&&!el.closest('.fx3d-card')){seen.add(el);n++;el.classList.add('fx3d-in');el.style.setProperty('--d',((n%10)*0.05)+'s');io.observe(el)}})}
tag();new MutationObserver(function(){clearTimeout(tag.t);tag.t=setTimeout(tag,150)}).observe(document.body,{childList:true,subtree:true});
/* contrast auto-fix: any text with poor contrast gets a readable colour */
function pl(c){var m=(c||'').match(/[\d.]+/g);if(!m||m.length<3)return null;m=m.map(Number);var g=function(v){v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return{l:.2126*g(m[0])+.7152*g(m[1])+.0722*g(m[2]),a:m.length>3?m[3]:1}}
function cr(a,b){return(Math.max(a,b)+.05)/(Math.min(a,b)+.05)}
function fixc(){document.querySelectorAll('body *').forEach(function(e){
 if(e.id==='fx3d-bg'||e.dataset.fxc)return;if(![].some.call(e.childNodes,function(n){return n.nodeType===3&&n.textContent.trim()}))return;
 var s=getComputedStyle(e);if(s.display==='none'||s.visibility==='hidden')return;
 var fg=pl(s.color);if(!fg||fg.a===0||(s.webkitTextFillColor==='rgba(0, 0, 0, 0)'))return;
 var bg=null,p=e;while(p){var b=pl(getComputedStyle(p).backgroundColor);if(b&&b.a>.6){bg=b.l;break}p=p.parentElement}
 if(bg===null)bg=light?.9:.006;if(cr(fg.l,bg)>=4)return;
 e.dataset.fxc=1;var link=e.tagName==='A';
 var light=cr(.78,bg),dark=cr(.005,bg);
 e.style.setProperty('color',dark>light?'#0b0e20':(link?'#7fd6ff':'#e6eaff'),'important')})}
fixc();new MutationObserver(function(){clearTimeout(fixc.t);fixc.t=setTimeout(fixc,300)}).observe(document.body,{childList:true,subtree:true});setTimeout(fixc,1200);
/* mouse tilt */
var cur=null;
document.addEventListener('mousemove',function(e){var el=e.target.closest&&e.target.closest('.fx3d-card');
 if(cur&&cur!==el){cur.style.transform='';}cur=el;if(!el||el.offsetHeight>420||el.offsetWidth>900)return;
 var r=el.getBoundingClientRect(),px=(e.clientX-r.left)/r.width,py=(e.clientY-r.top)/r.height;
 el.style.setProperty('--mx',px*100+'%');el.style.setProperty('--my',py*100+'%');
 el.style.transform='perspective(900px) rotateX('+((.5-py)*8)+'deg) rotateY('+((px-.5)*10)+'deg) translateZ(10px)'});
})})();
