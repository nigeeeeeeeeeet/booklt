/* Liquid Checkout "Tidepool" — порт на ванільний JS (WebGL).
   Вода на карті + крапля, що перетікає між полями й заповнює кнопку оплати.
   Без WebGL залишається CSS-фолбек. Оригінал: Nimbus UI. */
(function () {
  const $ = (id) => document.getElementById(id);
  const form = $("pay-form");
  if (!form) return;
  const reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const card = $("pc-card"), front = $("pc-front"), scene = $("pc-scene"), stage = $("pc-stage");
  const panel = $("pay-panel"), btn = $("pay-btn"), label = $("pay-label");
  const inp = { number: $("in-number"), name: $("in-name"), expiry: $("in-expiry"), cvc: $("in-cvc") };
  const token = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const original = label.textContent;
  let phase = "edit", focusKey = "number";

  /* ================= WebGL helpers ================= */
  const VERT = "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}";
  function makeGL(canvas, frag, names) {
    const gl = canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false });
    if (!gl) return null;
    const sh = (t, src) => { const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s); return gl.getShaderParameter(s, gl.COMPILE_STATUS) ? s : null; };
    const vs = sh(gl.VERTEX_SHADER, VERT), fs = sh(gl.FRAGMENT_SHADER, frag), p = gl.createProgram();
    if (!vs || !fs) return null;
    gl.attachShader(p, vs); gl.attachShader(p, fs); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return null;
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(p, "a");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const u = {};
    names.forEach((n) => (u[n] = gl.getUniformLocation(p, n)));
    return { gl, u };
  }

  /* ================= 1. Водяна карта ================= */
  const CARD_FRAG = `precision highp float;
uniform vec2 uRes;uniform float uDpr;uniform float uTime;uniform vec2 uTilt;uniform float uLevel;uniform float uSlope;uniform float uWave;
uniform vec3 uA;uniform vec3 uB;uniform vec3 uW;uniform float uR;uniform float uBub;uniform float uOk;uniform vec4 uRip[4];
float sdRB(vec2 p,vec2 b,float r){vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float caus(vec2 p,float t){vec2 q=p;float c=0.;for(int i=0;i<3;i++){q+=vec2(sin(q.y*1.1+t),cos(q.x*1.3-t*.7))*.6;c+=1./(1.+16.*abs(sin(q.x)*sin(q.y)));}return c/3.;}
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float surfY(float x){
 float rip=0.;for(int i=0;i<4;i++){vec4 R=uRip[i];if(R.w>0.){float dx=abs(x-R.x)-R.z*240.;rip+=R.w*exp(-R.z*1.8)*sin(dx*.13)*exp(-dx*dx/700.);}}
 return uRes.y*(1.-uLevel)+uSlope*(x-uRes.x*.5)+uWave*sin(x*.045+uTime*2.6)+(.9+uWave*.25)*sin(x*.11-uTime*1.7)+rip*4.;}
void main(){
 vec2 p=vec2(gl_FragCoord.x,uRes.y*uDpr-gl_FragCoord.y)/uDpr;
 vec2 c=uRes*.5;float d=sdRB(p-c,c-.5,uR);float m=smoothstep(.8,-.8,d);
 if(m<=0.){gl_FragColor=vec4(0.);return;}
 vec2 uv=p/uRes;
 vec3 col=mix(uA,uB,clamp(uv.y*.75+uv.x*.4,0.,1.));
 vec2 lp=vec2(.22-uTilt.x*.3,.15-uTilt.y*.3);vec2 q=(uv-lp)*vec2(1.5,2.3);
 col+=.16*exp(-dot(q,q)*2.5);
 float s=surfY(p.x);
 float sd=p.y-s;
 float under=smoothstep(-.8,.8,sd);
 float depth=clamp(sd/uRes.y,0.,1.);
 vec2 n=vec2(surfY(p.x+1.)-s,1.);
 vec3 wc=mix(uW,uW*vec3(.35,.6,.85),depth*1.3);
 float cs=caus(p*.042+vec2(uSlope*3.,uTime*.05),uTime*.9);
 wc+=vec3(.8,.96,1.)*smoothstep(.55,1.,cs)*.38*(1.-depth*.7);
 float bub=0.;
 for(int i=0;i<7;i++){float fi=float(i);float bx=uRes.x*(.1+.8*hash(vec2(fi,3.1)));float sp=30.+40.*hash(vec2(fi,7.7));
  float by=uRes.y-mod(uTime*sp+hash(vec2(fi,1.3))*uRes.y,uRes.y*1.2);float br=1.2+2.2*hash(vec2(fi,9.1));
  vec2 bp=p-vec2(bx+sin(uTime*2.+fi)*3.,by);float bd=length(bp)-br;
  bub+=(smoothstep(.8,-.8,bd)*.25+smoothstep(.8,0.,abs(bd))*.5)*step(s+br,by);}
 wc+=vec3(1.)*bub*uBub;
 col=mix(col,mix(col,wc,.74),under);
 col+=vec3(1.)*(exp(-pow(sd+1.,2.)/2.)*.75+exp(-pow(sd-3.5,2.)/12.)*.14);
 col=mix(col,col+vec3(-.02,.06,.03),uOk);
 float ang=dot(uv-.5,normalize(vec2(1.,.55)))+uTilt.x*.32-uTilt.y*.22;
 vec3 irid=.5+.5*cos(6.2831*(vec3(0.,.33,.67)+ang*1.7+uTime*.03));
 float sheen=exp(-pow((ang-.06)/.07,2.))*.2+exp(-pow((ang+.3)/.025,2.))*.1;
 col+=mix(vec3(1.),irid,.5)*sheen;
 float rim=smoothstep(-7.,0.,d);
 col=mix(col,mix(vec3(1.),irid,.65),rim*.16);
 col+=smoothstep(-1.6,0.,d)*.35*(.35+.65*(1.-uv.y));
 col+=(hash(p+fract(uTime))-.5)*.014;
 gl_FragColor=vec4(col*m,m);
}`;
  const THEMES = { sky: { a: [.2, .62, 1], b: [0, .3, .82], w: [.5, .92, 1] }, glass: { a: [.93, .97, 1], b: [.72, .87, .99], w: [.2, .74, 1] }, deep: { a: [.09, .15, .32], b: [.02, .04, .12], w: [0, .6, 1] } };
  const cs = {
    theme: "sky", flipped: false, levelT: 0.42, bubbles: false, success: false,
    tilt: { x: 0, y: 0, vx: 0, vy: 0 }, aim: { x: 0, y: 0, on: false }, flip: { a: 0, v: 0 },
    slope: { s: 0, v: 0 }, lvl: { l: 0.42, v: 0 }, ok: 0, rips: [], time: 0, W: 340, H: 214, R: 18,
  };
  const cardGL = makeGL($("pc-gl"), CARD_FRAG, ["uRes", "uDpr", "uTime", "uTilt", "uLevel", "uSlope", "uWave", "uA", "uB", "uW", "uR", "uBub", "uOk", "uRip"]);
  if (cardGL) front.classList.add("gl-card");

  function cardResize() {
    cs.W = scene.clientWidth || 340; cs.H = Math.round(cs.W / 1.586); cs.R = Math.round(cs.W * 0.052);
    const cv = $("pc-gl"), dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = Math.round(cs.W * dpr); cv.height = Math.round(cs.H * dpr);
  }
  function cardSplash(amp) { if (reduce) return; cs.rips.push({ x: cs.W / 2, age: 0, amp }); cs.lvl.v += 0.25 * amp; }
  function cardStep(dt) {
    const s = cs; s.time += dt;
    const ax = s.aim.on ? s.aim.x : reduce ? 0 : Math.sin(s.time * 0.7) * 0.18;
    const ay = s.aim.on ? s.aim.y : reduce ? 0 : Math.sin(s.time * 0.53 + 1) * 0.12;
    if (reduce) { s.tilt.x = ax; s.tilt.y = ay; } else {
      s.tilt.vx += (60 * (ax - s.tilt.x) - 11 * s.tilt.vx) * dt; s.tilt.vy += (60 * (ay - s.tilt.y) - 11 * s.tilt.vy) * dt;
      s.tilt.x += s.tilt.vx * dt; s.tilt.y += s.tilt.vy * dt;
    }
    const fa = s.flipped ? 180 : 0;
    if (reduce) s.flip.a = fa; else {
      const before = s.flip.a;
      s.flip.v += (150 * (fa - s.flip.a) - 17 * s.flip.v) * dt; s.flip.a += s.flip.v * dt;
      if (Math.abs(fa - before) > 1) s.slope.v += (s.flip.v > 0 ? 1 : -1) * dt * 1.4;
    }
    const slopeT = -s.tilt.x * 0.075;
    if (reduce) s.slope.s = slopeT; else { s.slope.v += (26 * (slopeT - s.slope.s) - 1.6 * s.slope.v) * dt; s.slope.s += s.slope.v * dt; }
    s.slope.s = Math.max(-0.35, Math.min(0.35, s.slope.s));
    if (reduce) s.lvl.l = s.levelT; else { s.lvl.v += (14 * (s.levelT - s.lvl.l) - 5 * s.lvl.v) * dt; s.lvl.l += s.lvl.v * dt; }
    s.ok += ((s.success ? 1 : 0) - s.ok) * Math.min(1, dt * 4);
    s.rips.forEach((r) => (r.age += dt)); s.rips = s.rips.filter((r) => r.age < 2);
  }
  function cardDraw() {
    const s = cs, tx = s.tilt.x, ty = s.tilt.y;
    card.style.transform = `rotateX(${(-ty * 13).toFixed(3)}deg) rotateY(${(tx * 17 + s.flip.a).toFixed(3)}deg) rotateZ(${(tx * 2.2).toFixed(3)}deg)`;
    if (!cardGL) return;
    const { gl: c, u } = cardGL, T = THEMES[s.theme], dpr = Math.min(window.devicePixelRatio || 1, 2);
    c.viewport(0, 0, c.drawingBufferWidth, c.drawingBufferHeight);
    c.uniform2f(u.uRes, s.W, s.H); c.uniform1f(u.uDpr, dpr); c.uniform1f(u.uTime, s.time);
    c.uniform2f(u.uTilt, tx, ty); c.uniform1f(u.uLevel, s.lvl.l); c.uniform1f(u.uSlope, s.slope.s);
    c.uniform1f(u.uWave, reduce ? 0 : Math.min(1.2 + Math.abs(s.slope.v) * 6 + Math.abs(s.lvl.v) * 30, 6));
    c.uniform3fv(u.uA, T.a); c.uniform3fv(u.uB, T.b); c.uniform3fv(u.uW, T.w);
    c.uniform1f(u.uR, s.R); c.uniform1f(u.uBub, s.bubbles && !reduce ? 1 : 0); c.uniform1f(u.uOk, s.ok);
    const rips = new Float32Array(16);
    s.rips.slice(-4).forEach((r, i) => rips.set([r.x, 0, r.age, r.amp], i * 4));
    c.uniform4fv(u.uRip, rips);
    c.clearColor(0, 0, 0, 0); c.clear(c.COLOR_BUFFER_BIT); c.drawArrays(c.TRIANGLES, 0, 3);
  }
  stage.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    const r = scene.getBoundingClientRect();
    cs.aim.x = Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width - 0.5) * 2));
    cs.aim.y = Math.max(-1, Math.min(1, ((e.clientY - r.top) / r.height - 0.5) * 2));
    cs.aim.on = true;
  });
  stage.addEventListener("pointerleave", () => (cs.aim.on = false));
  stage.addEventListener("pointerdown", (e) => { const r = scene.getBoundingClientRect(); cs.rips.push({ x: e.clientX - r.left, age: 0, amp: 0.8 }); });

  /* ================= 2. Крапля на скляній панелі ================= */
  const FRAG = `precision highp float;
uniform vec2 uRes;uniform float uDpr;uniform float uTime;uniform vec4 uCard;uniform float uCardR;
uniform vec4 uBox[2];uniform float uBoxR[2];uniform vec4 uSat[4];uniform vec4 uRip[6];uniform vec3 uMouse;uniform vec3 uFront;
uniform float uDark;uniform float uAmb;uniform float uBlue;
float sdRB(vec2 p,vec2 b,float r){vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
float smin(float a,float b,float k){float h=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,h)-k*h*(1.-h);}
float dropD(vec2 p){float d=1e4;
 for(int i=0;i<2;i++){vec4 B=uBox[i];if(B.z>.5){vec2 q=p;
  if(i==0){float f=exp(-pow(q.x-uFront.x,2.)/200.);q.x+=f*uFront.y*(sin(q.y*.2+uTime*7.)+.5*sin(q.y*.37-uTime*5.));}
  d=smin(d,sdRB(q-B.xy,B.zw,uBoxR[i]),12.);}}
 for(int i=0;i<4;i++){vec4 S=uSat[i];if(S.z>.5){d=smin(d,length(p-S.xy)-S.z,12.);}}
 return d;}
float cardD(vec2 p){vec2 h=uCard.zw*.5;return sdRB(p-uCard.xy-h,h,uCardR);}
float lens(float d,float w){float t=clamp(-d/w,0.,1.);return sqrt(1.-(1.-t)*(1.-t));}
float waves(vec2 p){float w=0.;
 for(int i=0;i<6;i++){vec4 R=uRip[i];if(R.w>0.){float x=length(p-R.xy)-R.z*240.;w+=R.w*exp(-R.z*1.7)*sin(x*.3)*exp(-x*x/700.);}}
 vec2 m=p-uMouse.xy;w+=uMouse.z*3.6*exp(-dot(m,m)/1400.);
 w+=uAmb*(sin(p.x*.04+p.y*.02+uTime*1.1)*.45+sin(p.x*.11-uTime*.8+p.y*.13)*.25);return w;}
float H(vec2 p){float dc=cardD(p);return lens(dc,18.)*2.4+lens(dropD(p),11.)*7.5+waves(p)*smoothstep(0.,9.,-dc);}
float caus(vec2 p,float t){vec2 q=p;float c=0.;for(int i=0;i<3;i++){q+=vec2(sin(q.y*1.1+t),cos(q.x*1.3-t*.7))*.6;c+=1./(1.+16.*abs(sin(q.x)*sin(q.y)));}return c/3.;}
void main(){
 vec2 p=vec2(gl_FragCoord.x,uRes.y*uDpr-gl_FragCoord.y)/uDpr;
 float dp=cardD(p);if(dp>16.){gl_FragColor=vec4(0.);return;}
 float dd=dropD(p);
 float h0=H(p);vec3 n=normalize(vec3(h0-H(p+vec2(1.,0.)),h0-H(p+vec2(0.,1.)),1.));
 vec3 V=vec3(0.,0.,1.);
 float spec=pow(max(dot(reflect(-normalize(vec3(-.45,-.8,.85)),n),V),0.),70.);
 float spec2=pow(max(dot(reflect(-normalize(vec3(.6,.75,.7)),n),V),0.),22.)*.3;
 float fres=clamp((1.-n.z)*4.,0.,1.);
 vec3 irid=.5+.5*cos(6.2831*(vec3(0.,.33,.67)+fres*.85+p.x*.0028+p.y*.0015+uTime*.035));
 float pm=smoothstep(1.,-1.,dp);float dm=smoothstep(1.,-1.,dd)*smoothstep(1.,-2.,dp);
 float sh=smoothstep(9.,-9.,dropD(p-vec2(0.,5.)))*(1.-dm)*pm*(.11+.07*uDark+.08*uBlue);
 vec3 c=vec3(0.,.14,.36)*sh;float a=sh;
 float pa=clamp(pm*(fres*.5+spec*.9+spec2),0.,1.);
 c=mix(vec3(1.),irid,.5*fres)*pa+c*(1.-pa);a=pa+a*(1.-pa);
 float th=lens(dd,11.);
 float cs=caus((p+n.xy*th*18.)*.085,uTime*.9);
 vec3 tint=mix(vec3(.80,.95,1.),vec3(.55,.82,1.),uDark);
 float rim=dm*(1.-smoothstep(0.,8.,-dd));
 float cres=dm*smoothstep(.12,.55,dot(n.xy,normalize(vec2(.55,.85))))*smoothstep(0.,3.,-dd);
 float body=.5+.5*clamp(-n.y*3.,-1.,1.);
 float da=dm*(.26+.14*body)*(1.-.35*uDark);vec3 dc=mix(tint,vec3(1.),body*.6);
 vec3 bw=mix(vec3(.35,.86,1.),vec3(0.,.52,.98),clamp(.5-n.y*2.+th*.3,0.,1.));
 dc=mix(dc,bw,uBlue);da=mix(da,dm*.9,uBlue);
 float la=rim*.22;vec3 lc=mix(vec3(0.,.42,.78),vec3(.1,.55,.95),uDark);dc=lc*la+dc*da*(1.-la);da=la+da*(1.-la);
 la=clamp(cres*.7+smoothstep(.6,1.,cs)*(.28+.25*uBlue)*th*dm,0.,1.);dc=vec3(1.)*la+dc*(1.-la);da=la+da*(1.-la);
 la=clamp(dm*(spec*1.2+spec2*.5),0.,1.);dc=vec3(1.)*la+dc*(1.-la);da=la+da*(1.-la);
 la=dm*smoothstep(-2.,0.,dd)*.4;dc=mix(vec3(1.),irid,.35)*la+dc*(1.-la);da=la+da*(1.-la);
 c=dc+c*(1.-da);a=da+a*(1.-da);
 gl_FragColor=vec4(c,a);
}`;
  const PAD = 14;
  const mkBox = () => ({ x: 0, y: 0, w: 0, h: 0, vx: 0, vy: 0, vw: 0, vh: 0 });
  const prog = { p: 0, raf: 0 };
  const P = { a: mkBox(), b: mkBox(), lead: 0, lagUntil: 0, sats: [], rips: [], mouse: { x: 0, y: 0, s: 0, on: false }, blue: 0, blueT: 0, moving: false, split: false, ready: false, w: 0, h: 0, ch: 0, time: 0 };
  const panelGL = makeGL($("pay-gl"), FRAG, ["uRes", "uDpr", "uTime", "uCard", "uCardR", "uBox", "uBoxR", "uSat", "uRip", "uMouse", "uFront", "uDark", "uAmb", "uBlue"]);
  if (panelGL) panel.classList.add("gl-panel");

  function getTarget() {
    const pr = panel.getBoundingClientRect();
    if (phase === "processing" || phase === "success") {
      const b = btn.getBoundingClientRect(), hh = b.height / 2;
      if (phase === "success") { const rr = hh * 0.92; return { x: PAD + b.left - pr.left + b.width / 2, y: PAD + b.top - pr.top + hh, w: rr, h: rr, r: rr }; }
      const w = Math.max(hh, (b.width / 2) * prog.p);
      return { x: PAD + b.left - pr.left + w, y: PAD + b.top - pr.top + hh, w, h: hh, r: hh };
    }
    const b = (inp[focusKey] || inp.number).getBoundingClientRect(), h = b.height / 2 + 2;
    return { x: PAD + b.left - pr.left + b.width / 2, y: PAD + b.top - pr.top + b.height / 2, w: b.width / 2 + 2, h, r: 10 };
  }
  function panelResize() {
    const s = P; s.w = panel.offsetWidth; s.h = panel.offsetHeight;
    const cv = $("pay-gl"), dpr = Math.min(window.devicePixelRatio || 1, 1.75);
    const W = s.w + PAD * 2, Hc = Math.ceil((s.h + PAD * 2) / 96) * 96;
    if (Hc !== s.ch || cv.width !== Math.round(W * dpr)) {
      s.ch = Hc; cv.width = Math.round(W * dpr); cv.height = Math.round(Hc * dpr);
      cv.style.width = W + "px"; cv.style.height = Hc + "px";
    }
  }
  function flow(lag) {
    const s = P, T = getTarget();
    s.lead = Math.hypot(T.x - s.a.x, T.y - s.a.y) <= Math.hypot(T.x - s.b.x, T.y - s.b.y) ? 0 : 1;
    s.lagUntil = performance.now() + (lag || 90); s.moving = true; s.split = false;
  }
  function ripple(x, y, amp) { if (!reduce) P.rips.push({ x, y, age: 0, amp }); }
  function shake() { if (reduce) return; const head = P.lead === 0 ? P.a : P.b; head.vx += 420; head.vw -= 160; P.moving = true; }
  function panelStep(dt, now) {
    const s = P; s.time += dt;
    const T = getTarget(); let still = true;
    s.blue += (s.blueT - s.blue) * Math.min(1, dt * 5);
    if (Math.abs(s.blueT - s.blue) > 0.01) still = false;
    if (!s.ready) { Object.assign(s.a, T); Object.assign(s.b, T); s.ready = true; }
    const bodies = [s.a, s.b];
    if (reduce) {
      for (const B of bodies) Object.assign(B, { x: T.x, y: T.y, w: T.w, h: T.h, vx: 0, vy: 0, vw: 0, vh: 0 });
      s.sats = [];
    } else {
      bodies.forEach((B, i) => {
        const lead = i === s.lead, k = lead ? 210 : 60, c = lead ? 25 : 13, f = !lead && now < s.lagUntil ? 0.04 : 1;
        B.vx += (k * (T.x - B.x) - c * B.vx) * dt * f; B.vy += (k * (T.y - B.y) - c * B.vy) * dt * f;
        B.vw += (k * (T.w - B.w) - c * B.vw) * dt * f; B.vh += (k * (T.h - B.h) - c * B.vh) * dt * f;
        B.x += B.vx * dt; B.y += B.vy * dt; B.w = Math.max(0, B.w + B.vw * dt); B.h = Math.max(0, B.h + B.vh * dt);
        if (Math.abs(T.x - B.x) + Math.abs(T.y - B.y) + Math.abs(T.w - B.w) + Math.abs(T.h - B.h) > 0.6 || Math.abs(B.vx) + Math.abs(B.vy) + Math.abs(B.vw) > 4) still = false;
      });
      const head = bodies[s.lead], tail = bodies[1 - s.lead];
      const dist = Math.hypot(head.x - tail.x, head.y - tail.y);
      if (!s.split && s.moving && dist > Math.min(head.w, head.h) + Math.min(tail.w, tail.h) + 6) {
        s.split = true;
        [0.3, 0.55, 0.8].forEach((t, j) => s.sats.push({
          x: tail.x + (head.x - tail.x) * t + (Math.random() - 0.5) * 20, y: tail.y + (head.y - tail.y) * t + (Math.random() - 0.5) * 10,
          vx: (head.vx + tail.vx) * 0.3, vy: (head.vy + tail.vy) * 0.3, r: 7.5 - j * 1.2 + Math.random() * 1.5, k: 60 + Math.random() * 70,
        }));
      }
      s.sats = s.sats.filter((d) => {
        d.vx += (d.k * (head.x - d.x) - 9 * d.vx) * dt; d.vy += (d.k * (head.y - d.y) - 9 * d.vy) * dt;
        d.x += d.vx * dt; d.y += d.vy * dt;
        if (Math.abs(head.x - d.x) < head.w * 0.8 && Math.abs(head.y - d.y) < head.h * 0.9) d.r -= dt * 30;
        return d.r > 0.6;
      });
      if (s.sats.length) still = false;
    }
    if (s.moving && still) { s.moving = false; if (!reduce) s.rips.push({ x: T.x, y: T.y, age: 0, amp: s.split ? 1 : 0.5 }); }
    s.rips.forEach((p) => (p.age += dt)); s.rips = s.rips.filter((p) => p.age < 2.4);
    s.mouse.s += ((s.mouse.on ? 1 : 0) - s.mouse.s) * Math.min(1, dt * 7);
  }
  function panelDraw() {
    if (!panelGL) return;
    const s = P, head = s.lead === 0 ? s.a : s.b, tail = s.lead === 0 ? s.b : s.a;
    const gap = Math.hypot(head.x - tail.x, head.y - tail.y) - (Math.min(head.w, head.h) + Math.min(tail.w, tail.h));
    const thin = Math.max(0, Math.min(1, (gap + 40) / 60)), R0 = getTarget().r;
    const shape = (B, k) => { const w = B.w * (1 - k * thin), h = B.h * (1 - k * 0.4 * thin); return { w, h, r: Math.max(0, Math.min(R0 + (Math.min(w, h) - R0) * thin, w, h)) }; };
    const hs = shape(head, 0.25), ts = shape(tail, 0.55), { gl: c, u } = panelGL, dpr = Math.min(window.devicePixelRatio || 1, 1.75);
    c.viewport(0, 0, c.drawingBufferWidth, c.drawingBufferHeight);
    c.uniform2f(u.uRes, s.w + PAD * 2, s.ch); c.uniform1f(u.uDpr, dpr); c.uniform1f(u.uTime, s.time);
    c.uniform4f(u.uCard, PAD, PAD, s.w, s.h); c.uniform1f(u.uCardR, 28);
    const on = (B) => B.w > 1 && B.h > 1;
    c.uniform4fv(u.uBox, new Float32Array([head.x, head.y, on(hs) ? hs.w : 0, hs.h, tail.x, tail.y, on(ts) ? ts.w : 0, ts.h]));
    c.uniform1fv(u.uBoxR, new Float32Array([hs.r, ts.r]));
    const sats = new Float32Array(16); s.sats.slice(0, 4).forEach((d, i) => sats.set([d.x, d.y, d.r, 0], i * 4)); c.uniform4fv(u.uSat, sats);
    const rips = new Float32Array(24); s.rips.slice(-6).forEach((p, i) => rips.set([p.x, p.y, p.age, p.amp], i * 4)); c.uniform4fv(u.uRip, rips);
    c.uniform3f(u.uMouse, s.mouse.x, s.mouse.y, s.mouse.s);
    c.uniform3f(u.uFront, head.x + head.w, reduce ? 0 : Math.min(Math.abs(head.vw) * 0.01, 3.5), 0);
    c.uniform1f(u.uDark, 1); c.uniform1f(u.uAmb, reduce ? 0 : 1); c.uniform1f(u.uBlue, s.blue);
    c.clearColor(0, 0, 0, 0); c.clear(c.COLOR_BUFFER_BIT); c.drawArrays(c.TRIANGLES, 0, 3);
  }
  panel.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    const pr = panel.getBoundingClientRect(); P.mouse.x = e.clientX - pr.left + PAD; P.mouse.y = e.clientY - pr.top + PAD; P.mouse.on = true;
  });
  panel.addEventListener("pointerleave", () => (P.mouse.on = false));
  panel.addEventListener("pointerdown", (e) => { const pr = panel.getBoundingClientRect(); ripple(e.clientX - pr.left + PAD, e.clientY - pr.top + PAD, 0.6); });

  /* ================= головний цикл ================= */
  let last = performance.now();
  function tick(now) {
    const dt = Math.min((now - last) / 1000, 1 / 30); last = now;
    cardStep(dt); cardDraw();
    if (panelGL) { panelStep(dt, now); panelDraw(); }
    requestAnimationFrame(tick);
  }
  const ro = new ResizeObserver(() => { cardResize(); panelResize(); });
  ro.observe(scene); ro.observe(panel);
  cardResize(); panelResize(); requestAnimationFrame(tick);

  /* ================= 3. Форма: формат, перевірка, оплата ================= */
  const brandOf = (d) => /^3[47]/.test(d) ? { n: "AMEX", g: [4, 6, 5], cvc: 4, t: "deep" }
    : /^(5[1-5]|2[2-7])/.test(d) ? { n: "Mastercard", g: [4, 4, 4, 4], cvc: 3, t: "glass" }
    : /^4/.test(d) ? { n: "VISA", g: [4, 4, 4, 4], cvc: 3, t: "sky" }
    : { n: "", g: [4, 4, 4, 4], cvc: 3, t: "sky" };
  const group = (d, b, fill) => { let i = 0, out = []; for (const n of b.g) { let s = d.slice(i, i + n); if (fill) s = s.padEnd(n, fill); if (s) out.push(s); i += n; } return out.join(" "); };
  const luhn = (d) => { let sum = 0; for (let i = 0; i < d.length; i++) { let n = +d[d.length - 1 - i]; if (i % 2) { n *= 2; if (n > 9) n -= 9; } sum += n; } return d.length > 11 && sum % 10 === 0; };
  const expOk = (v) => { const m = /^(\d{2})\/(\d{2})$/.exec(v); if (!m) return false; const mm = +m[1], yy = 2000 + +m[2], now = new Date(); return mm >= 1 && mm <= 12 && (yy > now.getFullYear() || (yy === now.getFullYear() && mm >= now.getMonth() + 1)); };
  const digits = () => inp.number.value.replace(/\D/g, "");
  const err = (k, msg) => { $("err-" + k).textContent = msg || ""; };

  inp.number.addEventListener("input", () => {
    const b = brandOf(digits()), d = digits().slice(0, b.g.reduce((a, n) => a + n, 0));
    inp.number.value = group(d, b);
    $("pc-number").textContent = d ? group(d, b, "•") : "•••• •••• •••• ••••";
    $("pc-brand").textContent = b.n;
    if (b.n && cs.theme !== b.t) cardSplash(1);
    cs.theme = b.t; card.dataset.theme = b.t; inp.cvc.placeholder = b.cvc === 4 ? "1234" : "123"; err("number");
  });
  inp.name.addEventListener("input", () => { inp.name.value = inp.name.value.slice(0, 26); $("pc-name").textContent = inp.name.value.toUpperCase() || "YOUR NAME"; err("name"); });
  let prevExp = "";
  inp.expiry.addEventListener("input", () => {
    let d = inp.expiry.value.replace(/\D/g, "").slice(0, 4);
    if (d.length === 1 && +d > 1) d = "0" + d;
    const del = inp.expiry.value.length < prevExp.length;
    inp.expiry.value = d.length > 2 || (d.length === 2 && !del) ? d.slice(0, 2) + "/" + d.slice(2) : d;
    prevExp = inp.expiry.value; $("pc-expiry").textContent = inp.expiry.value || "MM/YY"; err("expiry");
  });
  inp.cvc.addEventListener("input", () => { const b = brandOf(digits()); inp.cvc.value = inp.cvc.value.replace(/\D/g, "").slice(0, b.cvc); $("pc-cvc").textContent = inp.cvc.value || "•".repeat(b.cvc); err("cvc"); });
  Object.keys(inp).forEach((k) => {
    inp[k].addEventListener("focus", () => { focusKey = k; cs.flipped = k === "cvc"; if (phase === "edit" && panelGL) flow(90); });
    inp[k].addEventListener("blur", () => { if (k === "cvc") cs.flipped = false; });
  });

  function validate() {
    const b = brandOf(digits()); let first = null;
    const bad = (k, m) => { err(k, m); first = first || k; };
    if (!luhn(digits())) bad("number", "Перевірте номер картки");
    if (inp.name.value.trim().length < 2) bad("name", "Вкажіть ім'я на картці");
    if (!expOk(inp.expiry.value)) bad("expiry", "Невірна дата");
    if (inp.cvc.value.length !== b.cvc) bad("cvc", b.cvc + " цифри");
    return first;
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  function runProgress(to, ms, done) {
    cancelAnimationFrame(prog.raf);
    const from = prog.p, t0 = performance.now();
    const tk = (now) => { const t = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 3); prog.p = from + (to - from) * e; if (t < 1) prog.raf = requestAnimationFrame(tk); else { prog.raf = 0; done && done(); } };
    prog.raf = requestAnimationFrame(tk);
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (phase !== "edit") return;
    $("pay-error").textContent = "";
    const bad = validate();
    if (bad) {
      focusKey = bad; inp[bad].focus(); setTimeout(shake, 60);
      btn.classList.add("shake"); setTimeout(() => btn.classList.remove("shake"), 450);
      return;
    }
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    cs.flipped = false; prog.p = 0; phase = "processing";
    btn.dataset.phase = "processing"; label.textContent = "Обробка…";
    cs.levelT = 0.9; cs.bubbles = true; P.blueT = 1; flow(140);
    runProgress(0.88, 1500);
    const t0 = Date.now();
    try {
      const r = await fetch(location.href, { method: "POST", headers: { "X-CSRFToken": token } });
      const data = await r.json();
      if (!data.ok) throw new Error("fail");
      await sleep(Math.max(0, 1150 - (Date.now() - t0)));
      runProgress(1, 260, () => {
        phase = "success"; btn.dataset.phase = "success"; label.textContent = panelGL ? "✓" : "✓ Оплачено";
        cs.success = true; cs.bubbles = false; flow(90);
        const b = btn.getBoundingClientRect(), pr = panel.getBoundingClientRect();
        ripple(PAD + b.left - pr.left + b.width / 2, PAD + b.top - pr.top + b.height / 2, 1.6);
        cardSplash(1.4);
        setTimeout(() => (location.href = data.redirect), 1400);
      });
    } catch (_) {
      runProgress(0, 400, () => {
        phase = "edit"; btn.dataset.phase = ""; label.textContent = original;
        cs.levelT = 0.42; cs.bubbles = false; P.blueT = 0; flow(90);
        $("pay-error").textContent = "Не вдалося провести оплату. Спробуйте ще раз.";
        setTimeout(shake, 30);
      });
    }
  });
})();
