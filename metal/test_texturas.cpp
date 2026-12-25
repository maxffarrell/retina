#include "texturas_plan.hpp"
#include <cassert>

template<typename F>
void rechaza(F prueba) {
    try { prueba(); }
    catch (const std::runtime_error&) { return; }
    throw std::runtime_error("Se admitió una textura dañada");
}

int main() {
    // Dos capas RG8 con ancho impar. El relleno va al final de cada
    // nivel, no al final de cada fila.
    LoteMetal rg{5, 3, 9, 2, 16, 0, 480};
    PiramideMetal p(rg);
    assert(p.cantidad == 3 && p.bytes == 40);
    assert(p.niveles[0].fila == 10 && p.niveles[0].alto == 3);
    assert(p.niveles[1].ancho == 2 && p.niveles[1].alto == 1 && p.niveles[1].desde == 32);
    assert(p.niveles[2].desde == 36 && p.niveles[2].fila == 2);
    LoteMetal original{5, 3, 2, 1, 37, 1, 496};
    assert(PiramideMetal(original).bytes == 60);
    LoteMetal color{4096, 1, 0, 256, 43, 0, 0};
    assert(PiramideMetal(color).cantidad == 13);
    color.ancho = 4097;
    rechaza([&] { (void)PiramideMetal(color); });

    uint8_t datos[652]{};
    datos[400] = 2;
    std::memcpy(datos+408, &rg, 32);
    std::memcpy(datos+440, &original, 32);
    uint64_t capas[] = {512, 552, 592};
    std::memcpy(datos+480, capas, sizeof capas);
    auto fotos = analiza_fotos(datos, sizeof datos, 400);
    assert(fotos.size() == 2 && inicio_capa(fotos[0], datos, 1) == 552);
    const auto base = (5ull << 48) | (3ull << 32);
    valida_capa(fotos, base | 256);
    valida_capa(fotos, base | 1);
    for (auto id : {base | 257, base | 2, base | 65536, base ^ (1ull << 48)})
        rechaza([&] { valida_capa(fotos, id); });
    rechaza([&] { analiza_fotos(datos, sizeof datos-1, 400); });
    rechaza([&] { analiza_fotos(datos, sizeof datos, UINT64_MAX); });
    datos[400] = 10;
    rechaza([&] { analiza_fotos(datos, sizeof datos, 400); });
    datos[400] = 2;
    std::memset(datos + 480, 255, 8);
    rechaza([&] { analiza_fotos(datos, sizeof datos, 400); });
}
