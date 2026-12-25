// Mismo recorrido que motor/revela.blood. El nivel cero se lee del trazador
// y la última pasada escribe en una imagen RGBA distinta de la pirámide.
#pragma once
#include <algorithm>
#include <cstdint>
#include <vector>

struct Tamano {
    uint32_t ancho, alto;
    uint64_t pixeles() const { return uint64_t(ancho) * alto; }
};

struct PlanRevelado {
    struct Paso { uint32_t modo, de, a; };
    uint32_t base;
    Tamano salida;
    std::vector<Tamano> niveles;
    std::vector<Paso> pasos;

    // detalle ya está validado al cargar la escena.
    PlanRevelado(uint32_t ancho, uint32_t alto, uint32_t detalle, float fuerza)
        : base(detalle >= 4 ? 3 : detalle >= 2 ? 2 : 1),
          salida{ancho / detalle, alto / detalle}, niveles{{ancho, alto}} {
        if (fuerza > 0) {
            for (uint32_t i = 1; i <= base + 6; ++i) {
                ancho = std::max(1u, ancho / 2);
                alto = std::max(1u, alto / 2);
                niveles.push_back({ancho, alto});
                pasos.push_back({0, i - 1, i});
            }
            for (uint32_t i = base + 6; i > base; --i)
                pasos.push_back({1, i, i - 1});
        } else {
            base = 0;
        }
        pasos.push_back({2, 0, 0});
    }
};
