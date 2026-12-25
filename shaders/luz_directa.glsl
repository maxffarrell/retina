// Sombras y luz que llega derecha del sol y de las fuentes.
// --- sombras ------------------------------------------------------------------------------------
vec3 paso(vec3 o, vec3 d, float t) {
  rayQueryEXT q; vec3 v = vec3(1.);
  rayQueryInitializeEXT(q, accelerationStructureEXT(T_.acel), gl_RayFlagsTerminateOnFirstHitEXT | CARAS, MASCARA_SOMBRA, o, 0., d, t);
  while (rayQueryProceedEXT(q)) {
    // solo llegan aquí los objetos marcados como transparentes
    int i = rayQueryGetIntersectionInstanceCustomIndexEXT(q, false), k = rayQueryGetIntersectionPrimitiveIndexEXT(q, false);
    Inst I = Insts(T_.insts).d[i]; uint im = I.mats != 0ul ? Uints(I.mats).d[k] : I.material;
    Mat m = Mats(T_.mats).d[im];
    if ((m.marcas & ((CON_FINO_LLAMA ? M_LLAMA : 0u) | M_SIN_SOMBRA)) != 0u) continue;
    float a = CON_ALFA ? opacidad(q, I, uint(k), im, m) : 1.;
    if (a <= 0.) continue;
    if (CON_FINO_LLAMA && (m.marcas & M_FINO) != 0u) {
      Uints ix = Uints(I.indices); Verts vs = Verts(I.verts); vec2 b = rayQueryGetIntersectionBarycentricsEXT(q, false);
      vec3 n = (1. - b.x - b.y) * vs.d[ix.d[3 * k]].n + b.x * vs.d[ix.d[3 * k + 1]].n + b.y * vs.d[ix.d[3 * k + 2]].n;
      if (CON_NORMALES_PLANAS && all(equal(n, vec3(0.)))) {
        vec3 a = vs.d[ix.d[3 * k]].p;
        n = cross(vs.d[ix.d[3 * k + 1]].p - a, vs.d[ix.d[3 * k + 2]].p - a);
      }
      n = normalize(n * mat3(rayQueryGetIntersectionWorldToObjectEXT(q, false)));
      float F = fresnel(abs(dot(n, d)), m.ior); vec3 color = (1. - 2. * F / (1. + F)) * m.base;
#ifdef LUCES_BLENDER
      if ((m.marcas & M_UNA_INTERFAZ) != 0u) {
        float c = dot(n, d);
        color = (1. - fresnel(abs(c), c > 0. ? 1. / m.ior : m.ior)) * m.base;
      }
#endif
      v *= CON_ALFA ? mix(vec3(1.), color, a) : color; continue;
    }
    if (a < 1.) { v *= 1. - a; continue; }
    rayQueryConfirmIntersectionEXT(q);
  }
  if (rayQueryGetIntersectionTypeEXT(q, true) != gl_RayQueryCommittedIntersectionNoneEXT) return vec3(0.);
  if (CON_CAJAS && lum(v) > 0.) v *= cruza_humo(o, d, t);
  return v;
}

#include "lamparas.glsl"
#ifdef LUCES_BLENDER
uint g_rebote_luz;
#endif

// Si la luz de `d` puede llegar: por delante o, en una lámina fina, también por detrás. Las dos normales tienen que estar de acuerdo.
bool llega(int modo, vec3 ng, vec3 n, vec3 d, Capas c) {
  if (EXACTO && modo == 4) return dot(ng, d) * dot(n, d) > 0.;
  if (CON_HOJA && modo == 0 && c.ph > 0.) return dot(ng, d) * dot(n, d) > 0.;
  return modo >= 2 || dot(ng, d) > 0.;
}

// El pelo y el humo no tienen una cara de salida. El vidrio y las láminas
// sí, de modo que el origen de la sombra depende de hacia dónde sale el rayo.
vec3 inicio_sombra(int modo, vec3 p, vec3 ng, vec3 d) {
  if (modo == 2 || modo == 3) return p;
  vec3 n = dot(ng, d) > 0. ? ng : -ng;
  return modo == 1 ? aparta(p, n) : salida_cara(p, n);
}

// El origen de la sombra ya se apartó de la superficie. La dirección y
// el alcance deben salir de ese nuevo origen o la luz se tapa a sí misma.
// Separa el extremo hacia el lado visible del emisor. Una dieciseisava
// parte del desplazamiento de aparta equivale a unos 16 ULP en el eje
// principal, suficiente para no atravesar el propio triángulo al redondear.
vec3 paso_emisor(vec3 o, vec3 q, vec3 nl, vec3 d) {
  vec3 lado = dot(nl, d) < 0. ? nl : -nl;
  vec3 v = (q - o) + (aparta(q, lado) - q) * (1. / 16.);
  float t = length(v);
  if (!(dot(v, d) > 0.)) return vec3(0.);
  return paso(o, v / t, t * .9999998);
}

