


















function readCounted(r, onp) { const n = +r.headers.get('content-length'); if (!onp || !n || !r.body || !r.body.getReader) return r.arrayBuffer();
  const rd = r.body.getReader(), out = new Uint8Array(n); let got = 0;
  const step = () => rd.read().then(({done, value}) => { if (done) return got === n ? out.buffer : out.slice(0, got).buffer;
    if (got + value.length > n) throw new Error('more bytes than the size said'); out.set(value, got); got += value.length; onp(got / n); return step(); });
  return step(); }










const GX_VS = `#version 300 es
precision highp float; precision highp int;
layout(location=0) in vec3 a_p; layout(location=1) in vec4 a_c; layout(location=2) in vec4 a_c0; layout(location=3) in vec4 a_c1;
layout(location=4) in vec3 a_t0; layout(location=5) in vec3 a_t1; layout(location=6) in vec3 a_t2; layout(location=7) in vec3 a_t3;
layout(location=8) in vec3 a_t4; layout(location=9) in vec3 a_t5; layout(location=10) in vec3 a_t6; layout(location=11) in vec3 a_t7;
layout(std140) uniform Mat { ivec4 u_s0[16]; ivec4 u_s1[16]; ivec4 u_kon[16]; ivec4 u_creg[4]; ivec4 u_atest; ivec4 u_fog0; vec4 u_fog1; ivec4 u_fogc;
  ivec4 u_ztex; vec4 u_fogr; vec4 u_fogk4[3]; ivec4 u_ind; ivec4 u_iref[4]; ivec4 u_imtx[6]; ivec4 u_isz[4]; ivec4 u_tsz[4]; vec4 u_tscl4[8];
  ivec4 u_misc; vec4 u_vp; vec4 u_zr; };
uniform mat4 m; uniform mat4 r; uniform int gcam; uniform vec2 u_efb;
out vec4 v_col0; out vec4 v_col1; out vec3 v_tc[8]; out vec4 v_c; out float v_ez;
void main() {
  v_col0 = a_c0; v_col1 = a_c1; v_c = a_c;
  v_tc[0] = a_t0; v_tc[1] = a_t1; v_tc[2] = a_t2; v_tc[3] = a_t3; v_tc[4] = a_t4; v_tc[5] = a_t5; v_tc[6] = a_t6; v_tc[7] = a_t7;
  if (gcam != 0) {   /* the game's own view: render_gl.inc gpu_vs, the lines after the transform */
    vec4 c = a_c; float cw = c.w;
    float sx = c.x * u_vp.x + u_vp.z * cw, sy = c.y * u_vp.y + u_vp.w * cw, d = c.z * u_zr.x + u_zr.y * cw;
    gl_Position = vec4(sx / u_efb.x * 2.0 - cw, cw - sy / u_efb.y * 2.0, d * 2.0 - cw, cw);
  } else { vec4 q = r * vec4(a_p, 1.0); gl_Position = m * q; v_ez = q.z; }
  if (gcam != 0) v_ez = 0.0;
}`;
const GX_FS = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
in vec4 v_col0; in vec4 v_col1; in vec3 v_tc[8]; in vec4 v_c; in float v_ez;
layout(std140) uniform Mat { ivec4 u_s0[16]; ivec4 u_s1[16]; ivec4 u_kon[16]; ivec4 u_creg[4]; ivec4 u_atest; ivec4 u_fog0; vec4 u_fog1; ivec4 u_fogc;
  ivec4 u_ztex; vec4 u_fogr; vec4 u_fogk4[3]; ivec4 u_ind; ivec4 u_iref[4]; ivec4 u_imtx[6]; ivec4 u_isz[4]; ivec4 u_tsz[4]; vec4 u_tscl4[8];
  ivec4 u_misc; vec4 u_vp; vec4 u_zr; };
