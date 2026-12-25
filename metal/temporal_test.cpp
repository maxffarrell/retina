#include "temporal_plan.hpp"
#include <cassert>

int main() {
    PlanTemporal simple(2, 0), ambas(2, 1), tope(3, 3);
    assert(simple.cantidad == 5 && simple.bytes(32,24) == 21512);
    assert(ambas.cantidad == 7 && ambas.bytes(32,24) == 30728);
    assert(tope.cantidad == 9 && tope.previos == 1);
    // No hay vecinos antes de cero. Un corte no mezcla cámaras.
    for (unsigned n = 0; n < 7; ++n) ambas.registra(n, n < 4 ? 2 : 3);
    auto v = ambas.ventana(0, 2);
    assert(v[0] == -1 && v[1] == -1 && v[2] == 0 && v[3] == 1 && v[4] == 2);
    v = ambas.ventana(3, 2);
    assert(v[0] == 1 && v[1] == 2 && v[2] == 3 && v[3] == -1 && v[4] == -1);
    v = ambas.ventana(4, 1);
    assert(v[0] == -1 && v[1] == 4 && v[2] == 5);
    // Reciclar el hueco cero invalida el previo de seis y mantiene el de cinco.
    ambas.marca(5);
    ambas.marca(6);
    ambas.registra(7, 3);
    assert(ambas.limpio(5) && !ambas.limpio(6));
    v = ambas.ventana(6, 2);
    assert(v[3] == 0 && v[4] == -1);
    bool rechazo = false;
    try { ambas.ventana(0, 2); } catch (const std::runtime_error&) { rechazo = true; }
    assert(rechazo);

    // Cámara, foco y posiciones de un objeto a cada lado del instante.
    Escena e{};
    e.objetos.resize(1);
    e.mallas.resize(1);
    e.mallas[0].verts = 512;
    e.mallas[0].vertices = 3;
    e.mallas[0].indices = 608;
    e.mallas[0].triangulos = 1;
    float camara[] = {1,2,3,.0625f, 1,0,0,4, 0,1,0,.5f, 0,0,-1,0};
    uint8_t datos[640]{}, posturas[256]{};
    std::memcpy(datos + 128, camara, 64);
    auto optica = OpticaTemporal::de(datos, 128);
    assert(optica.enfoque == .25f && optica.lente == 8);
    for (int lado = 0; lado < 2; ++lado) {
        e.objetos[0].matriz[3] = 2*lado - 1;
        postura_temporal(posturas, lado, e, datos, e, datos, (1ull << 40) + lado*640);
    }
    for (int lado = 0; lado < 2; ++lado) {
        CamaraTemporal c;
        PosturaTemporal p;
        std::memcpy(&c, posturas + lado*64, 64);
        std::memcpy(&p, posturas + 128 + lado*64, 64);
        assert(c.tan_fov == .5f && c.ojo[1] == 2 && c.z[2] == -1);
        assert(p.filas[3] == 2*lado - 1 && p.vertices == (1ull << 40) + lado*640 + 512);
    }
    auto otra = e;
    otra.mallas[0].vertices = 2;
    rechazo = false;
    try { postura_temporal(posturas, 0, e, datos, otra, datos, 1024); }
    catch (const std::runtime_error&) { rechazo = true; }
    assert(rechazo);
}