const float DE_ESPALDAS = .1;   // lo que cuenta en esa comparación una que da la espalda. No cambia la media, solo cuántas veces sale

// Cuánta de la luz que llega por `d` devuelve este punto (con su coseno) y con qué densidad la habría encontrado el rebote
vec3 devuelve(vec3 d, vec3 wo, vec3 o, mat3 B, Capas c, int modo, float sin_difuso, float entra, Fibra h, out float pb) {
  pb = 0.;
  if (CON_PELO && modo == 3) return evalua_fibra(h, d, pb);
  if (EXACTO && modo == 4) return evalua_vidrio(c, o, d * B, pb);
  if (modo == 2) { pb = fase(-dot(wo, d), entra); return vec3(pb); }
  float cs = max(dot(B[2], d), 0.) / PI;
  if (modo == 1) { pb = CON_GUIA ? con_guia(cs, d, 1.) : cs; return vec3(CON_RELIEVE_BLENDER ? cs * sombra_relieve(c.lisa, d * B) : cs); }
  vec3 f = evalua(c, o, d * B, sin_difuso, pb); pb = max(pb - c.pd * entra * cs, 0.);
  if (CON_GUIA) pb = con_guia(pb, d, 1. - c.pd * entra);
  return f;
}

// Luz directa en un punto. `modo` 0: capas opacas; 1: difuso puro (salida de la cera o la piel); 2: una mota de humo,
// sin superficie, que reparte la luz según `entra` (hacia delante o hacia atrás). `sin_difuso` es la parte
// del difuso que entra en el material y `entra`, la probabilidad de que el camino la siga: se cuenta en su propia rama.
// El modo 3 (pelo) y el 4 (vidrio rugoso) también reciben luz desde detrás.
vec3 luz_directa(vec3 p, vec3 ng, mat3 B, vec3 wo, Capas c, int modo, float sin_difuso, float entra, Fibra h) {
  vec3 L = vec3(0.); vec3 o = wo * B;
  if (CON_LAMPARAS) for (uint i = 0u; i < T_.n_lamparas; ++i) {
    vec3 d; float t, pl;
#ifdef LUCES_BLENDER
    LamparaG l = lampara(i);
    if (L_TOPES && !recibe_lampara(l.tipo, g_rebote_luz)) continue;
    vec3 luz = toma_lampara_blender(l, p, d, t, pl);
#else
    vec3 luz = toma_lampara(lampara(i), p, d, t, pl);
#endif
    if (lum(luz) <= 0. || !llega(modo, ng, B[2], d, c)) continue;
#ifdef LUCES_BLENDER
    float pb; vec3 f = devuelve(d, wo, o, B, L_DIRECTAS && modo == 0 && (l.tipo & L_SIN_MIS) != 0u ? sin_espejos(c) : c, modo, sin_difuso, entra, h, pb);
#else
    float pb; vec3 f = devuelve(d, wo, o, B, c, modo, sin_difuso, entra, h, pb);
#endif
#ifdef LUCES_BLENDER
    if (L_SIN_SOMBRAS && (l.tipo & L_SIN_SOMBRA) != 0u) {
      if (lum(f) > 0.) L += f * luz * peso_luz(pl, pb);
      continue;
    }
#endif
    if (lum(f) > 0.) L += f * luz * peso_luz(pl, pb) * paso(inicio_sombra(modo, p, ng, d), d, t);
  }
  if (lum(T_.sol_color) > 0.) {
    vec2 u = azar2(); float z = 1. - u.x * (1. - T_.sol_cos), r = sqrt(max(0., 1. - z * z)); vec3 d = base(T_.sol_dir) * vec3(r * cos(2. * PI * u.y), r * sin(2. * PI * u.y), z);
    float pb; vec3 f = CON_PELO && modo == 3 ? evalua_fibra(h, d, pb, true) : modo == 2 ? vec3(fase(-dot(wo, d), entra)) : modo == 1 ? devuelve(d, wo, o, B, c, 1, 0., 0., h, pb) : EXACTO && modo == 4 ? evalua_vidrio(c, o, d * B, pb) : evalua(c, o, d * B, sin_difuso, pb);
    if (lum(f) > 0. && llega(modo, ng, B[2], d, c)) L += f * T_.sol_color * paso(inicio_sombra(modo, p, ng, d), d, 1e5);
  }
  if (CON_BUSCA_CIELO) {
    float pl, pb; vec3 d = toma_cielo(azar2(), pl), f = devuelve(d, wo, o, B, c, modo, sin_difuso, entra, h, pb);
    if (pl > 0. && lum(f) > 0. && llega(modo, ng, B[2], d, c)) L += f * cielo(d) * (pl / (pl * pl + pb * pb)) * paso(inicio_sombra(modo, p, ng, d), d, 1e6);
  }
  if (T_.n_luces > 0u) {
    // Se miran varias fuentes repartidas por potencia y el rayo de sombra va a una sola, elegida según lo que cada una daría aquí
    // si nada la tapara. La media es la misma que con una al azar, y casi siempre se acierta con la que importa.
    uint cuantas = CON_GUIA ? CANDIDATAS : 3u;
    Luces ls = Luces(T_.luces); vec3 mejor = vec3(0.), hacia = vec3(0.), punto = vec3(0.), cara = vec3(0.); float suma = 0., suya = 0., lejos = 0., e0 = azar1(), cambia = azar1(); vec2 u0 = azar2();
    bool tabla = CON_GUIA && g_luces && luces_de(g_tabla).acum[GUIA_LUCES] > 0.; uint cual = 0u, de_tabla = tabla ? DE_TABLA : 0u;
    for (uint j = 0u; j < cuantas; j++) {
      uint a = 0u, b = T_.n_luces - 1u, tramo = 0u; float e;
      if (j < de_tabla) {   // un tramo de los que han alumbrado esta zona y, dentro, una luz por su potencia
        TramosLuz t = tramos_luz(); e = (float(j) + e0) / float(de_tabla); tramo = sortea_tramo(e);
        a = t.desde[tramo]; b = max(t.desde[tramo + 1u], a + 1u) - 1u; e = mix(t.antes[tramo], t.antes[tramo + 1u], e);
      } else e = (float(j - de_tabla) + fract(e0 + .5)) / float(cuantas - de_tabla);
      while (a < b) { uint m = (a + b) >> 1; if (ls.d[m].acum > e) b = m; else a = m + 1u; }
      Luz l = ls.d[a]; vec2 u = fract(u0 + float(j) * vec2(.7548777, .5698403)); float su = sqrt(u.x); vec2 bc = vec2(su * (1. - u.y), su * u.y);
      vec3 q = l.p + bc.x * l.e1 + bc.y * l.e2, d = q - p; float d2 = dot(d, d), t = sqrt(d2); d /= t;
      vec3 nl = cross(l.e1, l.e2); float dob = length(nl); nl /= dob; float cl = abs(dot(nl, d));
      if (cl <= 1e-5 || !llega(modo, ng, B[2], d, c)) continue;
      float pl = l.prob * d2 / max(cl * .5 * dob, 1e-12); if (tabla) pl *= mas_luz(j < de_tabla ? tramo : tramo_de(a));
      float pb; vec3 f = devuelve(d, wo, o, B, c, modo, sin_difuso, entra, h, pb);
      if (lum(f) <= 0.) continue;
      uint mat = l.material; vec2 uv = (1. - bc.x - bc.y) * l.t0 + bc.x * l.t1 + bc.y * l.t2;
      float cobertura = 1.;
      if (CON_ALFA && (l.material & LUZ_ALFA) != 0u) {
        Inst emisor = Insts(T_.insts).d[l.material & ~LUZ_ALFA];
        mat = emisor.material;
        cobertura = cobertura_luz(emisor, a, bc, uv);
      }
      vec3 da = f * emision_fuente(mat, uv, nl, d) * (cobertura * pl / (pl * pl + pb * pb)); float s = lum(da);
      if (s <= 0.) continue;
      if (dot(nl, d) > 0.) s *= DE_ESPALDAS;   // la cara de atrás de una bombilla casi siempre la tapa ella misma
      suma += s; float parte = s / suma;   // el mismo número sirve para todos los relevos: lo que sobra de cada uno vuelve a estar repartido entre 0 y 1
      if (cambia < parte) { cambia /= parte; mejor = da; suya = s; hacia = d; lejos = t; cual = a; if (EXACTO) { punto = q; cara = nl; } } else cambia = (cambia - parte) / (1. - parte);
      cambia = min(cambia, .99999994);
    }
    if (suma > 0.) {
      vec3 inicio = inicio_sombra(modo, p, ng, hacia);
      mejor *= suma / (suya * float(cuantas)) * (EXACTO ? paso_emisor(inicio, punto, cara, hacia) : paso(inicio, hacia, lejos * .9995)); L += mejor;
      if (CON_GUIA && g_luces && g_nota > 0.) suma_luz(tramo_de(cual), lum(mejor));
    }
  }
  return L;
}

vec3 directa(vec3 p, vec3 ng, mat3 B, vec3 wo, Capas c, int modo, float sin_difuso, float entra) {
  Fibra sin_fibra;
  return luz_directa(p, ng, B, wo, c, modo, sin_difuso, entra, sin_fibra);
}
