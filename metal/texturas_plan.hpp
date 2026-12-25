// Los formatos son los de motor.gpu.fotografias. En cada capa los niveles
// vienen de mayor a menor y el inicio de cada nivel se alinea a 32 bits.
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <vector>

struct LoteMetal {
    uint32_t ancho, alto, bordes, capas, formato, solo_base;
    uint64_t offsets;
};
static_assert(sizeof(LoteMetal) == 32 && offsetof(LoteMetal, offsets) == 24);
using DatosFotos = std::vector<LoteMetal>;

struct NivelMetal {
    uint32_t ancho, alto, fila;
    uint64_t desde;
};

struct PiramideMetal {
    NivelMetal niveles[13]{};  // desde 4096 hasta 1
    uint32_t cantidad = 0;
    uint64_t bytes = 0;

    explicit PiramideMetal(const LoteMetal& l) {
        if (!l.ancho || !l.alto || l.ancho > 4096 || l.alto > 4096 || !l.capas || l.capas > 256 ||
            l.solo_base > 1 || l.bordes > 15 || (l.bordes & 3) == 3 || (l.bordes >> 2) == 3 ||
            (l.formato != 16 && l.formato != 37 && l.formato != 43))
            throw std::runtime_error("Grupo de texturas RTM1 incorrecto");
        uint32_t w = l.ancho, h = l.alto;
        while (true) {
            uint32_t fila = w * (l.formato == 16 ? 2 : 4);
            niveles[cantidad++] = {w, h, fila, bytes};
            bytes += (uint64_t(fila) * h + 3) & ~uint64_t(3);
            if (l.solo_base || (w == 1 && h == 1)) break;
            w = std::max(1u, w/2);
            h = std::max(1u, h/2);
        }
    }
};

// El lector ya comprobó la lista de desplazamientos en analiza_fotos.
inline uint64_t inicio_capa(const LoteMetal& l, const void* datos, uint32_t capa) {
    uint64_t pos;
    std::memcpy(&pos, static_cast<const uint8_t*>(datos) + l.offsets + 8ull*capa, 8);
    return pos;
}

inline DatosFotos analiza_fotos(const void* datos, size_t bytes, uint64_t tabla) {
    auto rango = [&](uint64_t pos, uint64_t n) {
        if (!datos || pos < 400 || (pos & 3) || pos > bytes || n > bytes - pos)
            throw std::runtime_error("Textura RTM1 fuera de rango");
    };
    const auto* p = static_cast<const uint8_t*>(datos);
    rango(tabla, 8);
    uint32_t cab[2];
    std::memcpy(cab, p + tabla, 8);
    if (!cab[0] || cab[0] > 9 || cab[1]) throw std::runtime_error("Tabla de texturas RTM1 incorrecta");
    rango(tabla + 8, cab[0] * sizeof(LoteMetal));
    DatosFotos fotos(cab[0]);
    std::memcpy(fotos.data(), p + tabla + 8, fotos.size() * sizeof(LoteMetal));
    for (const auto& lote : fotos) {
        const PiramideMetal piramide(lote);
        rango(lote.offsets, lote.capas * 8);
        for (uint32_t k = 0; k < lote.capas; ++k)
            rango(inicio_capa(lote, datos, k), piramide.bytes);
    }
    return fotos;
}

inline void valida_capa(const DatosFotos& fotos, uint64_t id) {
    if (!id) return;
    auto vista = id & 255u;
    if (vista >= fotos.size() || (id & 0xffff0000u) || ((id >> 8) & 255u) >= fotos[vista].capas ||
        (id >> 48) != fotos[vista].ancho || ((id >> 32) & 65535u) != fotos[vista].alto)
        throw std::runtime_error("Identificador de textura RTM1 incorrecto");
}