uniform sampler2D u_tex[8]; uniform int gcam; uniform int u_pick; uniform float u_sc;
out vec4 o_col;
vec4 samp(int m, vec2 t) {
  if (m == 0) return texture(u_tex[0], t); if (m == 1) return texture(u_tex[1], t);
  if (m == 2) return texture(u_tex[2], t); if (m == 3) return texture(u_tex[3], t);
  if (m == 4) return texture(u_tex[4], t); if (m == 5) return texture(u_tex[5], t);
  if (m == 6) return texture(u_tex[6], t); return texture(u_tex[7], t);
}
bool cmp(int c, int a, int r) {
  if (c == 0) return false; if (c == 1) return a < r; if (c == 2) return a == r; if (c == 3) return a <= r;
  if (c == 4) return a > r; if (c == 5) return a != r; if (c == 6) return a >= r; return true;
}
int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }
ivec2 isz(int c) { ivec4 v = u_isz[c >> 1]; return (c & 1) != 0 ? v.zw : v.xy; }
vec2 tsz(int m) { ivec4 v = u_tsz[m >> 1]; return vec2((m & 1) != 0 ? v.zw : v.xy); }
vec2 tscl(int st) { vec4 v = u_tscl4[st >> 1]; return (st & 1) != 0 ? v.zw : v.xy; }
float fogk(int i) { vec4 v = u_fogk4[i >> 2]; int k = i & 3; return k == 0 ? v.x : (k == 1 ? v.y : (k == 2 ? v.z : v.w)); }
ivec2 ishift(ivec2 v, int sh) { return sh >= 0 ? (v >> sh) : (v << (-sh)); }
int packc(ivec3 v, int mode) { v &= 255; return mode == 0 ? v.r : (mode == 1 ? (v.g << 8 | v.r) : (v.b << 16 | v.g << 8 | v.r)); }
int combine(int a, int b, int c, int d, int op, ivec3 ca, ivec3 cb) {
  int bias = op & 3, sub = (op >> 2) & 1, cl = (op >> 3) & 1, scale = (op >> 4) & 3;
  a &= 255; b &= 255; c &= 255;
  int r;
  if (bias == 3) {
    bool cm;
    if (scale == 3) cm = sub != 0 ? (a == b) : (a > b);
    else { int pa = packc(ca, scale), pb = packc(cb, scale); cm = sub != 0 ? (pa == pb) : (pa > pb); }
    r = d + (cm ? c : 0);
  } else {
    int cc = c + (c >> 7);
    int lerp = (a * (256 - cc) + b * cc) >> 8;
    r = sub != 0 ? d - lerp : d + lerp;
    r += bias == 1 ? 128 : (bias == 2 ? -128 : 0);
    if (scale == 1) r *= 2; else if (scale == 2) r *= 4; else if (scale == 3) r = r / 2;
  }
  return cl != 0 ? clampi(r, 0, 255) : clampi(r, -1024, 1023);
}
void main() {
  int u_nst = u_misc.x;
  ivec4 lastt = ivec4(255);
  ivec4 R[4]; R[0] = u_creg[0]; R[1] = u_creg[1]; R[2] = u_creg[2]; R[3] = u_creg[3];
  vec2 tcs[8]; for (int i = 0; i < 8; i++) tcs[i] = v_tc[i].z != 1.0 && v_tc[i].z != 0.0 ? v_tc[i].xy / v_tc[i].z : v_tc[i].xy;
  ivec2 fp[8]; ivec3 itx[4]; ivec2 tevc = ivec2(0); int abump = 0;
  for (int i = 0; i < 8; i++) fp[i] = ivec2(0);
  if (u_ind.x != 0) {
    for (int i = 0; i < 8; i++) fp[i] = ivec2(tcs[i] * vec2(isz(i)) * 128.0);
    for (int i = 0; i < 4; i++) {
      itx[i] = ivec3(0);
      if (i >= u_ind.y) continue;
      ivec4 r = u_iref[i];
      ivec2 c = r.y < u_ind.z ? ivec2(fp[r.y].x >> r.z, fp[r.y].y >> r.w) : ivec2(0);
      vec2 cu = ((u_ind.w >> r.x) & 1) != 0 ? vec2(c) / 128.0 : vec2(c >> 7) + 0.5;
      ivec4 t = ivec4(samp(r.x, cu / tsz(r.x)) * 255.0 + 0.5);
      itx[i] = ivec3(t.a, t.b, t.g);
    }
  }
  for (int st = 0; st < 16; st++) {
    if (st >= u_nst) break;
    ivec4 s0 = u_s0[st], s1 = u_s1[st], K = u_kon[st];
    int map = s0.z & 7, coord = (s0.z >> 3) & 7, ten = (s0.z >> 6) & 1, ren = (s0.z >> 7) & 1, ch = (s0.z >> 8) & 1;
    ivec4 tex = ivec4(255), ras = ivec4(0);
    int ic = s1.z;
    vec2 tcoord = tcs[coord] * tscl(st);
    if (u_ind.x != 0) {
      int cc = coord < u_ind.z ? coord : 0;
      int bt = ic & 3, fmt = (ic >> 2) & 3, bs = (ic >> 7) & 3, mid = (ic >> 9) & 15;
      ivec2 tr = ivec2(0);
      if (bt < u_ind.y) {
        ivec3 raw = itx[bt];
        if (bs != 0) abump = raw[bs - 1] & (fmt == 1 ? 0xE0 : (fmt == 2 ? 0xF0 : 0xF8));
        ivec3 crd = raw & (fmt == 0 ? 255 : (fmt == 1 ? 31 : (fmt == 2 ? 15 : 7)));
        int ba = fmt == 0 ? -128 : 1, bias = (ic >> 4) & 7;
        if ((bias & 1) != 0) crd.x += ba; if ((bias & 2) != 0) crd.y += ba; if ((bias & 4) != 0) crd.z += ba;
        if (mid >= 1 && mid <= 3) {
          ivec4 r0 = u_imtx[2 * (mid - 1)], r1 = u_imtx[2 * (mid - 1) + 1];
          tr = ishift(ivec2(r0.x * crd.x + r0.y * crd.y + r0.z * crd.z, r1.x * crd.x + r1.y * crd.y + r1.z * crd.z) >> 3, r0.w);
        } else if (mid >= 5 && mid <= 7) tr = ishift((fp[cc] * crd.xx) >> 8, u_imtx[2 * (mid - 5)].w);
        else if (mid >= 9 && mid <= 11) tr = ishift((fp[cc] * crd.yy) >> 8, u_imtx[2 * (mid - 9)].w);
      } else if (bs != 0) abump = 0;
      int sw = (ic >> 13) & 7, tw = (ic >> 16) & 7;
      ivec2 wc = ivec2(sw == 0 ? fp[cc].x : (sw >= 6 ? 0 : (fp[cc].x & (((256 >> (sw - 1)) << 7) - 1))),
                       tw == 0 ? fp[cc].y : (tw >= 6 ? 0 : (fp[cc].y & (((256 >> (tw - 1)) << 7) - 1))));
      tevc = (((ic >> 20) & 1) != 0 ? tevc : ivec2(0)) + wc + tr;
      tevc = (tevc << 8) >> 8;
      if (ic != 0) tcoord = (((u_ind.w >> map) & 1) != 0 ? vec2(tevc) / 128.0 : vec2(tevc >> 7) + 0.5) / tsz(map);
    }
    if (ten != 0) {
      ivec4 t = ivec4(samp(map, tcoord) * 255.0 + 0.5);
      tex = ivec4(t[s0.w >> 8 & 3], t[s0.w >> 10 & 3], t[s0.w >> 12 & 3], t[s0.w >> 14 & 3]);
      lastt = tex;
    }
    if (ren != 0) {
      ivec4 rc = ivec4(ch == 0 ? v_col0 : v_col1);
      ras = ivec4(rc[s0.w & 3], rc[s0.w >> 2 & 3], rc[s0.w >> 4 & 3], rc[s0.w >> 6 & 3]);
    } else if (s1.w == 5 || s1.w == 6) {
      ivec4 rc = ivec4(0, 0, 0, s1.w == 6 ? (abump | (abump >> 5)) : abump);
      ras = ivec4(rc[s0.w & 3], rc[s0.w >> 2 & 3], rc[s0.w >> 4 & 3], rc[s0.w >> 6 & 3]);
    }
    ivec3 cin[4];
    for (int arg = 0; arg < 4; arg++) {
      int sel = (s0.x >> (4 * arg)) & 15;
      ivec3 v;
      if (sel == 0) v = R[0].rgb; else if (sel == 1) v = ivec3(R[0].a); else if (sel == 2) v = R[1].rgb;
      else if (sel == 3) v = ivec3(R[1].a); else if (sel == 4) v = R[2].rgb; else if (sel == 5) v = ivec3(R[2].a);
      else if (sel == 6) v = R[3].rgb; else if (sel == 7) v = ivec3(R[3].a); else if (sel == 8) v = tex.rgb;
      else if (sel == 9) v = ivec3(tex.a); else if (sel == 10) v = ras.rgb; else if (sel == 11) v = ivec3(ras.a);
      else if (sel == 12) v = ivec3(255); else if (sel == 13) v = ivec3(128); else if (sel == 14) v = K.rgb;
      else v = ivec3(0);
      cin[arg] = v;
    }
    int ain[4];
    for (int arg = 0; arg < 4; arg++) {
      int sel = (s0.y >> (3 * arg)) & 7;
      int v = 0;
      if (sel == 0) v = R[0].a; else if (sel == 1) v = R[1].a; else if (sel == 2) v = R[2].a; else if (sel == 3) v = R[3].a;
      else if (sel == 4) v = tex.a; else if (sel == 5) v = ras.a; else if (sel == 6) v = K.a;
      ain[arg] = v;
    }
    int cd = (s1.x >> 6) & 3, ad = (s1.y >> 6) & 3;
    ivec3 res = ivec3(combine(cin[0].r, cin[1].r, cin[2].r, cin[3].r, s1.x, cin[0], cin[1]),
                      combine(cin[0].g, cin[1].g, cin[2].g, cin[3].g, s1.x, cin[0], cin[1]),
                      combine(cin[0].b, cin[1].b, cin[2].b, cin[3].b, s1.x, cin[0], cin[1]));
    int ares = combine(ain[0], ain[1], ain[2], ain[3], s1.y, cin[0], cin[1]);
    if (cd == 0) R[0].rgb = res; else if (cd == 1) R[1].rgb = res; else if (cd == 2) R[2].rgb = res; else R[3].rgb = res;
    if (ad == 0) R[0].a = ares; else if (ad == 1) R[1].a = ares; else if (ad == 2) R[2].a = ares; else R[3].a = ares;
  }
  ivec4 o = clamp(R[0], ivec4(0), ivec4(255));
  bool t0 = cmp(u_atest.z & 7, o.a, u_atest.x), t1 = cmp((u_atest.z >> 3) & 7, o.a, u_atest.y);
  bool pass = u_atest.w == 0 ? (t0 && t1) : (u_atest.w == 1 ? (t0 || t1) : (u_atest.w == 2 ? (t0 != t1) : (t0 == t1)));
  if (!pass) discard;
  /* the depth the game's fog reads: from its own view, the pixel's depth; turned to another angle, the depth the game's camera
     would give it standing where the viewer stands (its projection's depth row u_zr.zw = P4, P5; u_sc = model units -> game's) */
  float ez = v_ez * u_sc, cwv = -ez, czv = u_zr.z * ez + u_zr.w;
  float zg = cwv > 0.0 ? clamp((czv * u_zr.x + u_zr.y * cwv) / cwv, 0.0, 1.0) : 0.0;
  float zpx = gcam != 0 ? gl_FragCoord.z : zg;
  if (gcam != 0 && v_c.z + v_c.w < 0.0) discard;   /* (the GameCube clips at its near plane: render_gl.inc gl_ClipDistance) */
  if (gcam != 0 && u_ztex.x != 0) {
    int zt = u_ztex.y == 0 ? lastt.a : (u_ztex.y == 1 ? (lastt.a * 256 + lastt.r) : (lastt.r * 65536 + lastt.g * 256 + lastt.b));
    float zi = float(zt + u_ztex.z) + (u_ztex.x == 1 ? zpx * 16777215.0 : 0.0);
    gl_FragDepth = clamp(zi, 0.0, 16777215.0) / 16777215.0;
  } else gl_FragDepth = gl_FragCoord.z;
  if (u_fog0.x != 0) {
    int zs = int(zpx * 16777215.0);
    float ze;
    if (u_fog0.y == 0) { int den = u_fog0.z - (zs >> u_fog0.w); ze = den != 0 ? u_fog1.x * 16777215.0 / float(den) : 0.0; }
    else ze = u_fog1.x * (float(zs) / 16777215.0);
    if (u_fogr.x != 0.0) {
      float efbx = (v_c.x * u_vp.x + u_vp.z * v_c.w) / v_c.w;
      float d = abs(efbx - u_fogr.y) / 32.0;
      if (d >= 10.0) ze *= fogk(10);
      else { int lo = int(d); ze *= mix(fogk(lo), fogk(lo + 1), d - float(lo)); }
    }
    ze = clamp(ze - u_fog1.y, 0.0, 1.0);
    if (u_fog0.x == 4) ze = 1.0 - exp2(-8.0 * ze); else if (u_fog0.x == 5) ze = 1.0 - exp2(-8.0 * ze * ze);
    else if (u_fog0.x == 6) ze = exp2(-8.0 * (1.0 - ze)); else if (u_fog0.x == 7) { ze = 1.0 - ze; ze = exp2(-8.0 * ze * ze); }
    int f = min(int(ze * 256.0), 256);
    o.rgb = (o.rgb * (256 - f) + u_fogc.rgb * f) >> 8;
  }
  o_col = vec4(o) / 255.0;
  if (u_pick > 0) o_col = vec4(float(u_pick & 255) / 255.0, float((u_pick >> 8) & 255) / 255.0, float((u_pick >> 16) & 255) / 255.0, 1.0);   /* (matcheck: which draw made each pixel) */
}`;

const GXU_VEC4 = 93;
function gxMatBlock(M) {
  const ab = new ArrayBuffer(GXU_VEC4 * 16), I = new Int32Array(ab), F = new Float32Array(ab); let v = 0;
  const iv = (a, n) => { for (let k = 0; k < n * 4; k++) I[v * 4 + k] = (a && a[k]) | 0; v += n; };
  const fv = (a, n) => { for (let k = 0; k < n * 4; k++) F[v * 4 + k] = a && a[k] !== undefined ? +a[k] : 0; v += n; };
  iv(M.s0, 16); iv(M.s1, 16); iv(M.kon, 16); iv(M.creg, 4); iv(M.at, 1); iv(M.f0, 1); fv(M.f1, 1); iv(M.fc, 1); iv(M.zt, 1); fv(M.fr, 1);
  fv(M.fk, 3); iv(M.ind, 1); iv(M.iref, 4); iv(M.imtx, 6); iv(M.isz, 4); iv(M.tsz, 4);
  const ts = []; for (let st = 0; st < 16; st++) { ts.push(M.tscl && M.tscl[2 * st] !== undefined ? M.tscl[2 * st] : 1, M.tscl && M.tscl[2 * st + 1] !== undefined ? M.tscl[2 * st + 1] : 1); } fv(ts, 8);
  iv([M.nst, M.dal, 0, 0], 1); fv(M.vp, 1); fv([(M.zr || [])[0], (M.zr || [])[1], (M.pz || [])[0], (M.pz || [])[1]], 1);
  return ab;
}

async function gxExact(gl, G, bin, pic) {
  if (!(typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext) || !G || !bin) return null;
  const sh = (k, src) => { const x = gl.createShader(k); gl.shaderSource(x, src); gl.compileShader(x);
    if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error('gx shader: ' + gl.getShaderInfoLog(x)); return x; };
  const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, GX_VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, GX_FS)); gl.linkProgram(pr);
  if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error('gx program: ' + gl.getProgramInfoLog(pr));
  const apr = gl.createProgram();
  gl.attachShader(apr, sh(gl.VERTEX_SHADER, '#version 300 es\nvoid main() { vec2 p = vec2(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0); gl_Position = vec4(p, 1.0, 1.0); }'));
  gl.attachShader(apr, sh(gl.FRAGMENT_SHADER, '#version 300 es\nprecision mediump float; out vec4 o; void main() { o = vec4(0.0, 0.0, 0.0, 1.0); }')); gl.linkProgram(apr);
  const avao = gl.createVertexArray();
  const U = k => gl.getUniformLocation(pr, k);
  const loc = {m: U('m'), r: U('r'), gcam: U('gcam'), efb: U('u_efb'), pick: U('u_pick'), sc: U('u_sc')};
  gl.uniformBlockBinding(pr, gl.getUniformBlockIndex(pr, 'Mat'), 0);
  gl.useProgram(pr); for (let k = 0; k < 8; k++) gl.uniform1i(U(`u_tex[${k}]`), k);
  const nf = G.nvert * G.stride;
  if (bin.byteLength !== nf * 4 + G.nidx * 4) throw new Error('gx.bin is not the size model.json says');
  const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
  const vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(bin, 0, nf), gl.STATIC_DRAW);
  const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(bin, nf * 4, G.nidx), gl.STATIC_DRAW);
  const S = G.stride * 4, at = (i, n, o) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, S, o * 4); };
  at(0, 3, 0); at(1, 4, 3); at(2, 4, 7); at(3, 4, 11);
  for (let k = 0; k < 8; k++) { if (k < G.nc) at(4 + k, 3, 15 + 3 * k); else { gl.disableVertexAttribArray(4 + k); gl.vertexAttrib3f(4 + k, 0, 0, 0); } }
  gl.bindVertexArray(null);

  const tids = [...new Set(G.mats.flatMap(m => m.maps).filter(t => t))], tex = {};
  await Promise.all(tids.map(async t => { const im = await pic(t); if (!im) return;
    const x = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, x);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, im); gl.generateMipmap(gl.TEXTURE_2D); tex[t] = x; }));
  const samplers = {}, WR = [gl.CLAMP_TO_EDGE, gl.REPEAT, gl.MIRRORED_REPEAT, gl.CLAMP_TO_EDGE];
  const MINF = [gl.NEAREST, gl.NEAREST_MIPMAP_NEAREST, gl.NEAREST_MIPMAP_LINEAR, gl.NEAREST, gl.LINEAR, gl.LINEAR_MIPMAP_NEAREST, gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR];


  const sampler = (md, gcam) => { md >>>= 0; const key = (md & 0xFF) | (gcam ? 256 : 0); if (samplers[key]) return samplers[key]; const s = gl.createSampler();
    gl.samplerParameteri(s, gl.TEXTURE_WRAP_S, WR[md & 3]); gl.samplerParameteri(s, gl.TEXTURE_WRAP_T, WR[(md >> 2) & 3]);
    const mag = (md >> 4) & 1 ? gl.LINEAR : gl.NEAREST;
    gl.samplerParameteri(s, gl.TEXTURE_MAG_FILTER, mag); gl.samplerParameteri(s, gl.TEXTURE_MIN_FILTER, gcam ? mag : MINF[(md >> 5) & 7]);
    return (samplers[key] = s); };
  const ubos = G.mats.map(M => { const u = gl.createBuffer(); gl.bindBuffer(gl.UNIFORM_BUFFER, u); gl.bufferData(gl.UNIFORM_BUFFER, gxMatBlock(M), gl.STATIC_DRAW); return u; });
  gl.bindBuffer(gl.UNIFORM_BUFFER, null);

  const runs = [];
  for (const [mi, first, n, dl] of G.draws) { const L = runs[runs.length - 1];
    if (L && L.mi === mi && L.first + L.n === first && !L.single) L.n += n; else runs.push({mi, first, n, dl, d0: runs.length}); }
  const ZF = [gl.NEVER, gl.LESS, gl.EQUAL, gl.LEQUAL, gl.GREATER, gl.NOTEQUAL, gl.GEQUAL, gl.ALWAYS];
  const BF = (f, dst) => [gl.ZERO, gl.ONE, dst ? gl.SRC_COLOR : gl.DST_COLOR, dst ? gl.ONE_MINUS_SRC_COLOR : gl.ONE_MINUS_DST_COLOR,
                          gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.DST_ALPHA, gl.ONE_MINUS_DST_ALPHA][f & 7];
  const missing = tids.filter(t => !tex[t]).length;
  function draw(P, R, o) {
    o = o || {};
    gl.useProgram(pr); gl.bindVertexArray(vao);
    gl.uniformMatrix4fv(loc.m, false, P); gl.uniformMatrix4fv(loc.r, false, R); gl.uniform1i(loc.gcam, o.gameCam ? 1 : 0);
    gl.uniform2f(loc.efb, (G.efb || [640, 528])[0], (G.efb || [640, 528])[1]); gl.uniform1f(loc.sc, (G.norm && G.norm.sc) || 1);
    gl.frontFace(gl.CW);
    let lastMat = -1;
    runs.forEach((q, k) => {
      const M = G.mats[q.mi];
      if (q.mi !== lastMat) {
        gl.bindBufferBase(gl.UNIFORM_BUFFER, 0, ubos[q.mi]);
        for (let u = 0; u < 8; u++) { const t = M.maps[u]; gl.activeTexture(gl.TEXTURE0 + u); gl.bindTexture(gl.TEXTURE_2D, t && tex[t] ? tex[t] : null); gl.bindSampler(u, t ? sampler(M.mode0[u], !!o.gameCam) : null); }
        if (M.cull && !o.pick) { gl.enable(gl.CULL_FACE); gl.cullFace(M.cull === 1 ? gl.BACK : M.cull === 2 ? gl.FRONT : gl.FRONT_AND_BACK); } else gl.disable(gl.CULL_FACE);
        if (M.zen) { gl.enable(gl.DEPTH_TEST); gl.depthFunc(ZF[M.zfunc & 7]); gl.depthMask(!!M.zwrite); } else { gl.disable(gl.DEPTH_TEST); gl.depthMask(false); }


        gl.enable(gl.BLEND);
        if (o.pick) { gl.disable(gl.BLEND); gl.colorMask(true, true, true, true); }
        else if (M.blend && M.bsub) { gl.blendEquationSeparate(gl.FUNC_REVERSE_SUBTRACT, gl.FUNC_ADD); gl.blendFuncSeparate(gl.ONE, gl.ONE, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); }
        else if (M.blend) { gl.blendEquation(gl.FUNC_ADD); gl.blendFuncSeparate(BF(M.sf, 0), BF(M.df, 1), gl.ONE, gl.ONE_MINUS_SRC_ALPHA); }
        else { gl.blendEquation(gl.FUNC_ADD); gl.blendFuncSeparate(gl.ONE, gl.ZERO, gl.ZERO, gl.ONE); }
        if (!o.pick) { const c = !!M.cupd; gl.colorMask(c, c, c, c); }
        lastMat = q.mi;
      }
      gl.uniform1i(loc.pick, o.pick ? q.mi + 1 : 0);
      gl.drawElements(gl.TRIANGLES, q.n, gl.UNSIGNED_INT, q.first * 4);
    });

    gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.GREATER); gl.depthMask(false);
    gl.colorMask(false, false, false, true); gl.useProgram(apr); gl.bindVertexArray(avao); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindVertexArray(null); gl.frontFace(gl.CCW); gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.blendEquation(gl.FUNC_ADD);
    gl.colorMask(true, true, true, true); gl.depthMask(true); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS);
    for (let u = 0; u < 8; u++) gl.bindSampler(u, null); gl.activeTexture(gl.TEXTURE0);
  }
  return {draw, info: {draws: G.draws.length, calls: runs.length, materials: G.mats.length, textures: tids.length, missing}};
}
function dmView(cv, base, opt) {
  opt = opt || {};


  const GLA = {alpha: true, premultipliedAlpha: false, antialias: !(opt.exactPick || opt.gameCam), preserveDrawingBuffer: !!opt.still};
  const gl = (opt.webgl1 ? null : cv.getContext('webgl2', GLA)) || cv.getContext('webgl', GLA);
  let EX = null, exOn = false, exErr = '';
  if (!gl) { if (opt.onReady) setTimeout(() => opt.onReady(null), 0); return {stop() {}, setAuto() {}, front() {}, snap() { return ''; }}; }
  const tok = opt.token || '';


  const vs = `attribute vec3 p; attribute vec2 t; attribute vec2 t2; attribute vec3 n; uniform mat4 m; uniform mat4 r; uniform vec2 mir; uniform mat4 xi;
    varying vec2 vt; varying vec2 vt2; varying vec3 vp; varying vec3 vn; varying float vy;
    void main() { vec4 w = xi * vec4(p, 1.0); vec3 pp = vec3(w.x, w.y * mir.x + mir.y, w.z); vec4 q = r * vec4(pp, 1.0); gl_Position = m * q; vt = t; vt2 = t2;
                  vec4 wn = xi * vec4(n, 0.0); vp = q.xyz; vn = (r * vec4(wn.x, wn.y * mir.x, wn.z, 0.0)).xyz; vy = pp.y; }`;


  const ID4 = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  const instM = a => new Float32Array([a[0], a[1], a[2], 0, a[3], a[4], a[5], 0, a[6], a[7], a[8], 0, a[9], a[10], a[11], 1]);
  const instPts = s => { if (!s.inst) return s.positions; const P = s.positions, out = [];
    let L = [Infinity, Infinity, Infinity], H = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i + 2 < P.length; i += 3) for (let k = 0; k < 3; k++) { L[k] = Math.min(L[k], P[i + k]); H[k] = Math.max(H[k], P[i + k]); }
    for (const a of s.inst) for (const x of [L[0], H[0]]) for (const y of [L[1], H[1]]) for (const z of [L[2], H[2]])
      out.push(x * a[0] + y * a[3] + z * a[6] + a[9], x * a[1] + y * a[4] + z * a[7] + a[10], x * a[2] + y * a[5] + z * a[8] + a[11]);
    return out; };



  const fs = `precision mediump float; uniform sampler2D s; uniform sampler2D s1; uniform float nl; uniform vec2 op; uniform vec2 bl; uniform vec4 rf; uniform vec4 ro; uniform vec4 dif; uniform float ga; uniform float hl; uniform float u2; uniform vec2 sw0; uniform float nearf;
    uniform float dim; uniform float show; uniform float floorY; uniform float hgt; uniform float gl3; uniform vec3 gL0; uniform vec3 gL1; uniform vec3 gL2; uniform vec3 gC0; uniform vec3 gC1; uniform vec3 gC2; uniform vec3 gA;
    varying vec2 vt; varying vec2 vt2; varying vec3 vp; varying vec3 vn; varying float vy;
    vec4 lay(vec4 p, vec4 t, float o, float b) {
      if (o < 0.5 || o > 5.5 && o < 6.5) return p;
      if (o < 1.5) return vec4(mix(p.rgb, t.rgb, t.a), p.a);
      if (o < 2.5) return vec4(mix(p.rgb, t.rgb, t.rgb), p.a);
      if (o < 3.5) return mix(p, t, b);
      if (o < 4.5) return p * t;
      if (o < 5.5) return t;
      if (o < 7.5) return vec4(p.rgb + t.rgb * t.a, p.a);
      return vec4(p.rgb - t.rgb * t.a, p.a); }
    /* v2.01x1 (Baby Luigi's face wrong with HD only, 02 #654): an HD picture whose size is not a power of two
       cannot repeat or mirror in WebGL 1 - the card stretched its edge; its edges are done here (1 repeat, 2 mirror) */
    float wr1(float u, float m) { return m < 0.5 ? u : m < 1.5 ? fract(u) : 1.0 - abs(mod(u, 2.0) - 1.0); }
    void main() { if (nearf > 0.0 && length(vp) < nearf) discard;   /* (02 #656: in street view what stands right against the camera is left out, like Google's - a tree beside the road filled half the screen) */
      vec4 c = dif; vec2 u0 = vt * rf.xy + ro.xy; if (sw0.x + sw0.y > 0.5) u0 = vec2(wr1(u0.x, sw0.x), wr1(u0.y, sw0.y));
      if (nl > 0.5) c = lay(c, texture2D(s, u0), op.x, bl.x);
      if (nl > 1.5) c = lay(c, texture2D(s1, (u2 > 0.5 ? vt2 : vt) * rf.zw + ro.zw), op.y, bl.y);   /* (v2.01x1 02 #650: a layer with its own picture positions - HP2's shadow maps) */
      if (c.a < 0.1) discard;
      vec3 V = normalize(-vp); vec3 N = length(vn) > 0.001 ? normalize(vn) : V; if (dot(N, V) < 0.0) N = -N;
      if (show < 0.5) { gl_FragColor = vec4(mix(c.rgb * (0.45 + 0.55 * max(dot(N, normalize(vec3(0.4, 0.6, 1.0))), 0.0)), vec3(1.0, 0.82, 0.15), hl), c.a * ga); return; }
      if (gl3 > 0.5) { /* (v2.01z the game's own lights, measured from a frame it drew - plain diffuse, as the hardware lights) */
        vec3 gc = c.rgb * (gA + gC0 * max(dot(N, gL0), 0.0) + gC1 * max(dot(N, gL1), 0.0) + gC2 * max(dot(N, gL2), 0.0));
        gl_FragColor = vec4(mix(gc, vec3(1.0, 0.82, 0.15), hl), c.a * ga * (dim < 0.999 ? dim : 1.0)); return; }
      vec3 L1 = normalize(vec3(-0.55, 0.75, 0.65)), L2 = normalize(vec3(0.8, 0.15, 0.45)), L3 = normalize(vec3(0.15, 0.55, -1.0));
      float amb = mix(0.16, 0.30, N.y * 0.5 + 0.5);
      vec3 dif = vec3(1.0, 0.94, 0.86) * 0.95 * max(dot(N, L1), 0.0) + vec3(0.55, 0.64, 0.80) * 0.38 * max(dot(N, L2), 0.0)
               + vec3(0.85, 0.92, 1.0) * 0.55 * max(dot(N, L3), 0.0);
      float sp = pow(max(dot(N, normalize(L1 + V)), 0.0), 48.0) * 0.38 + pow(max(dot(N, normalize(L2 + V)), 0.0), 24.0) * 0.10;
      float fr = pow(1.0 - max(dot(N, V), 0.0), 3.0) * 0.30;
      vec3 col = c.rgb * (amb + dif) + vec3(1.0, 0.97, 0.92) * sp + vec3(0.75, 0.85, 1.0) * fr;
      float fade = dim < 0.999 ? dim * clamp(1.0 - (floorY - vy) / max(hgt * 0.6, 0.001), 0.0, 1.0) : 1.0;   /* (the reflection fades with depth) */
      gl_FragColor = vec4(mix(col * fade, vec3(1.0, 0.82, 0.15), hl), c.a * ga * (dim < 0.999 ? fade : 1.0)); }`;

  const fvs = `attribute vec2 a; uniform mat4 m; uniform mat4 r; uniform float floorY; uniform float rad; varying vec2 u;
    void main() { u = a; gl_Position = m * (r * vec4(a.x * rad, floorY, a.y * rad, 1.0)); }`;
  const ffs = `precision mediump float; varying vec2 u; uniform float sr; uniform float so;
    void main() { float d = length(u); if (d > 1.0) discard;
      float shadow = smoothstep(sr * 1.15, sr * 0.1, d), ring = smoothstep(0.93, 0.97, d) * smoothstep(1.0, 0.975, d);
      if (so > 0.5) { gl_FragColor = vec4(0.0, 0.0, 0.0, 0.42 * shadow); return; }   /* (v2.01z review 9: a light background - the soft shadow only) */
      vec3 col = mix(vec3(0.20, 0.185, 0.17) * (1.15 - 0.55 * d), vec3(0.02, 0.018, 0.016), shadow * 0.8) + vec3(0.30, 0.285, 0.26) * ring;
      gl_FragColor = vec4(col, max(0.55 * smoothstep(1.0, 0.6, d) + 0.35 * shadow, ring * 0.9)); }`;


  const pvs = `attribute vec3 p; attribute vec3 n; uniform mat4 m; uniform mat4 r; uniform float rad; varying vec3 vp; varying vec3 vn; varying vec2 u;
    void main() { vec4 q = r * vec4(p, 1.0); gl_Position = m * q; vp = q.xyz; vn = (r * vec4(n, 0.0)).xyz; u = p.xz / rad; }`;
  const pfs = `precision mediump float; uniform vec3 col; uniform float gloss; uniform float top; uniform float sr; varying vec3 vp; varying vec3 vn; varying vec2 u;
    void main() { vec3 V = normalize(-vp), N = normalize(vn); if (dot(N, V) < 0.0) N = -N;
      vec3 L1 = normalize(vec3(-0.55, 0.75, 0.65)), L2 = normalize(vec3(0.8, 0.15, 0.45)), L3 = normalize(vec3(0.15, 0.55, -1.0));
      vec3 c = col; float d = length(u);
      if (top > 0.5) { c = mix(c, vec3(0.012, 0.011, 0.01), smoothstep(sr * 1.15, sr * 0.1, d) * 0.85);
                       c = mix(c, vec3(0.80, 0.62, 0.28), smoothstep(0.90, 0.94, d)); }
      float amb = mix(0.18, 0.32, N.y * 0.5 + 0.5);
      vec3 dif = vec3(1.0, 0.94, 0.86) * 0.9 * max(dot(N, L1), 0.0) + vec3(0.55, 0.64, 0.80) * 0.35 * max(dot(N, L2), 0.0)
               + vec3(0.85, 0.92, 1.0) * 0.45 * max(dot(N, L3), 0.0);
      float sp = pow(max(dot(N, normalize(L1 + V)), 0.0), 18.0 + 60.0 * gloss) * (0.25 + 0.9 * gloss) + pow(max(dot(N, normalize(L2 + V)), 0.0), 20.0) * 0.12 * gloss;
      vec3 tint = mix(vec3(1.0), col * 1.3, gloss);   /* (gold reflects gold) */
      gl_FragColor = vec4(c * (amb + dif) + tint * sp, 1.0); }`;
  const sh = (k, src) => { const x = gl.createShader(k); gl.shaderSource(x, src); gl.compileShader(x); return x; };
  const prog = (a, b) => { const x = gl.createProgram(); gl.attachShader(x, sh(gl.VERTEX_SHADER, a)); gl.attachShader(x, sh(gl.FRAGMENT_SHADER, b)); gl.linkProgram(x); return x; };
  const pr = prog(vs, fs), fpr = prog(fvs, ffs), ppr = opt.trophy && !opt.still ? prog(pvs, pfs) : null; gl.useProgram(pr);
  const U = (x, k) => gl.getUniformLocation(x, k);
  gl.uniform1i(U(pr, 's'), 0); gl.uniform1i(U(pr, 's1'), 1);
  const loc = {xi: U(pr, 'xi'), hl: U(pr, 'hl'), dif: U(pr, 'dif'), nl: U(pr, 'nl'), op: U(pr, 'op'), bl: U(pr, 'bl'), rf: U(pr, 'rf'), ro: U(pr, 'ro'), ga: U(pr, 'ga'), u2: U(pr, 'u2'), sw0: U(pr, 'sw0'), nearf: U(pr, 'nearf'), p: gl.getAttribLocation(pr, 'p'), t: gl.getAttribLocation(pr, 't'), t2: gl.getAttribLocation(pr, 't2'), n: gl.getAttribLocation(pr, 'n'),
               m: U(pr, 'm'), r: U(pr, 'r'), mir: U(pr, 'mir'), dim: U(pr, 'dim'), show: U(pr, 'show'), fy: U(pr, 'floorY'), hgt: U(pr, 'hgt'),
               gl3: U(pr, 'gl3'), gL: [0, 1, 2].map(k => U(pr, 'gL' + k)), gC: [0, 1, 2].map(k => U(pr, 'gC' + k)), gA: U(pr, 'gA')};

  const gltOk = o => o && Array.isArray(o.lights) && o.lights.length ? o : null;
  let GLT = gltOk(opt.gameLight);
  const floc = {a: gl.getAttribLocation(fpr, 'a'), m: U(fpr, 'm'), r: U(fpr, 'r'), fy: U(fpr, 'floorY'), rad: U(fpr, 'rad'), sr: U(fpr, 'sr'), so: U(fpr, 'so')};
  let shadowOnly = opt.floor === false;
  let noFloor = opt.shadow === 'none';
  const ploc = ppr && {p: gl.getAttribLocation(ppr, 'p'), n: gl.getAttribLocation(ppr, 'n'), m: U(ppr, 'm'), r: U(ppr, 'r'), rad: U(ppr, 'rad'),
                       col: U(ppr, 'col'), gl: U(ppr, 'gloss'), top: U(ppr, 'top'), sr: U(ppr, 'sr')};
  const showcase = !opt.plain, stage = showcase && !opt.still && !ppr;
  let stand = null;
  let gameStand = false;
  let box = {y0: 0, y1: 0, rr: 0}, fbuf = null;
  let parts = [], raf = 0, stopped = false, SWAPS = [], shotWant = [], NHID = -1;
  const buf = a => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.STATIC_DRAW); return b; };




  const p2 = n => (n & (n - 1)) === 0;
  const pot = im => { const w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
    if (p2(w) && p2(h)) return im;
    const c = document.createElement('canvas'); c.width = 1 << Math.ceil(Math.log2(w)); c.height = 1 << Math.ceil(Math.log2(h));
    const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(im, 0, 0, c.width, c.height); return c; };


  const WRAP = [gl.CLAMP_TO_EDGE, gl.REPEAT, gl.MIRRORED_REPEAT], TX = new Map();
  const ANI = gl.getExtension('EXT_texture_filter_anisotropic') || gl.getExtension('WEBKIT_EXT_texture_filter_anisotropic');
  const cover = (d, k) => { let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] * k >= 128; return n / (d.length / 4); };
  const mipUpload = src => {
    let w = src.naturalWidth || src.width, h = src.naturalHeight || src.height, c = document.createElement('canvas'); c.width = w; c.height = h;
    let x = c.getContext('2d', {willReadFrequently: true}); x.drawImage(src, 0, 0); let d = x.getImageData(0, 0, w, h);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, d);
    let cut = false; for (let i = 3; i < d.data.length; i += 4) if (d.data[i] < 250) { cut = true; break; }
    const c0 = cut ? cover(d.data, 1) : 0, c0c = c;
    for (let lv = 1; w > 1 || h > 1; lv++) {
      const nw = Math.max(1, w >> 1), nh = Math.max(1, h >> 1), c2 = document.createElement('canvas'); c2.width = nw; c2.height = nh;
      const x2 = c2.getContext('2d', {willReadFrequently: true}); x2.imageSmoothingQuality = 'high'; x2.drawImage(c0c, 0, 0, nw, nh);
      const e = x2.getImageData(0, 0, nw, nh);
      if (cut && c0 > 0) { let lo = 0.5, hi = 8; for (let k = 0; k < 10; k++) { const m = (lo + hi) / 2; if (cover(e.data, m) < c0) lo = m; else hi = m; }
        const kk = Math.min(hi, 2.5); for (let i = 3; i < e.data.length; i += 4) e.data[i] = Math.min(255, e.data[i] * kk); x2.putImageData(e, 0, 0); }
      gl.texImage2D(gl.TEXTURE_2D, lv, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, e); w = nw; h = nh;
    } };
  const texOf = (id, w, b) => { const k = (b || '') + id + ':' + (w || [1, 1]).join(); if (!TX.has(k)) TX.set(k, texOf1(id, w || [1, 1], b || base)); return TX.get(k); };
  const texOf1 = (id, w, b) => new Promise(res => {
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([200, 200, 210, 255]));
    if (!id) return res(t);
    const im = new Image(); im.onload = () => { gl.bindTexture(gl.TEXTURE_2D, t);



      mipUpload(pot(im)); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); if (ANI) gl.texParameterf(gl.TEXTURE_2D, ANI.TEXTURE_MAX_ANISOTROPY_EXT, 4); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, WRAP[w[0]] || gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, WRAP[w[1]] || gl.REPEAT); res(t); };
    im.onerror = () => res(t); im.src = `${b}/tex_${id}.png${tok}`;
  });
  const S3 = gl.getExtension('WEBGL_compressed_texture_s3tc'), BP = gl.getExtension('EXT_texture_compression_bptc');
  const CODEC = {1: S3 && S3.COMPRESSED_RGB_S3TC_DXT1_EXT, 4: S3 && S3.COMPRESSED_RGBA_S3TC_DXT1_EXT, 2: S3 && S3.COMPRESSED_RGBA_S3TC_DXT3_EXT,
                 3: S3 && S3.COMPRESSED_RGBA_S3TC_DXT5_EXT, 7: BP && BP.COMPRESSED_RGBA_BPTC_UNORM_EXT};
  let shown = 0;
  const hm = ['ai', 'pack', 'mine', 'gfill', 'gpack', 'gai', 'gtry'].includes(opt.hdMode) ? opt.hdMode : '';


  let hstamp = '';
  const hdOf = id => cget(`${base}/hd_${id}${hm ? '_' + hm : ''}.bin${tok}${hstamp ? (tok ? '&' : '?') + 's=' + hstamp : ''}`, 'bin').catch(() => null).then(b => {
    if (!b || b.byteLength < 16) return null;
    const v = new DataView(b), f = CODEC[v.getUint32(4, true)], w = v.getUint32(8, true), h = v.getUint32(12, true);
    const raw = v.getUint32(4, true) === 0 && b.byteLength === 16 + w * h * 4;
    if (!f && !raw) return null;
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    if (raw) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(b, 16));
    else gl.compressedTexImage2D(gl.TEXTURE_2D, 0, f, w, h, 0, new Uint8Array(b, 16));
    if (gl.getError()) { gl.deleteTexture(t); return null; }
    const wr = p2(w) && p2(h) ? gl.REPEAT : gl.CLAMP_TO_EDGE;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wr);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wr); shown++; t._p2 = p2(w) && p2(h); return t;
  }).catch(() => null);



  let hlSet = new Set(), hlOn = false, hlT = 0;
  const loadp = f => { try { if (opt.onProgress) opt.onProgress(f); } catch (e) {} };
  loadp(-1);


  const DC = globalThis.__dmCache || (globalThis.__dmCache = new Map());


  const cget = (u, kind, onp) => { if (DC.has(u)) { const v = DC.get(u); DC.delete(u); DC.set(u, v); return v; }
    const p = fetch(u).then(r => { if (!r.ok) throw new Error(r.status); return kind === 'json' ? r.text() : readCounted(r, onp); });
    DC.set(u, p); p.catch(() => DC.delete(u)); while (DC.size > 400) DC.delete(DC.keys().next().value); return p; };







  Promise.all([cget(`${base}/model.json${tok}`, 'json').then(t => JSON.parse(t)),
               fetch(`${base}/hd.json${tok}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : null).catch(() => null)]).then(async ([m, hj]) => {
    loadp(0.02);
    if (hj && typeof hj === 'object') for (const k of ['hd', 'hdm', 'hds']) if (hj[k] && typeof hj[k] === 'object') m[k] = hj[k];
    hstamp = m.hds && typeof m.hds[hm] === 'string' && /^[0-9a-f]{1,40}$/.test(m.hds[hm]) ? m.hds[hm] : '';
    if (hstamp) { const mine = new RegExp('/hd_[0-9a-f]+' + (hm ? '_' + hm : '') + '\\.bin(?:[?&]|$)');
      for (const u of [...DC.keys()]) if (u.startsWith(base + '/hd_') && mine.test(u) && !u.endsWith('s=' + hstamp)) DC.delete(u); }


    if (m.bin) {
      const ab = (await cget(`${base}/model.bin${tok}`, 'bin', f => loadp(0.02 + 0.43 * f))).slice(0);
      if (ab.byteLength !== m.bin) throw new Error('model.bin is not the size model.json says');
      for (const s of m.surfaces) for (const [k, [t, o, n]] of Object.entries(s.bin || {}))
        s[k] = t === 'f' ? new Float32Array(ab, o, n) : t === 'u' ? new Uint16Array(ab, o, n) : t === 'b' ? new Uint8Array(ab, o, n)
          : t === 'n' ? Float32Array.from(new Int8Array(ab, o, n), v => v / 127) : Float32Array.from(new Uint8Array(ab, o, n), v => v / 255);
    }



    if (opt.flip) for (const s of m.surfaces) for (const A of [s.positions, s.normals]) if (A) for (let i = 0; i + 2 < A.length; i += 3) { A[i + 1] = -A[i + 1]; A[i + 2] = -A[i + 2]; }
    mroads = Array.isArray(m.roads) && m.roads.length ? m.roads : null;
    morigin = Array.isArray(m.origin) && m.origin.length === 3 && m.origin.every(Number.isFinite) ? m.origin : null;
    if (m.stale && opt.onStale) try { opt.onStale(); } catch (e) {}
    const hd = new Set((hm && m.hdm ? m.hdm[hm] : m.hd) || []), hdt = {}, nsf = Math.max(1, m.surfaces.length); let ksf = 0;
    loadp(0.45);
    if (opt.hd) { const ids = [...hd]; let at = 0;
      await Promise.all(Array.from({length: Math.min(6, ids.length)}, async () => { while (at < ids.length) { const id = ids[at++]; hdt[id] = await hdOf(id); } })); }
    SWAPS = Array.isArray(m.swaps) ? m.swaps : []; NHID = typeof m.nhid === 'number' ? m.nhid : typeof m.lod === 'number' ? m.lod : -1;
    if (opt.onInfo) opt.onInfo({hd: hd.size, shown, modes: Object.keys(m.hdm || {}).filter(k => (m.hdm[k] || []).length), any: (m.hd || []).length});
    fgrid = null;
    AMB = Array.isArray(m.ambience) ? m.ambience.filter(a => a && typeof a.k === 'string') : [];
    MUS = m.music && typeof m.music.file === 'string' && Number.isFinite(m.music.offset) ? m.music : null;
    ISLVL = !!(m.level || m.surfaces.some(s => s.inst));
    zmin = m.level || m.surfaces.some(s => s.inst) ? 0.01 : 0.02; cv.dataset.zmin = zmin;
    NEARB = +m.near > 0 ? +m.near * 1.001 : 0; REACH = +m.reach > 0 ? +m.reach : 0;
    let y0 = Infinity, y1 = -Infinity, rr = 0;
    for (const s of m.surfaces) { const P = instPts(s); for (let i = 0; i + 2 < P.length; i += 3) {
      if (isFar(P[i], P[i + 1], P[i + 2])) continue;
      const y = P[i + 1]; if (y < y0) y0 = y; if (y > y1) y1 = y; rr = Math.max(rr, Math.hypot(P[i], P[i + 2])); } }
    let fr = 0;
    if (isFinite(y0)) { const yf = y0 + (y1 - y0) * 0.15;
      for (const s of m.surfaces) { const P = instPts(s); for (let i = 0; i + 2 < P.length; i += 3) if (P[i + 1] <= yf && !isFar(P[i], P[i + 1], P[i + 2])) fr = Math.max(fr, Math.hypot(P[i], P[i + 2])); } }
    if (isFinite(y0)) box = {y0, y1, rr, fr};
    if (ppr) stand = trophyStand(box, Math.max(box.y1 - box.y0, 1e-3));
    if (stage) { const a = [0, 0]; for (let k = 0; k <= 48; k++) { const t = k / 48 * Math.PI * 2; a.push(Math.cos(t), Math.sin(t)); } fbuf = buf(a); }
    for (const s of m.surfaces) {
      const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(s.indices), gl.STATIC_DRAW);
      const L = (s.layers || []).slice(0, 2), l0 = L[0] || {op: 5, b: 1, r: [1, 1]}, l1 = L[1] || {op: 0, b: 1, r: [1, 1]};
      const none = Array.isArray(s.layers) && !s.layers.length;
      const q = {tids: [s.texture].concat((s.layers || []).map(l => l.t)).filter(t => t !== undefined && t !== null),
                 p: buf(s.positions), t: buf(s.uvs), t2: s.uvs2 && s.uvs2.length && l1.u === 2 ? buf(s.uvs2) : null, n: buf(s.normals), i: ib, k: s.indices.length,
                 tex: (l0.t === undefined || l0.t === s.texture) && hdt[s.texture] || await texOf(l0.t !== undefined ? l0.t : s.texture, l0.w || s.wrap),
                 hw: (l0.t === undefined || l0.t === s.texture) && hdt[s.texture] ? (l0.w || s.wrap || [1, 1]) : null, wr: l0.w || s.wrap || [1, 1],
                 glass: s.see === 'add' ? 2 : s.see === 'trans' ? 1 : s.see === 'xlu' ? 3 : s.see === 'mul' ? 5 : 0,
                 tex1: L[1] ? await texOf(l1.t, l1.w) : null, nl: none ? 0 : L[1] ? 2 : 1, dif: L[0] || none ? (s.dif || [1, 1, 1, 1]) : [1, 1, 1, 1], op: [l0.op, l1.op], bl: [l0.b, l1.b], rf: [...l0.r, ...l1.r], ro: [...(l0.o || [0, 0]), ...(l1.o || [0, 0])]};
      if (Array.isArray(s.scroll) && s.scroll.length === 2) q.scroll = s.scroll;
      if (s.frames && s.frames.cells > 1 && s.frames.cols > 0) q.frames = s.frames;
      if (s.spin && isFinite(s.spin.tps) && Array.isArray(s.spin.axis) && Array.isArray(s.spin.pivot)) q.spin = s.spin;
      q.dobj = s.dobj === undefined ? -1 : s.dobj; q.hid0 = !!s.hid;
      if (q.hid0 && !opt.allParts) q.off = true;

      if (s.paint) { q.paint = true; if (opt.paint) q.dif = opt.paint; }
      if (s.sj && s.sw) Object.assign(q, {rp: new Float32Array(s.positions), rn: new Float32Array(s.normals), sj: s.sj, sw: s.sw,
                                          cp: new Float32Array(s.positions.length), cn: new Float32Array(s.normals.length)});
      if (s.inst) q.inst = s.inst.map(instM);
      q.pos = s.positions; q.idx = s.indices;
      { const P = instPts(s), L = [Infinity, Infinity, Infinity], H = [-Infinity, -Infinity, -Infinity];
        for (let i = 0; i + 2 < P.length; i += 3) for (let k = 0; k < 3; k++) { L[k] = Math.min(L[k], P[i + k]); H[k] = Math.max(H[k], P[i + k]); } if (isFinite(L[0])) q.bb = [L, H]; }
      parts.push(q); loadp(0.45 + 0.55 * (++ksf / nsf));
    }




    if (stand && opt.gameStand) try {
      await cget(`${opt.gameStand}/model.json${tok}`, 'json');
      const g = JSON.parse(await cget(`${opt.gameStand}/flat.json${tok}`, 'json'));
      let gy1 = -Infinity, gr = 0; for (const s of g.surfaces) for (let i = 0; i + 2 < s.positions.length; i += 3) { gy1 = Math.max(gy1, s.positions[i + 1]); gr = Math.max(gr, Math.hypot(s.positions[i], s.positions[i + 2])); }
      const k = stand.R / (gr || 1), lift = (box.y1 - box.y0) * 0.002;
      for (const s of g.surfaces) {
        const P = s.positions.map((v, i) => i % 3 === 1 ? (v - gy1) * k + box.y0 + lift : v * k);
        const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(s.indices), gl.STATIC_DRAW);
        parts.push({tids: [], p: buf(P), t: buf(s.uvs && s.uvs.length ? s.uvs : new Array(P.length / 3 * 2).fill(0)), t2: null, n: buf(s.normals && s.normals.length ? s.normals : P.map((_, i) => i % 3 === 1 ? 1 : 0)), i: ib, k: s.indices.length,
          tex: await texOf(s.texture, s.wrap, opt.gameStand), hw: null, wr: s.wrap || [1, 1], glass: 0, tex1: null, nl: 1, dif: s.dif || [1, 1, 1, 1], op: [5, 0], bl: [1, 1], rf: [1, 1, 1, 1], ro: [0, 0, 0, 0], gstand: true, pos: P, idx: s.indices});
      }
      gameStand = true;
    } catch (e) {   }


    if (m.gx && opt.exact !== false) try {
      const gb = await cget(`${base}/gx.bin${tok}`, 'bin');
      EX = await gxExact(gl, m.gx, gb, t => fetch(`${base}/tex_${t}.png${tok}`).then(r => r.ok ? r.blob() : null)
        .then(b => b ? createImageBitmap(b, {premultiplyAlpha: 'none', colorSpaceConversion: 'none'}) : null).catch(() => null));
      exOn = !!EX; gl.useProgram(pr);
      if (!EX) exErr = 'this browser has no WebGL 2';
    } catch (e) { EX = null; exOn = false; exErr = String(e && e.message || e); gl.useProgram(pr); }
    if (opt.onExact) try { opt.onExact(EX ? Object.assign({on: exOn}, EX.info) : (m.gx ? {on: false, error: exErr} : null)); } catch (e) {}
    loadp(1);
    if (!stopped) raf = requestAnimationFrame(draw);
  }).catch(() => { loadp(1); if (opt.onReady) opt.onReady(null); });


  function trophyStand(b, hgt) {
    const R = Math.min(Math.max(b.fr * 1.5, hgt * 0.38, 0.2), Math.max(b.rr, 0.2) * 1.1), h1 = Math.max(hgt * 0.06, R * 0.10), h2 = h1 * 1.5, y0 = b.y0, S = 64;
    const side = (r, yb, yt) => { const p = [], n = [];
      for (let i = 0; i < S; i++) { const a0 = i / S * Math.PI * 2, a1 = (i + 1) / S * Math.PI * 2, c0 = Math.cos(a0), s0 = Math.sin(a0), c1 = Math.cos(a1), s1 = Math.sin(a1);
        p.push(r * c0, yb, r * s0, r * c1, yb, r * s1, r * c1, yt, r * s1, r * c0, yb, r * s0, r * c1, yt, r * s1, r * c0, yt, r * s0);
        n.push(c0, 0, s0, c1, 0, s1, c1, 0, s1, c0, 0, s0, c1, 0, s1, c0, 0, s0); }
      return [p, n]; };
    const disc = (r, y, ny) => { const p = [], n = [];
      for (let i = 0; i < S; i++) { const a0 = i / S * Math.PI * 2, a1 = (i + 1) / S * Math.PI * 2;
        p.push(0, y, 0, r * Math.cos(a0), y, r * Math.sin(a0), r * Math.cos(a1), y, r * Math.sin(a1)); n.push(0, ny, 0, 0, ny, 0, 0, ny, 0); }
      return [p, n]; };
    const GOLD = [0.62, 0.47, 0.20], DARK = [0.075, 0.07, 0.068], lip = h2 * 0.22;
    const one = ([p, n], col, g, top) => ({p: buf(p), n: buf(n), k: p.length / 3, col, gl: g, top: top ? 1 : 0});
    return {R, lift: (h1 + h2) * 0.5 + hgt * 0.06, parts: [one(disc(R, y0, 1), DARK, 0.55, true), one(side(R, y0 - h1, y0), GOLD, 1, false),
      one(disc(R * 1.14, y0 - h1, 1), GOLD, 1, false), one(side(R * 1.14, y0 - h1 - lip, y0 - h1), GOLD, 1, false),
      one(side(R * 1.14, y0 - h1 - h2, y0 - h1 - lip), DARK, 0.35, false), one(disc(R * 1.14, y0 - h1 - h2, -1), DARK, 0.1, false)]};
  }



  let mv = null, mvOn = true, mvF = -1, mvA = 0, mvSeq = 0, mvRate = 1, folMv = null;







  const mvKeep = new Map(), MV_STEP = 0.05;
  let mvB = null;
  function blend(f0, f1, a) {
    const J = mv.joints, M = mv.m, n = J * 12, o0 = f0 * n, o1 = f1 * n;
    if (!mvB || mvB.length !== n) mvB = new Float32Array(n);
    for (let k = 0; k < n; k++) mvB[k] = M[o0 + k] * (1 - a) + M[o1 + k] * a;
    return mvB;
  }
  function pose(fr, a) {
    const J = mv.joints, M = a > 0.001 ? blend(fr, (fr + 1) % mv.frames, a) : mv.m, o0 = a > 0.001 ? 0 : fr * J * 12;
    for (const q of parts) { if (!q.rp) continue;
      const P = q.rp, N = q.rn, cp = q.cp, cn = q.cn, sj = q.sj, sw = q.sw;
      for (let v = 0, n = P.length / 3; v < n; v++) {
        const x = P[v * 3], y = P[v * 3 + 1], z = P[v * 3 + 2], nx = N[v * 3], ny = N[v * 3 + 1], nz = N[v * 3 + 2];
        let px = 0, py = 0, pz = 0, qx = 0, qy = 0, qz = 0;
        for (let k = 0; k < 4; k++) { const w = sw[v * 4 + k]; if (!w) continue; const o = o0 + sj[v * 4 + k] * 12;
          px += w * (M[o] * x + M[o + 1] * y + M[o + 2] * z + M[o + 3]); py += w * (M[o + 4] * x + M[o + 5] * y + M[o + 6] * z + M[o + 7]);
          pz += w * (M[o + 8] * x + M[o + 9] * y + M[o + 10] * z + M[o + 11]);
          qx += w * (M[o] * nx + M[o + 1] * ny + M[o + 2] * nz); qy += w * (M[o + 4] * nx + M[o + 5] * ny + M[o + 6] * nz); qz += w * (M[o + 8] * nx + M[o + 9] * ny + M[o + 10] * nz); }
        cp[v * 3] = px; cp[v * 3 + 1] = py; cp[v * 3 + 2] = pz; cn[v * 3] = qx; cn[v * 3 + 1] = qy; cn[v * 3 + 2] = qz; }
      gl.bindBuffer(gl.ARRAY_BUFFER, q.p); gl.bufferData(gl.ARRAY_BUFFER, cp, gl.DYNAMIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, q.n); gl.bufferData(gl.ARRAY_BUFFER, cn, gl.DYNAMIC_DRAW); }
  }
  function rest() { for (const q of parts) if (q.rp) { gl.bindBuffer(gl.ARRAY_BUFFER, q.p); gl.bufferData(gl.ARRAY_BUFFER, q.rp, gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, q.n); gl.bufferData(gl.ARRAY_BUFFER, q.rn, gl.DYNAMIC_DRAW); } }
  let t0 = performance.now(), auto = !opt.still, yaw = opt.yaw ?? 0, tilt = opt.tilt ?? 0.4, dist = 2.2, ped = 0, side = 0, ready = false, last = t0, zmin = 0.1;

  let drag = null, panOn = false, panEnd = () => {}, fineK = 1, lastDragMoved = false;
  if (opt.interactive) {
    cv.style.touchAction = 'none';




    const PAN_MAX = 0.6;
    cv.addEventListener('mousedown', e => { if (e.button === 1) e.preventDefault(); });
    cv.addEventListener('auxclick', e => { if (e.button === 1) e.preventDefault(); });




    panEnd = () => { panOn = false; drag = null; cv.classList.remove('drag', 'pan'); };
    const panFollow = e => { if (panOn && drag && drag.pan) { const k = fineK * 2 * dist * Math.tan(0.4) / Math.max(1, cv.clientHeight);
      side = Math.max(-PAN_MAX, Math.min(PAN_MAX, drag.pan.side - (e.clientX - drag.x) * k)); ped = Math.max(-PAN_MAX, Math.min(PAN_MAX, drag.pan.ped + (e.clientY - drag.y) * k));
      if (opt.onPan) opt.onPan(side, ped); } };
    addEventListener('pointermove', e => { if (panOn && !cv.hasPointerCapture(e.pointerId)) panFollow(e); }, {passive: true});
    cv.addEventListener('pointerdown', e => { if (panOn) { e.preventDefault(); panEnd(); return; }
      drag = {x: e.clientX, y: e.clientY, yaw, tilt, sy: st && st.yaw, sp: st && st.pitch, moved: false, pan: e.button === 1 && !st ? {side, ped} : null}; cv.setPointerCapture(e.pointerId); cv.classList.add(drag.pan ? 'pan' : 'drag'); });
    cv.addEventListener('pointermove', e => { if (!drag) return;
      if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 4) drag.moved = true;
      if (drag.pan) { const k = fineK * 2 * dist * Math.tan(0.4) / Math.max(1, cv.clientHeight);
        side = Math.max(-PAN_MAX, Math.min(PAN_MAX, drag.pan.side - (e.clientX - drag.x) * k));
        ped = Math.max(-PAN_MAX, Math.min(PAN_MAX, drag.pan.ped + (e.clientY - drag.y) * k));
        if (opt.onPan) opt.onPan(side, ped); return; }
      if (st) { st.yaw = drag.sy - (e.clientX - drag.x) * 0.005 * fineK * st.fov; st.pitch = Math.max(-0.9, Math.min(0.9, drag.sp - (e.clientY - drag.y) * 0.005 * fineK * st.fov)); if (opt.onStreet) opt.onStreet(api.streetAt()); return; }
      if (auto && Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 3) { auto = false; if (opt.onAuto) opt.onAuto(false); }
      yaw = drag.yaw + (e.clientX - drag.x) * 0.01 * fineK; tilt = Math.max(-1.4, Math.min(1.4, drag.tilt + (e.clientY - drag.y) * 0.01 * fineK)); });
    const up = () => { if (drag && drag.pan && !drag.moved && !panOn) { panOn = true; return; }
      if (st && drag && !drag.moved && !drag.pan) sGo(false); if (st && drag) lastDragMoved = drag.moved; if (!panOn) { drag = null; cv.classList.remove('drag', 'pan'); } };
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    cv.addEventListener('dblclick', e => { if (!st || !st.free) return; const r = cv.getBoundingClientRect(); e.preventDefault();
      if (glideTo(rayHit(e.clientX - r.left, e.clientY - r.top)) && opt.onStreet) opt.onStreet(api.streetAt()); });



    cv.addEventListener('wheel', e => { if (!st) return; e.preventDefault(); e.stopPropagation();
      if (st.free && !e.ctrlKey) { const R = Math.max(box.rr, 1e-3), s = (e.deltaY > 0 ? -1 : 1) * R * 0.03 * fineK * (e.shiftKey ? 3 : 1), P = st.free;
        const dx = Math.sin(st.yaw) * Math.sign(s), dz = -Math.cos(st.yaw) * Math.sign(s), pad = (st.weye || st.eye0 || R * 0.02) * 0.35;
        if (st.solid && rayCast([P[0], st.walk ? P[1] - st.weye * 0.45 : P[1], P[2]], [dx, 0, dz]) < Math.abs(s) + pad) return;
        P[0] += Math.sin(st.yaw) * s; P[2] += -Math.cos(st.yaw) * s; if (st.walk) walkSettle(); st.glide = null; return; }
      st.fov = Math.max(0.25, Math.min(1.8, st.fov * (1 + (e.deltaY > 0 ? 0.08 : -0.07) * fineK))); }, {passive: false});
    if (opt.wheel !== false) cv.addEventListener('wheel', e => { if (st) return; e.preventDefault(); dist = Math.max(zmin, Math.min(6, dist * (1 + (e.deltaY > 0 ? 0.08 : -0.07) * fineK))); if (opt.onZoom) opt.onZoom(dist); }, {passive: false});
  }

  function persp(a) { const f = 1 / Math.tan(st ? st.fov / 2 : 0.4), n = st ? 0.00015 : Math.min(0.1, dist * 0.05), fr = Math.max(st ? 3 : 10, REACH * 2.5);



    const sh = st ? f * Math.tan(st.pitch) : 0;
    return [f / a, 0, 0, 0, 0, f, 0, 0, 0, sh, (fr + n) / (n - fr), -1, 0, 0, 2 * fr * n / (n - fr), 0]; }
  function rot(y, x) { const cy = Math.cos(y), sy = Math.sin(y), cx = Math.cos(x), sx = Math.sin(x);
    return [cy, sx * sy, -cx * sy, 0, 0, cx, sx, 0, sy, -sx * cy, cx * cy, 0, -side, (stand ? stand.lift : 0) - ped * cx, -dist - ped * sx, 1]; }






  let st = null, roads = null, sgo = null, mroads = null, morigin = null;
  const V3 = {sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], len: a => Math.hypot(a[0], a[1], a[2])};
  function sPoint() { if (st.free) return st.free; const R = roads[st.e], i = Math.max(0, Math.min(R.length - 1, st.i)), a = R[Math.floor(i)], b = R[Math.min(R.length - 1, Math.floor(i) + 1)], f = i - Math.floor(i);
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]; }
  function sAlong(e, i, d) { const R = roads[e], j = Math.max(0, Math.min(R.length - 1, Math.round(i) + d)), k = Math.max(0, Math.min(R.length - 1, Math.round(i)));
    if (j !== k) return V3.sub(R[j], R[k]);
    const k2 = Math.max(0, Math.min(R.length - 1, k - d));
    return k2 === k ? null : V3.sub(R[k], R[k2]); }
  function sFace() { return [Math.sin(st.yaw), 0, -Math.cos(st.yaw)]; }
  function sDir() {
    const f = sFace(), a = sAlong(st.e, st.i, 1), b = sAlong(st.e, st.i, -1);
    const da = a ? (a[0] * f[0] + a[2] * f[2]) / (Math.hypot(a[0], a[2]) || 1) : -2, db = b ? (b[0] * f[0] + b[2] * f[2]) / (Math.hypot(b[0], b[2]) || 1) : -2;
    return da >= db ? 1 : -1; }
  function sNext(back) {
    let d = sDir() * (back ? -1 : 1); const R = roads[st.e], ni = Math.round(st.i) + d;
    if (ni >= 0 && ni < R.length) return {e: st.e, i: ni};
    const end = R[d > 0 ? R.length - 1 : 0], f = sFace().map(v => back ? -v : v); let best = null, bs = -3;
    roads.forEach((Q, e) => { if (e === st.e) return; [[0, 1], [Q.length - 1, -1]].forEach(([k, dd]) => {
      if (V3.len(V3.sub(Q[k], end)) > st.join) return; const nx = Q[Math.max(0, Math.min(Q.length - 1, k + dd))], v = V3.sub(nx, Q[k]);
      const sc = (v[0] * f[0] + v[2] * f[2]) / (Math.hypot(v[0], v[2]) || 1); if (sc > bs) { bs = sc; best = {e, i: k + dd}; } }); });
    return best; }
  function sGo(back) { if (!st || st.free) return false; const n = sNext(back); if (!n) return false;
    const from = sPoint(); st.e = n.e; st.i = n.i; const to = sPoint(); st.i = n.i; sgo = {from, to, t0: performance.now()};
    const v = V3.sub(to, from); if (Math.hypot(v[0], v[2]) > 1e-9 && !back) { const want = Math.atan2(v[0], -v[2]); let dy = want - st.yaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); st.yaw += dy * 0.35; }
    if (opt.onStreet) opt.onStreet(api.streetAt()); return true; }
  function roamFloor() {
    const B = 48, h = Math.max(box.y1 - box.y0, 1e-3), A = new Float64Array(B), X = new Float64Array(B), Z = new Float64Array(B), XX = new Float64Array(B), ZZ = new Float64Array(B);
    const O = morigin, near = O ? Math.max(box.rr, 1e-3) * 0.3 : Infinity;
    for (const q of parts) { if (!q.pos || !q.idx || q.gstand || q.inst) continue; const P = q.pos, I = q.idx;
      for (let i = 0; i + 2 < I.length; i += 3) { if (O) { const j = I[i] * 3; if (Math.hypot(P[j] - O[0], P[j + 2] - O[2]) > near || Math.abs(P[j + 1] - O[1]) > h * 0.15) continue; } const a = I[i] * 3, b = I[i + 1] * 3, c = I[i + 2] * 3;
        const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
        const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx, L = Math.hypot(nx, ny, nz); if (L < 1e-12 || Math.abs(ny) / L < 0.92) continue;
        const ar = L / 2, cy = (P[a + 1] + P[b + 1] + P[c + 1]) / 3, cx = (P[a] + P[b] + P[c]) / 3, cz = (P[a + 2] + P[b + 2] + P[c + 2]) / 3;
        const k = Math.max(0, Math.min(B - 1, Math.floor((cy - box.y0) / h * B))); A[k] += ar; X[k] += cx * ar; Z[k] += cz * ar; XX[k] += cx * cx * ar; ZZ[k] += cz * cz * ar; } }
    let k = -1; for (let i = 0; i < B; i++) if (A[i] > 0 && (k < 0 || A[i] > A[k])) k = i; if (k < 0) return null;
    const x = X[k] / A[k], z = Z[k] / A[k], r = Math.sqrt(Math.max(1e-8, (XX[k] / A[k] - x * x) + (ZZ[k] / A[k] - z * z)));
    return {x, y: box.y0 + (k + 0.5) / B * h, z, r}; }




  let autoMode = opt.autoMode === 'spin' ? 'spin' : 'orbit';
  function spinTurn(d) { const L = stand ? stand.lift : 0, cx = Math.cos(tilt), sx = Math.sin(tilt);
    const cols = y => { const c = Math.cos(y), s = Math.sin(y); return [[c, sx * s, -cx * s], [0, cx, sx], [s, -sx * c, cx * c]]; };
    const T = [-side, L - ped * cx, -dist - ped * sx], C = cols(yaw), E = C.map(col => -(col[0] * T[0] + col[1] * T[1] + col[2] * T[2]));
    const y2 = yaw + d, C2 = cols(y2), T2 = [0, 1, 2].map(r => -(C2[0][r] * E[0] + C2[1][r] * E[1] + C2[2][r] * E[2]));
    if (Math.abs(cx) < 0.05) { yaw = y2; return; }
    yaw = y2; side = -T2[0]; ped = (L - T2[1]) / cx; dist = -T2[2] - ped * sx; }




  let fgrid = null, NEARB = 0, REACH = 0;
  const isFar = (x, y, z) => NEARB > 0 && (Math.abs(x) > NEARB || Math.abs(y) > NEARB || Math.abs(z) > NEARB);
  function floorGrid() {
    if (fgrid) return fgrid; let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    const T = [];
    for (const q of parts) { if (!q.pos || !q.idx || q.gstand || q.inst || q.spin || q.glass === 2 || q.glass === 5) continue; const P = q.pos, I = q.idx;
      for (let i = 0; i + 2 < I.length; i += 3) { const a = I[i] * 3, b = I[i + 1] * 3, c = I[i + 2] * 3;
        if (isFar(P[a], P[a + 1], P[a + 2]) || isFar(P[b], P[b + 1], P[b + 2]) || isFar(P[c], P[c + 1], P[c + 2])) continue;
        const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2], vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
        const ny = uz * vx - ux * vz, L = Math.hypot(uy * vz - uz * vy, ny, ux * vy - uy * vx); if (L < 1e-12 || Math.abs(ny) / L < 0.45) continue;
        T.push([P[a], P[a + 1], P[a + 2], P[b], P[b + 1], P[b + 2], P[c], P[c + 1], P[c + 2]]);
        x0 = Math.min(x0, P[a], P[b], P[c]); x1 = Math.max(x1, P[a], P[b], P[c]); z0 = Math.min(z0, P[a + 2], P[b + 2], P[c + 2]); z1 = Math.max(z1, P[a + 2], P[b + 2], P[c + 2]); } }
    const N = 256, cs = Math.max(x1 - x0, z1 - z0, 1e-6) / N, C = new Map();
    for (const [ax, ay, az, bx, by, bz, cx, cy, cz] of T) {
      const i0 = Math.floor((Math.min(ax, bx, cx) - x0) / cs), i1 = Math.floor((Math.max(ax, bx, cx) - x0) / cs), j0 = Math.floor((Math.min(az, bz, cz) - z0) / cs), j1 = Math.floor((Math.max(az, bz, cz) - z0) / cs);
      const d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz); if (Math.abs(d) < 1e-14) continue;
      for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) { const px = x0 + (i + 0.5) * cs, pz = z0 + (j + 0.5) * cs;
        const l1 = ((bz - cz) * (px - cx) + (cx - bx) * (pz - cz)) / d, l2 = ((cz - az) * (px - cx) + (ax - cx) * (pz - cz)) / d, l3 = 1 - l1 - l2;
        if (l1 < -1e-6 || l2 < -1e-6 || l3 < -1e-6) continue; const k = i * N + j, y = l1 * ay + l2 * by + l3 * cy; const L2 = C.get(k); if (L2) L2.push(y); else C.set(k, [y]); } }
    fgrid = {x0, z0, cs, N, C}; return fgrid; }
  function floorAt(x, z, ymax) {
    const G = floorGrid(), i = Math.floor((x - G.x0) / G.cs), j = Math.floor((z - G.z0) / G.cs); if (i < 0 || j < 0 || i >= G.N || j >= G.N) return null;
    const L = G.C.get(i * G.N + j); if (!L) return null; let best = null, lo = Infinity;
    for (const y of L) { if (y <= ymax && (best === null || y > best)) best = y; lo = Math.min(lo, y); } return best === null ? lo : best; }
  function walkSettle() { if (!st || !st.free || !st.walk) return; const P = st.free, g = floorAt(P[0], P[2], P[1] - st.weye * 0.5); if (g !== null) P[1] = g + st.weye; }
  function rayHit(px, py) {
    if (!st || !cv.clientWidth) return null; const a = cv.clientWidth / Math.max(1, cv.clientHeight), f = 1 / Math.tan(st.fov / 2), sh = f * Math.tan(st.pitch);
    const X = px / cv.clientWidth * 2 - 1, Y = 1 - py / cv.clientHeight * 2, vx = X * a / f, vy = (Y + sh) / f, vz = -1, M = sView();
    const D = [vx * M[0] + vy * M[1] + vz * M[2], vx * M[4] + vy * M[5] + vz * M[6], vx * M[8] + vy * M[9] + vz * M[10]], p = sPoint(), O = [p[0], p[1] + st.eye, p[2]];
    const best = rayCast(O, D); return isFinite(best) ? [O[0] + D[0] * best, O[1] + D[1] * best, O[2] + D[2] * best] : null; }
  function rayCast(O, D) {
    let best = Infinity;
    for (const q of parts) { if (!q.pos || !q.idx || q.gstand || q.inst || q.hid || q.glass === 2 || q.glass === 5) continue; const P = q.pos, I = q.idx;
      for (let i = 0; i + 2 < I.length; i += 3) { const a0 = I[i] * 3, b0 = I[i + 1] * 3, c0 = I[i + 2] * 3;
        const e1 = [P[b0] - P[a0], P[b0 + 1] - P[a0 + 1], P[b0 + 2] - P[a0 + 2]], e2 = [P[c0] - P[a0], P[c0 + 1] - P[a0 + 1], P[c0 + 2] - P[a0 + 2]];
        const h = [D[1] * e2[2] - D[2] * e2[1], D[2] * e2[0] - D[0] * e2[2], D[0] * e2[1] - D[1] * e2[0]], det = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]; if (Math.abs(det) < 1e-14) continue;
        const s = [O[0] - P[a0], O[1] - P[a0 + 1], O[2] - P[a0 + 2]], u = (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]) / det; if (u < 0 || u > 1) continue;
        const qq = [s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0]], v = (D[0] * qq[0] + D[1] * qq[1] + D[2] * qq[2]) / det; if (v < 0 || u + v > 1) continue;
        const tt = (e2[0] * qq[0] + e2[1] * qq[1] + e2[2] * qq[2]) / det; if (tt > 1e-6 && tt < best) best = tt; } }
    return best; }
  function glideTo(to) { if (!st || !st.free || !to) return false; const P = st.free, R = Math.max(box.rr, 1e-3);
    let dx = to[0] - P[0], dy = to[1] - P[1], dz = to[2] - P[2]; const L = Math.hypot(dx, dy, dz); if (L < 1e-6) return false;
    const stop = Math.min(L * 0.85, Math.max(0, L - R * 0.04));
    const end = [P[0] + dx / L * stop, P[1] + dy / L * stop, P[2] + dz / L * stop];
    if (st.walk) { const g = floorAt(to[0], to[2], to[1] + st.weye * 0.5); if (g !== null) { end[0] = to[0] - dx / L * R * 0.02; end[2] = to[2] - dz / L * R * 0.02; end[1] = g + st.weye; } }
    st.glide = {from: P.slice(), to: end, t0: performance.now(), yaw0: st.yaw, yaw1: Math.hypot(dx, dz) > 1e-6 ? Math.atan2(dx, -dz) : st.yaw}; st.autoT0 = 0; return true; }
  let roamLast = 0;
  function roamStep(now) { const dt = Math.min(0.1, roamLast ? (now - roamLast) / 1000 : 0); roamLast = now; if (!box) return;
    const h = Math.max(box.y1 - box.y0, 1e-3), R = Math.max(box.rr, 1e-3), P = st.free;
    if (st.glide) { const G = st.glide, f = Math.min(1, (now - G.t0) / 900), e = f * f * (3 - 2 * f);
      for (let k = 0; k < 3; k++) P[k] = G.from[k] + (G.to[k] - G.from[k]) * e; let dy = G.yaw1 - G.yaw0; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); st.yaw = G.yaw0 + dy * e;
      if (f >= 1) st.glide = null; return; }
    if (st.autoT0) { const s = (now - st.autoT0) / 1000, a = s * 0.07, fl = st.floor, cx0 = fl ? fl.x : 0, cz0 = fl ? fl.z : 0, rr0 = Math.min(fl ? fl.r * 1.6 : R * 0.62, st.room || Infinity), r = rr0 * (1 + 0.15 * Math.sin(s * 0.11));
      const y0 = fl ? fl.y + fl.r * (0.25 + 0.18 * Math.sin(s * 0.17)) : box.y0 + h * (0.2 + 0.08 * Math.sin(s * 0.17));
      const to = [cx0 + Math.sin(a) * r, y0, cz0 + Math.cos(a) * r], f = Math.min(1, s / 3);
      for (let k = 0; k < 3; k++) P[k] = st.autoAt[k] + (to[k] - st.autoAt[k]) * f;
      const want = Math.atan2(cx0 - P[0], -(cz0 - P[2])); let dy = want - st.yaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy)); st.yaw += dy * Math.min(1, dt * 2 + (f < 1 ? 0.02 : 0)); return; }
    const K = st.keys || {}, v = (K.fast ? 0.45 : 0.15) * R * dt * fineK * (st.walk ? 0.6 : 1), fx = Math.sin(st.yaw), fz = -Math.cos(st.yaw);
    const fw = (K.f ? 1 : 0) - (K.b ? 1 : 0), sd = (K.r ? 1 : 0) - (K.l ? 1 : 0), up = st.walk ? 0 : (K.u ? 1 : 0) - (K.d ? 1 : 0);
    if (fw || sd || up) { let mx = (fx * fw - fz * sd) * v, mz = (fz * fw + fx * sd) * v;
      let my = up * v;
      if (st.solid && (mx || mz || my)) {
        const pad = (st.weye || st.eye0 || R * 0.02) * 0.35, y = st.walk ? P[1] - st.weye * 0.45 : P[1];
        const hit = (dx, dz) => { const L = Math.hypot(dx, dz); return L > 0 && rayCast([P[0], y, P[2]], [dx / L, 0, dz / L]) < L + pad; };
        if ((mx || mz) && hit(mx, mz)) { if (!hit(mx, 0)) mz = 0; else if (!hit(0, mz)) mx = 0; else { mx = 0; mz = 0; } }
        if (my && rayCast(P, [0, Math.sign(my), 0]) < Math.abs(my) + pad) my = 0; }
      P[0] += mx; P[2] += mz; P[1] += my;
      const lim = R * 2.5; P[0] = Math.max(-lim, Math.min(lim, P[0])); P[2] = Math.max(-lim, Math.min(lim, P[2])); P[1] = Math.max(box.y0 - h, Math.min(box.y1 + h, P[1])); }
    if (st.walk && (fw || sd || st.unsettled)) { st.unsettled = false; walkSettle(); } }
  function sView() {
    let p = sPoint(); if (sgo) { const f = Math.min(1, (performance.now() - sgo.t0) / 280); if (f >= 1) sgo = null; else p = sgo.from.map((v, k) => v + (sgo.to[k] - v) * f); }
    const eye = [p[0], p[1] + st.eye, p[2]], cy = Math.cos(st.yaw), sy = Math.sin(st.yaw), cx = 1, sx = 0;
    const M = [cy, sx * sy, -cx * sy, 0, 0, cx, sx, 0, sy, -sx * cy, cx * cy, 0, 0, 0, 0, 1];
    const t = [-eye[0], -eye[1], -eye[2]];
    M[12] = M[0] * t[0] + M[4] * t[1] + M[8] * t[2]; M[13] = M[1] * t[0] + M[5] * t[1] + M[9] * t[2]; M[14] = M[2] * t[0] + M[6] * t[1] + M[10] * t[2];
    return M; }



  const kvs = `attribute vec3 p; uniform mat4 m; uniform mat4 r; uniform mat4 xi; uniform vec2 mir; uniform vec2 off;
    void main() { vec4 w = xi * vec4(p, 1.0); gl_Position = m * (r * vec4(w.x, w.y * mir.x + mir.y, w.z, 1.0)); gl_Position.xy += off * gl_Position.w; }`;
  const kfs = `precision mediump float; uniform vec4 c; void main() { gl_FragColor = c; }`;
  let kpr = null, kloc = null, kfb = null, kw = 0, kh = 0, lastR = null, lastP = null, hoverQ = null;
  function kInit() {
    if (kpr) return true; kpr = prog(kvs, kfs); if (!gl.getProgramParameter(kpr, gl.LINK_STATUS)) { kpr = null; return false; }
    kloc = {p: gl.getAttribLocation(kpr, 'p'), m: gl.getUniformLocation(kpr, 'm'), r: gl.getUniformLocation(kpr, 'r'), xi: gl.getUniformLocation(kpr, 'xi'),
            mir: gl.getUniformLocation(kpr, 'mir'), c: gl.getUniformLocation(kpr, 'c'), off: gl.getUniformLocation(kpr, 'off')}; return true; }
  function kUse(P, R) { gl.useProgram(kpr); gl.uniformMatrix4fv(kloc.m, false, P); gl.uniformMatrix4fv(kloc.r, false, R); gl.uniform2f(kloc.mir, 1, 0); gl.uniform2f(kloc.off, 0, 0);
    for (const k of [loc.t, loc.n, loc.t2]) if (k >= 0 && k !== kloc.p) gl.disableVertexAttribArray(k); }
  function kPart(q, mode, ib, count) {
    gl.bindBuffer(gl.ARRAY_BUFFER, q.p); gl.enableVertexAttribArray(kloc.p); gl.vertexAttribPointer(kloc.p, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    for (const M of q.inst || [ID4]) { gl.uniformMatrix4fv(kloc.xi, false, M); gl.drawElements(mode, count, gl.UNSIGNED_SHORT, 0); } }
  function edgesOf(q) {
    if (q.eb !== undefined) return q.eb;
    const P = q.pos, I = q.idx; if (!P || !I || !I.length) return (q.eb = null);
    const key = i => `${P[3 * i].toFixed(4)},${P[3 * i + 1].toFixed(4)},${P[3 * i + 2].toFixed(4)}`, seen = new Map();
    const tris = new Set();
    for (let t = 0; t + 2 < I.length; t += 3) {
      const tk = [key(I[t]), key(I[t + 1]), key(I[t + 2])].sort().join('#'); if (tris.has(tk)) continue; tris.add(tk);
      for (const [a, b] of [[I[t], I[t + 1]], [I[t + 1], I[t + 2]], [I[t + 2], I[t]]]) {
        const ka = key(a), kb = key(b), k = ka < kb ? ka + '|' + kb : kb + '|' + ka, e = seen.get(k);
        if (e) e[2]++; else seen.set(k, [a, b, 1]); } }
    let L = []; for (const [a, b, n] of seen.values()) if (n === 1) L.push(a, b);
    if (!L.length) for (const [a, b] of seen.values()) L.push(a, b);
    const b = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(L), gl.STATIC_DRAW);
    return (q.eb = {b, k: L.length}); }
  function drawOutline() {
    if (!hoverQ || !parts.includes(hoverQ) || !lastR || !kInit()) return;
    const eb = edgesOf(hoverQ); if (!eb) return;
    kUse(lastP, lastR); gl.uniform4f(kloc.c, 1.0, 0.93, 0.55, 1.0);
    gl.depthFunc(gl.LEQUAL); gl.depthRange(0, 0.9995);
    for (const [dx, dy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { gl.uniform2f(kloc.off, 2 * dx / cv.width, 2 * dy / cv.height); kPart(hoverQ, gl.LINES, eb.b, eb.k); }
    gl.uniform2f(kloc.off, 0, 0); gl.depthRange(0, 1); gl.depthFunc(gl.LESS);
    gl.disableVertexAttribArray(kloc.p); gl.useProgram(pr); }
  function pickAt(x, y) {
    if (!parts.length || !lastR || !kInit()) return null;
    const w = cv.width, h = cv.height, px = Math.round(x * w / Math.max(1, cv.clientWidth)), py = h - 1 - Math.round(y * h / Math.max(1, cv.clientHeight));
    if (px < 0 || py < 0 || px >= w || py >= h) return null;
    if (!kfb || kw !== w || kh !== h) {
      if (kfb) { gl.deleteFramebuffer(kfb.f); gl.deleteTexture(kfb.t); gl.deleteRenderbuffer(kfb.d); }
      const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      const dr = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, dr); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, w, h);
      const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, dr);
      kfb = {f, t, d: dr}; kw = w; kh = h; }
    gl.bindFramebuffer(gl.FRAMEBUFFER, kfb.f); gl.viewport(0, 0, w, h); gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.depthMask(true);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    kUse(lastP, lastR);
    parts.forEach((q, i) => { if (q.glass === 2) return;
      const n = i + 1; gl.uniform4f(kloc.c, (n & 255) / 255, ((n >> 8) & 255) / 255, ((n >> 16) & 255) / 255, 1); kPart(q, gl.TRIANGLES, q.i, q.k); });
    const px4 = new Uint8Array(4); gl.readPixels(px, py, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.disableVertexAttribArray(kloc.p); gl.useProgram(pr);
    const n = px4[3] ? px4[0] | (px4[1] << 8) | (px4[2] << 16) : 0, q = n ? parts[n - 1] : null;
    return q ? {i: n - 1, tids: q.tids.slice()} : null; }



  let texClock = 0, texLast = 0, texMove = true, AMB = [], MUS = null, ISLVL = false;
  function spinM(sp) {
    const a = 2 * Math.PI * sp.tps * texClock, c = Math.cos(a), s = Math.sin(a), k = 1 - c, [x, y, z] = sp.axis, [px, py, pz] = sp.pivot;
    const R = [c + x * x * k, y * x * k + z * s, z * x * k - y * s, x * y * k - z * s, c + y * y * k, z * y * k + x * s, x * z * k + y * s, y * z * k - x * s, c + z * z * k];
    return new Float32Array([R[0], R[1], R[2], 0, R[3], R[4], R[5], 0, R[6], R[7], R[8], 0,
      px - (R[0] * px + R[3] * py + R[6] * pz), py - (R[1] * px + R[4] * py + R[7] * pz), pz - (R[2] * px + R[5] * py + R[8] * pz), 1]); }
  function scrolled(q) { if (q.frames) { const f = q.frames, c = (f.first + Math.floor(texClock * f.fps)) % f.cells;
      return [q.ro[0] + (c % f.cols) * f.cell[0], q.ro[1] + Math.floor(c / f.cols) * f.cell[1], q.ro[2], q.ro[3]]; }
    return [q.ro[0] + (q.scroll[0] * texClock) % 1, q.ro[1] + (q.scroll[1] * texClock) % 1, q.ro[2], q.ro[3]]; }
  function draw(now) {
    { const t = (now || 0) / 1000; if (texMove && texLast) texClock += Math.min(0.1, Math.max(0, t - texLast)); texLast = t; }
    if (stopped || !cv.isConnected) { stopped = true; return; }
    const w = cv.clientWidth * devicePixelRatio | 0, h = cv.clientHeight * devicePixelRatio | 0;
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
    gl.uniformMatrix4fv(loc.m, false, persp(cv.width / Math.max(1, cv.height))); gl.uniform1f(loc.nearf, st ? st.eye * 0.6 : 0);


    const lead = opt.follow && opt.follow();


    if (lead && lead.view) { if (drag) lead.view({yaw, tilt, dist, ped, side}); else ({yaw, tilt, dist, ped = 0, side = 0} = lead.viewAt ? lead.viewAt(now) : lead.view()); }


    if (lead && lead.motion && opt.followMotion) { const L = lead.motion();
      if (!L) { if (mv || folMv !== null) { folMv = null; mvSeq++; mv = null; mvF = -1; rest(); } }
      else { if (folMv !== L.i) { folMv = L.i; api.move(L.i, L.head); }
        if (mv && mv.i === L.i) { if (Math.abs(mv.t - L.t) > 1e-3) { mv.t = L.t; } mvOn = L.on; mvRate = L.rate; } } }
    else if (auto) { const d = (now - last) / 1000 * (opt.speed ?? 0.6); if (autoMode === 'spin') spinTurn(d * 0.5); else yaw += d; }
    if (lead && lead.hidden && lead.nParts && opt.followMotion && lead.nParts() === parts.length) {
      const H = new Set(lead.hidden()); parts.forEach((q, k) => { if (!q.gstand) q.off = H.has(k); }); }
    if (mv && parts.length) { if (mvOn) mv.t += Math.min(MV_STEP, Math.max(0, (now - last) / 1000)) * mvRate;
      const ft = mv.t * mv.fps, fr = Math.floor(ft) % mv.frames, a = mvOn ? ft - Math.floor(ft) : 0, pa = Math.round(a * 8) / 8;
      if (fr !== mvF || pa !== mvA) { const nf = fr !== mvF; mvF = fr; mvA = pa; pose(fr, pa); if (nf && opt.onFrame) opt.onFrame(fr, mv.frames); } }
    last = now;
    if (st && st.free) roamStep(now);
    const R = st ? sView() : rot(yaw, tilt), P = persp(cv.width / Math.max(1, cv.height)), fy = box.y0, hgt = Math.max(box.y1 - box.y0, 1e-3);
    lastR = R; lastP = P;
    gl.uniformMatrix4fv(loc.r, false, R); gl.uniform1f(loc.show, showcase && !st ? 1 : 0); gl.uniform1f(loc.fy, fy); gl.uniform1f(loc.hgt, hgt);
    gl.uniform1f(loc.gl3, GLT && !st ? 1 : 0);
    if (GLT) { for (let k = 0; k < 3; k++) { const L = GLT.lights[k]; gl.uniform3fv(loc.gL[k], L ? L.dir : [0, 0, 1]); gl.uniform3fv(loc.gC[k], L ? L.col : [0, 0, 0]); }
      gl.uniform3fv(loc.gA, GLT.ambient || [0.3, 0.3, 0.3]); }



    const model = (mx, my, dim) => { gl.uniform2f(loc.mir, mx, my); gl.uniform1f(loc.dim, dim);
      for (const pass of [0, 1]) for (const q of parts) {
        const gq = q.glass || (q.ghost ? 4 : 0);
        if (!!gq !== !!pass || q.off) continue;
        if (gq) { gl.enable(gl.BLEND); gl.depthMask(gq === 3); if (gq === 2) gl.blendFunc(gl.SRC_ALPHA, gl.ONE); else if (gq === 5) { gl.blendFunc(gl.DST_COLOR, gl.SRC_COLOR); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(-1, -2); } else gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); }
        gl.uniform1f(loc.ga, gq === 1 ? 0.3 : gq === 2 ? 0.5 : gq === 4 ? 0.13 : 1.0);
        gl.uniform1f(loc.hl, hlOn && q.tids.some(t => hlSet.has(t)) ? 0.25 + 0.35 * (0.5 + 0.5 * Math.sin(performance.now() / 160)) : 0.0);
        gl.bindBuffer(gl.ARRAY_BUFFER, q.p); gl.enableVertexAttribArray(loc.p); gl.vertexAttribPointer(loc.p, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, q.t); gl.enableVertexAttribArray(loc.t); gl.vertexAttribPointer(loc.t, 2, gl.FLOAT, false, 0, 0);
        if (loc.t2 >= 0) { if (q.t2) { gl.bindBuffer(gl.ARRAY_BUFFER, q.t2); gl.enableVertexAttribArray(loc.t2); gl.vertexAttribPointer(loc.t2, 2, gl.FLOAT, false, 0, 0); } else { gl.disableVertexAttribArray(loc.t2); gl.vertexAttrib2f(loc.t2, 0, 0); } }
        gl.uniform1f(loc.u2, q.t2 ? 1 : 0);
        if (loc.n >= 0) { gl.bindBuffer(gl.ARRAY_BUFFER, q.n); gl.enableVertexAttribArray(loc.n); gl.vertexAttribPointer(loc.n, 3, gl.FLOAT, false, 0, 0); }
        gl.uniform4fv(loc.dif, q.dif); gl.uniform1f(loc.nl, q.nl); gl.uniform2fv(loc.op, q.op); gl.uniform2fv(loc.bl, q.bl); gl.uniform4fv(loc.rf, q.rf); gl.uniform4fv(loc.ro, q.scroll || q.frames ? (q.roNow = scrolled(q)) : q.ro);
        if (q.tex1) { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, q.tex1); gl.activeTexture(gl.TEXTURE0); }
        gl.bindTexture(gl.TEXTURE_2D, q.tex);



        if (q.hw && q.tex._p2) { gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, WRAP[q.hw[0]] || gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, WRAP[q.hw[1]] || gl.REPEAT); }
        gl.uniform2f(loc.sw0, q.hw && !q.tex._p2 ? (q.hw[0] === 0 ? 0 : q.hw[0] || 1) : 0, q.hw && !q.tex._p2 ? (q.hw[1] === 0 ? 0 : q.hw[1] || 1) : 0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, q.i);
        if (q.inst) for (const M of q.inst) { gl.uniformMatrix4fv(loc.xi, false, M); gl.drawElements(gl.TRIANGLES, q.k, gl.UNSIGNED_SHORT, 0); }
        else { gl.uniformMatrix4fv(loc.xi, false, q.spin ? (q.xiNow = spinM(q.spin)) : ID4); gl.drawElements(gl.TRIANGLES, q.k, gl.UNSIGNED_SHORT, 0); }
        if (gq) { gl.depthMask(true); gl.disable(gl.BLEND); if (gq === 5) gl.disable(gl.POLYGON_OFFSET_FILL); }
      } };


    const exNow = EX && exOn && !st && !mv && !hlOn && !(opt.hd && shown > 0) && !parts.some(q => q.off || q.ghost);
    if (exNow && opt.gameCam) gl.clearColor(0, 0, 0, 1), gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!exNow && !st && stage && fbuf && tilt > 0.03 && parts.length && !noFloor) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      if (!shadowOnly) model(-1, 2 * fy, 0.55);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.useProgram(fpr); gl.depthMask(false);
      gl.uniformMatrix4fv(floc.m, false, P); gl.uniformMatrix4fv(floc.r, false, R);
      gl.uniform1f(floc.fy, fy); gl.uniform1f(floc.rad, Math.max(box.rr, 0.3) * 1.6); gl.uniform1f(floc.sr, 0.62); gl.uniform1f(floc.so, shadowOnly ? 1 : 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, fbuf); gl.enableVertexAttribArray(floc.a); gl.vertexAttribPointer(floc.a, 2, gl.FLOAT, false, 0, 0);
      for (const k of [loc.t, loc.n]) if (k >= 0 && k !== floc.a) gl.disableVertexAttribArray(k);
      gl.drawArrays(gl.TRIANGLE_FAN, 0, 50);
      gl.depthMask(true); gl.disableVertexAttribArray(floc.a); gl.useProgram(pr); gl.disable(gl.BLEND);
    }
    if (!exNow && stand && parts.length) {
      gl.useProgram(ppr); gl.uniformMatrix4fv(ploc.m, false, P); gl.uniformMatrix4fv(ploc.r, false, R);
      gl.uniform1f(ploc.rad, stand.R); gl.uniform1f(ploc.sr, Math.min(0.75, Math.max(0.35, box.rr / stand.R * 0.7)));
      for (const k of [loc.t, loc.n]) if (k >= 0 && k !== ploc.p && k !== ploc.n) gl.disableVertexAttribArray(k);
      for (const s of stand.parts) {
        gl.bindBuffer(gl.ARRAY_BUFFER, s.p); gl.enableVertexAttribArray(ploc.p); gl.vertexAttribPointer(ploc.p, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, s.n); gl.enableVertexAttribArray(ploc.n); gl.vertexAttribPointer(ploc.n, 3, gl.FLOAT, false, 0, 0);
        gl.uniform3fv(ploc.col, s.col); gl.uniform1f(ploc.gl, s.gl); gl.uniform1f(ploc.top, s.top); gl.drawArrays(gl.TRIANGLES, 0, s.k); }
      gl.disableVertexAttribArray(ploc.n); gl.useProgram(pr);
    }
    if (exNow) { EX.draw(P, R, {gameCam: !!opt.gameCam, pick: !!opt.exactPick}); gl.useProgram(pr); }
    else model(1, 0, 1);
    if (shotWant.length) { let u = ''; try { u = cv.toDataURL('image/png'); } catch (e) {} shotWant.splice(0).forEach(f => f(u)); }
    drawOutline();
    if (!ready) { ready = true; if (opt.onReady) opt.onReady(api); }
    if (!opt.still) raf = requestAnimationFrame(draw);
  }
  function load(i) {
    if (!mvKeep.has(i)) mvKeep.set(i, fetch(`${base}/move_${i}.bin${tok}`).then(r => r.ok ? r.arrayBuffer() : null)
      .then(b => b ? new Float32Array(b) : null).catch(() => null).then(m => { if (!m) mvKeep.delete(i); return m; }));
    return mvKeep.get(i);
  }
  const api = {pick(x, y) { return pickAt(x, y); },
               outline(i) { hoverQ = typeof i === 'number' && parts[i] ? parts[i] : null; return !!hoverQ; },
               stop() { stopped = true; cancelAnimationFrame(raf);
                        if (opt.still) { const x = gl.getExtension('WEBGL_lose_context'); if (x) x.loseContext(); } },
               setAuto(on) { auto = !!on; last = performance.now(); },




               move(i, head) { const seq = ++mvSeq;
                 if (i === null || i === undefined) { mv = null; mvF = -1; rest(); return Promise.resolve(true); }
                 return load(i).then(m => {
                   if (!m || stopped || seq !== mvSeq) return false;
                   if (m.length !== head.frames * head.joints * 12) return false;
                   mv = {m, i, frames: head.frames, joints: head.joints, fps: head.fps || 60, t: 0}; mvF = -1; mvA = 0; return true; }); },
               preload(ids) { (ids || []).forEach(i => { load(i); }); },
               playing() { return mv ? mv.i : null; },



               rate(r) { if (r > 0 && r <= 4) mvRate = r; return mvRate; },
               seek(f) { if (!mv) return false; mv.t = Math.max(0, Math.min(0.9999, f)) * mv.frames / mv.fps; mvF = -1; return true; },
               clock() { if (!mv) return null; const len = mv.frames / mv.fps; return {t: mv.t % len, len}; },


               poseNow() { return mv && mvF >= 0 ? {move: mv.i, frame: mvF} : null; },
               hide(list) { const h = new Set(list || []); parts.forEach((q, k) => { q.off = h.has(k); }); return h.size; },


               swaps() { return SWAPS; },
               nHidden() { return NHID; },
               partInfo() { return parts.map(q => [q.dobj, q.hid0 ? 1 : 0, q.tids.slice()]); },
               ghost(list) { const g = new Set(list || []); parts.forEach((q, k) => { q.ghost = g.has(k); }); return g.size; },
               ambience() { return AMB.slice(); },
               music() { return MUS; },
               texMotion(on) { if (on !== undefined) texMove = !!on; return {on: texMove, clock: texClock, moving: parts.filter(q => q.scroll || q.frames).length, mul: parts.filter(q => q.glass === 5).length, turning: parts.filter(q => q.spin).map(q => q.xiNow ? Array.from(q.xiNow) : null), at: parts.filter(q => q.scroll || q.frames).map(q => q.roNow || null)}; },
               fine(on) { if (on !== undefined) fineK = on ? 0.2 : 1; return fineK; },
               panning() { return panOn; }, panStop() { if (panOn) panEnd(); },
               ghosted() { return parts.map((q, k) => q.ghost ? k : -1).filter(k => k >= 0); },
               partColour(k) { const q = parts[k]; return q ? Array.from(q.dif || [1, 1, 1, 1]) : null; },
               hidden() { return parts.map((q, k) => q.off && !q.gstand ? k : -1).filter(k => k >= 0); },
               nParts() { return parts.length; },
               autoMode(m) { if (m === 'orbit' || m === 'spin') autoMode = m; return autoMode; },


               fit(list) { const ks = (list || []).filter(k => parts[k] && parts[k].bb);
                 if (!ks.length) { dist = 2.2; side = 0; ped = 0; return {dist, side, ped}; }
                 const box = (qs) => { const L = [Infinity, Infinity, Infinity], H = [-Infinity, -Infinity, -Infinity]; for (const q of qs) for (let k = 0; k < 3; k++) { L[k] = Math.min(L[k], q.bb[0][k]); H[k] = Math.max(H[k], q.bb[1][k]); } return [L, H]; };
                 const [L, H] = box(ks.map(k => parts[k])), [LA, HA] = box(parts.filter(q => q.bb && !q.gstand));
                 const c = [0, 1, 2].map(k => (L[k] + H[k]) / 2), r = Math.hypot(H[0] - L[0], H[1] - L[1], H[2] - L[2]) / 2, ra = Math.hypot(HA[0] - LA[0], HA[1] - LA[1], HA[2] - LA[2]) / 2 || 1;
                 const cy = Math.cos(yaw), sy = Math.sin(yaw), cx = Math.cos(tilt), sx = Math.sin(tilt), lift = stand ? stand.lift : 0;
                 side = cy * c[0] + sy * c[2]; ped = (sx * sy * c[0] + cx * c[1] - sx * cy * c[2] + lift) / (Math.abs(cx) > 0.05 ? cx : 0.05);
                 const D = Math.max(zmin, 2.2 * Math.max(r, 1e-4) / ra); dist = Math.max(zmin, (-cx * sy * c[0] + sx * c[1] + cx * cy * c[2]) - ped * sx + D);
                 if (auto) { auto = false; if (opt.onAuto) opt.onAuto(false); } return {dist, side, ped}; },
               paintNow() { const q = parts.find(z => z.paint); return q ? q.dif : null; },
               pause(on) { mvOn = !on; },

               motion() { return mv ? {i: mv.i, head: {frames: mv.frames, joints: mv.joints, fps: mv.fps}, t: mv.t, on: mvOn, rate: mvRate} : null; },
               skinned() { return parts.some(q => q.rp); },
               trophy() { return !!stand; },
               gameStandOn() { return gameStand; },
               gameLight() { return !!GLT; },


               exact() { return EX ? Object.assign({on: exOn}, EX.info) : (exErr ? {on: false, error: exErr} : null); },
               setExact(on) { exOn = !!on && !!EX; return exOn; },
               setFloor(on) { shadowOnly = on === false; },
               setShadow(m) { noFloor = m === 'none'; },
               setGameLight(o) { GLT = gltOk(o); },


               paint(c) { const ps = parts.filter(q => q.paint); if (Array.isArray(c) && c.length === 4) ps.forEach(q => { q.dif = c; }); return ps.length; },
               front() { yaw = 0; tilt = opt.tilt ?? 0.4; dist = 2.2; ped = 0; side = 0; if (opt.onZoom) opt.onZoom(dist); },
               view(v) { if (v) { if (isFinite(v.yaw)) yaw = v.yaw; if (isFinite(v.tilt)) tilt = v.tilt; if (isFinite(v.dist)) dist = v.dist; if (isFinite(v.ped)) ped = v.ped; if (isFinite(v.side)) side = v.side; if (auto) { auto = false; if (opt.onAuto) opt.onAuto(false); } }
                         return {yaw, tilt, dist, ped, side}; },


               viewAt(t) { const fol = opt.follow && opt.follow(), turns = auto && !(fol && fol.motion && opt.followMotion);
                           return {yaw: yaw + (turns ? Math.max(0, t - last) / 1000 * (opt.speed ?? 0.6) : 0), tilt, dist, ped, side}; },


               tryTex(tids, url) {
                 const back = () => parts.forEach(q => { if (q.try0) { q.tex = q.try0.tex; q.hw = q.try0.hw; q.try0 = null; } });
                 if (!tids || !url) { back(); return 0; }
                 const want = new Set(tids), ps = parts.filter(q => want.has(q.tids[0]));
                 const im = new Image(); im.crossOrigin = 'anonymous';
                 im.onload = () => { if (stopped) return; back(); const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
                   gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, pot(im));
                   gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); t._p2 = true;
                   ps.forEach(q => { q.try0 = {tex: q.tex, hw: q.hw}; q.tex = t; q.hw = q.hw || q.wr || [1, 1]; }); };
                 im.src = url; return ps.length; },


               hasRoads() { return !!mroads; },
               street(R, o) { if (R === undefined) R = mroads; if (!R || !R.length) { st = null; return false; }
                 roads = R; const L = R.reduce((a, q) => a + q.slice(1).reduce((b, p, k) => b + V3.len(V3.sub(p, q[k])), 0), 0) / Math.max(1, R.reduce((a, q) => a + q.length - 1, 0));
                 st = {e: 0, i: 0, yaw: 0, pitch: -0.05, fov: 0.95, eye: (o && o.eye) || L * 0.25, join: L * 0.6, step: L};
                 const v = sAlong(0, 0, 1); if (v) st.yaw = Math.atan2(v[0], -v[2]); auto = false; if (opt.onStreet) opt.onStreet(api.streetAt()); return true; },
               go(back) { return sGo(!!back); },
               turn(da) { if (st) { st.yaw += da; if (opt.onStreet) opt.onStreet(api.streetAt()); } },
               look(o) { if (st && o) { if (o.fov) st.fov = Math.max(0.25, Math.min(1.8, o.fov)); if (o.pitch !== undefined) st.pitch = o.pitch; } return st ? {fov: st.fov, pitch: st.pitch} : null; },
               eye(h) { if (st && typeof h === 'number') st.eye = h; return st ? st.eye : 0; },
               streetAt() { if (!st) return null; const p = sPoint(); return {x: p[0], y: p[1], z: p[2], yaw: st.yaw, e: st.e, i: st.i, step: st.step, free: !!st.free, auto: !!(st && st.autoT0),
                 walk: !!st.walk, weye: st.weye || 0, gliding: !!st.glide}; },




               roam(on, o) { if (!on) { st = null; return false; } if (!box) return false; const h = Math.max(box.y1 - box.y0, 1e-3), R = Math.max(box.rr, 1e-3);
                 const fl = ISLVL ? roamFloor() : null, eyeH = fl ? Math.max(h * 0.02, fl.r * 0.2) : h * 0.18;
                 const back = fl ? Math.min(fl.r * 0.6, Math.min(rayCast([fl.x, fl.y + eyeH, fl.z], [0, 0, 1]), rayCast([fl.x, fl.y + eyeH * 0.5, fl.z], [0, 0, 1])) * 0.6)     : 0;
                 st = {free: fl ? [fl.x, fl.y + eyeH, fl.z + back] : ISLVL ? [0, box.y0 + eyeH, R * 0.55] : [0, (box.y0 + box.y1) / 2, R * 2.2],     yaw: Math.PI, pitch: -0.08, fov: 0.95, eye: 0, step: R * 0.02, keys: {}, autoT0: 0, floor: fl};
                 st.yaw = fl ? Math.atan2(fl.x - st.free[0], -(fl.z - st.free[2])) : Math.atan2(-st.free[0], st.free[2]);
                 st.eye0 = eyeH; st.weye = eyeH * ((o && o.eyeScale) || 1); st.walk = !!(o && o.walk); st.solid = !(o && o.through);
                 if (st.walk) { const P = st.free, c0 = fl ? [fl.x, fl.z] : [0, 0], s0 = [P[0], P[2]];
                   for (let k = 0; k <= 10; k++) { const x = s0[0] + (c0[0] - s0[0]) * k / 10, z = s0[1] + (c0[1] - s0[1]) * k / 10; if (floorAt(x, z, P[1]) !== null) { P[0] = x; P[2] = z; break; } }
                   P[1] += st.weye - eyeH; walkSettle(); }
                 st.home = {at: st.free.slice(), yaw: st.yaw, pitch: st.pitch};
                 auto = false; if (opt.onAuto) opt.onAuto(false); if (opt.onStreet) opt.onStreet(api.streetAt()); return true; },



               solid(on) { if (st && st.free) st.solid = !!on; return !!(st && st.solid); },
               walk(on) { if (!st || !st.free) return false; st.walk = !!on; st.glide = null; if (on) walkSettle(); if (opt.onStreet) opt.onStreet(api.streetAt()); return st.walk; },
               eyeScale(k) { if (!st || !st.free || !(k > 0)) return st && st.weye; const old = st.weye; st.weye = st.eye0 * k; if (st.walk) st.free[1] += st.weye - old; return st.weye; },
               home() { if (!st || !st.free || !st.home) return false; st.glide = {from: st.free.slice(), to: st.home.at.slice(), t0: performance.now(), yaw0: st.yaw, yaw1: st.home.yaw}; st.pitch = st.home.pitch; st.autoT0 = 0; return true; },
               glideAt(x, y) { return glideTo(rayHit(x, y)); },
               dragged() { const d = lastDragMoved; lastDragMoved = false; return d; },
               floorAt(x, z, y) { return floorAt(x, z, y); },
               arena() { return box ? roamFloor() : null; },
               rayFrom(o, d) { return rayCast(o, d); },
               place(x, y, z, yaw) { if (!st || !st.free) return false; st.free = [x, y, z]; if (typeof yaw === 'number') st.yaw = yaw; st.glide = null; st.autoT0 = 0; return true; },
               roamKeys(k) { if (st && st.free) st.keys = k || {}; },
               autoRoam(on) { if (!st || !st.free) return false; st.autoT0 = on ? performance.now() : 0; st.autoAt = st.free.slice();
                 if (on && st.floor && st.room === undefined) { const fl = st.floor, y = fl.y + fl.r * 0.25; let m = Infinity;
                   for (let k = 0; k < 12; k++) { const a = k / 12 * 2 * Math.PI; m = Math.min(m, rayCast([fl.x, y, fl.z], [Math.sin(a), 0, Math.cos(a)])); } st.room = isFinite(m) ? m * 0.6 / 1.15 : Infinity; }
                 return !!on; },
               jump(x, z) { if (!st) return false; let b = null, bd = Infinity; roads.forEach((Q, e) => Q.forEach((p, i) => { const d = Math.hypot(p[0] - x, p[2] - z); if (d < bd) { bd = d; b = {e, i}; } }));
                 if (b) { st.e = b.e; st.i = b.i; sgo = null; if (opt.onStreet) opt.onStreet(api.streetAt()); } return !!b; },
               zoom(d) { if (st) { if (typeof d === 'number' && isFinite(d)) st.fov = Math.max(0.25, Math.min(1.8, d * 0.3)); return st.fov / 0.3; }
                 if (typeof d === 'number' && isFinite(d)) dist = Math.max(zmin, Math.min(6, d)); return dist; },
               snap() { try { return cv.toDataURL('image/png'); } catch (e) { return ''; } },
               shot() { return new Promise(res => { shotWant.push(res); }); },
               redraw() { if (opt.still && ready && !stopped) draw(performance.now()); },

               highlight(ids, ms) { hlSet = new Set(ids || []); hlOn = hlSet.size > 0; clearTimeout(hlT); if (hlOn) hlT = setTimeout(() => { hlOn = false; }, ms || 2500); return parts.filter(q => q.tids.some(t => hlSet.has(t))).length; }};
  return api;
}
if (typeof module !== 'undefined') module.exports = {dmView};
