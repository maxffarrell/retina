#include "pasos.hpp"
#include <cassert>

int main() {
    for (uint32_t d : {1u, 2u, 3u, 4u}) {
        for (auto tam : {Tamano{1, 1}, Tamano{1001, 79}, Tamano{1920, 1080}}) {
            for (float fuerza : {0.f, .04f}) {
                PlanRevelado plan(tam.ancho * d, tam.alto * d, d, fuerza);
                assert(plan.salida.ancho == tam.ancho && plan.salida.alto == tam.alto);
                uint32_t base = d == 1 ? 1 : d == 4 ? 3 : 2;
                assert(plan.base == (fuerza > 0 ? base : 0));
                assert(plan.pasos.size() == (fuerza > 0 ? base + 13 : 1));
                uint32_t nivel = 0;
                for (auto paso : plan.pasos) {
                    assert(paso.a < plan.niveles.size());
                    assert(plan.niveles[paso.a].pixeles() > 0);
                    if (paso.modo == 2) {
                        assert(nivel == plan.base && paso.de == 0);
                    } else {
                        assert(paso.de == nivel);
                        assert(paso.a == (paso.modo == 0 ? nivel + 1 : nivel - 1));
                        nivel = paso.a;
                    }
                }
                assert(plan.pasos.back().modo == 2);
            }
        }
    }
}
