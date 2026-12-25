// Contratos de movimiento.comp, estable.glsl y estabiliza.comp. Sin Metal para
// probar la colocación de cámaras, posturas, ventanas y cortes en cualquier CPU.
#pragma once
#include "escena.hpp"
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>

struct ParametrosMovimiento {
    uint64_t toma, posturas, sale;
    uint32_t n, fases;
    uint64_t mapa;
};

struct ParametrosEstables {
    uint64_t planos, hueco[9];
    uint32_t ancho, alto, modo;
    int32_t radio;
    float piso, lente, enfoque, tramo;
    uint32_t trozos, fases;
    uint64_t mapa;
};

static_assert(sizeof(ParametrosMovimiento) == 40 && offsetof(ParametrosMovimiento, mapa) == 32);
static_assert(sizeof(ParametrosEstables) == 128 && offsetof(ParametrosEstables, mapa) == 120);

struct CamaraTemporal {
    float ojo[3], tan_fov, x[3], libre_x, y[3], libre_y, z[3], libre_z;
};

struct PosturaTemporal {
    float filas[12];
    uint64_t vertices, libre;
};
static_assert(sizeof(CamaraTemporal) == 64 && sizeof(PosturaTemporal) == 64);

// En Toma, la lente y el foco ocupan los huecos de los dos primeros vectores.
inline CamaraTemporal camara_temporal(const void* rtm) {
    CamaraTemporal c{};
    const auto inicio = static_cast<const uint8_t*>(rtm) + 64 + 64;
    std::memcpy(&c, inicio, 64);
    c.tan_fov = c.libre_y;
    c.libre_x = c.libre_y = c.libre_z = 0;
    return c;
}

struct OpticaTemporal {
    float lente, enfoque;
    static OpticaTemporal de(const void* rtm, uint32_t alto) {
        float c[12];
        std::memcpy(c, static_cast<const uint8_t*>(rtm) + 64 + 64, sizeof c);
        if (!(c[11] > 0)) throw std::runtime_error("Ángulo de cámara no válido");
        return {c[3] * alto * .5f / c[11], 1.f / std::max(c[7], .001f)};
    }
};

inline void postura_temporal(void* destino, unsigned lado, const Escena& ahora, const void* datos,
                              const Escena& vecino, const void* origen, uint64_t gpu) {
    const size_t n = ahora.objetos.size();
    if (lado > 1 || n != vecino.objetos.size())
        throw std::runtime_error("Número de objetos incompatible entre posturas");
    auto p = static_cast<uint8_t*>(destino);
    auto c = camara_temporal(origen);
    std::memcpy(p + lado*64, &c, 64);
    for (size_t i = 0; i < n; ++i) {
        const auto& objeto = vecino.objetos[i];
        const auto& m = vecino.mallas[objeto.malla];
        const auto& original = ahora.mallas[ahora.objetos[i].malla];
        // Se usan los índices de ahora para leer también las posiciones vecinas.
        if (m.vertices != original.vertices || m.triangulos != original.triangulos ||
            m.curvas != original.curvas ||
            std::memcmp(static_cast<const uint8_t*>(origen) + m.indices,
                        static_cast<const uint8_t*>(datos) + original.indices,
                        size_t(m.triangulos) * (m.curvas ? 4 : 12)))
            throw std::runtime_error("Cambió la topología entre posturas");
        PosturaTemporal t{};
        std::memcpy(t.filas, objeto.matriz, 48);
        t.vertices = gpu + m.verts;
        std::memcpy(p + 128 + (lado*n+i)*64, &t, 64);
    }
}

// Los vecinos a cada lado se cuentan antes y después del limpiador. Se
// conserva el número de fotograma para no confundir dos vueltas del anillo.
class PlanTemporal {
    struct Ficha {
        uint64_t fotograma = UINT64_MAX;
        uint32_t toma = 0;
        bool limpio = false;
    };
    std::array<Ficha, 9> fichas{};
public:
    const uint32_t radio, previos, cantidad;

    PlanTemporal(uint32_t tras, uint32_t antes)
        : radio(std::min(tras, 4u)), previos(radio ? std::min(antes, 4u-radio) : 0),
          cantidad(1 + 2 * (radio + previos)) {}

    size_t bytes(uint32_t ancho, uint32_t alto) const {
        // Los ocho bytes finales guardan la lente y el enfoque de este hueco.
        return size_t(ancho) * alto * (previos ? 40 : 28) + 8;
    }

    uint32_t indice(uint64_t n) const { return n % cantidad; }
    bool limpio(uint32_t h) const { return fichas[h].limpio; }
    void marca(uint32_t h) { fichas[h].limpio = true; }
    uint32_t numero(uint32_t h) const { return uint32_t(fichas[h].fotograma); }

    void registra(uint64_t n, uint32_t toma) {
        fichas[indice(n)] = {n, toma, false};
        for (auto& f : fichas)
            if (f.fotograma != UINT64_MAX && f.fotograma <= n + previos && n <= f.fotograma + previos)
                f.limpio = false;
    }

    // -1 indica un fotograma ausente o de otra toma. El shader recibe 0 en su lugar.
    std::array<int, 9> ventana(uint64_t n, uint32_t r) const {
        const auto& centro = fichas[indice(n)];
        if (centro.fotograma != n || r > radio + previos)
            throw std::runtime_error("Ventana de estabilización incorrecta");
        std::array<int, 9> v;
        v.fill(-1);
        for (uint32_t i = 0; i <= 2*r; ++i) {
            if (n+i < r) continue;
            auto k = n + i - r;
            auto h = indice(k);
            if (fichas[h].fotograma == k && fichas[h].toma == centro.toma) v[i] = int(h);
        }
        return v;
    }
};
