#pragma once
#include "escena.hpp"

// Los dos búferes ya están reubicados y deformados, y han terminado los
// envíos que los usaban. Comparar sólo direcciones, índices de malla o
// vértices en reposo ocultaría cambios de postura. No se guardan copias.
struct PlanGeometria {
    std::vector<uint8_t> conserva;
    size_t repetidas = 0;
    bool conjunto = false;

    PlanGeometria() = default;
    PlanGeometria(const Escena& a, const void* anterior, const Escena& b, const void* actual) {
        auto x = static_cast<const uint8_t*>(anterior);
        auto y = static_cast<const uint8_t*>(actual);
        conserva.resize(b.mallas.size());
        for (size_t i = 0; i < std::min(a.mallas.size(), b.mallas.size()); ++i) {
            const auto& m = a.mallas[i];
            const auto& n = b.mallas[i];
            if (m.curvas != n.curvas || m.vertices != n.vertices || m.triangulos != n.triangulos)
                continue;
            // La comparación incluye los radios de las curvas. Se permite
            // que las mismas tablas cambien de sitio entre instantáneas.
            if (std::memcmp(x+m.verts, y+n.verts, size_t(m.vertices)*32) ||
                std::memcmp(x+m.indices, y+n.indices, size_t(m.triangulos)*(m.curvas ? 4 : 12)))
                continue;
            conserva[i] = 1;
            ++repetidas;
        }
        // La TLAS apunta a las BLAS originales. Hasta una sola sustitución
        // exige otra TLAS, aunque las matrices sigan siendo las mismas.
        conjunto = repetidas == a.mallas.size() && repetidas == b.mallas.size() &&
                   a.objetos.size() == b.objetos.size() && !b.objetos.empty() &&
                   !std::memcmp(a.objetos.data(), b.objetos.data(), b.objetos.size()*sizeof(Objeto));
    }
};
