// Paso ocupa cinco palabras por píxel. Las distancias nunca son negativas:
// usamos su signo y el del deslizamiento para guardar marcas.
//   antes, despues: desplazamientos X e Y con signo (dos FP16 por palabra).
//   espera: 0..14 profundidad anterior, 15 EMISOR, 16..30 siguiente, 31 CUBIERTO.
//   sitio:  0..14 profundidad actual, 15 REFLEJO, 16..30 objeto, 31 BRILLA.
//   giro:   0..7 giro anterior, 8..15 siguiente, 16..30 deslizamiento, 31 SE_MUEVE.
// BRILLA y PELO se consultan tras desplazar sitio 16 bits.
struct Paso { uint antes, despues, espera, sitio, giro; };
const uint EMISOR = 0x8000u;
const uint CUBIERTO = 0x80000000u;
const uint REFLEJO = 0x8000u;
const uint BRILLA = 0x8000u;
const uint PELO = 0x7FFFu;   // una misma hebra rara vez recibe el rayo de dos fotogramas seguidos
const uint SE_MUEVE = 0x80000000u;
const uint DISTANCIA = 0x7FFFu;
float profundidad_de(uint sitio) { return unpackHalf2x16(sitio & DISTANCIA).x; }
vec2 profundidades_de(uint espera) { return unpackHalf2x16(espera & ~(EMISOR | CUBIERTO)); }
layout(buffer_reference, scalar) buffer Pasos { Paso d[]; };
// Cada hueco guarda tres planos seguidos de 4 B por píxel: luz (RGB9E5), color (RGB9E5) y pasos (20 B) = 28 B por píxel.
// Con `previos` van detrás otros tres. Al final, ocho bytes con la lente y el enfoque de su cámara.
uint64_t en_pasos(uint64_t hueco, uvec2 res) { return hueco + 8ul * uint64_t(res.x) * uint64_t(res.y); }
struct CamaraG { vec3 ojo; float tan_fov; vec3 x; float _a; vec3 y; float _b; vec3 z; float _c; };
layout(buffer_reference, scalar) readonly buffer Camaras { CamaraG d[2]; };
struct Postura { vec4 a, b, c; uint64_t verts, _libre; };
layout(buffer_reference, scalar) readonly buffer Posturas { Postura d[]; };
