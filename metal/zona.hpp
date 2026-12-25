// Rectángulos en píxeles de trazado. El margen y el factor de detalle se
// aplican en Blood antes de pasar la zona al ejecutor.
#pragma once
#include <algorithm>
#include <charconv>
#include <cstdint>
#include <cstring>
#include <stdexcept>

struct Rectangulo {
    uint32_t x, y, ancho, alto;

    // trazador.comp suma pc.desde ANTES de deshacer el entrelazado.
    Rectangulo hilos(uint32_t ronda) const {
        uint32_t dx = (ronda >= 16 && ronda < 22) ? 2 : 1;
        uint32_t dy = (ronda >= 18 && ronda < 22) ? 2 : 1;
        if (x % dx || ancho % dx || y % dy || alto % dy)
            throw std::runtime_error("Zona incompatible con el entrelazado");
        return {x / dx, y / dy, ancho / dx, alto / dy};
    }
};

struct ZonaMetal {
    Rectangulo todo, zona;
    uint32_t apoyo = 0;
    ZonaMetal(uint32_t w, uint32_t h, const char *texto, bool anterior, bool reparto)
        : todo{0, 0, w, h}, zona(todo) {
        if (!texto && !anterior) return;
        if (!texto) throw std::runtime_error("Falta la zona de la imagen anterior");
        uint32_t v[5];
        const char *fin = texto + std::strlen(texto);
        for (unsigned i = 0; i < 5; ++i) {
            const auto r = std::from_chars(texto, fin, v[i]);
            if (r.ec != std::errc{} || (i < 4 ? r.ptr == fin || *r.ptr != ',' : r.ptr != fin))
                throw std::runtime_error("METAL_ZONA incorrecta");
            texto = i < 4 ? r.ptr + 1 : fin;
        }
        auto [x, y, x1, y1, pasos] = v;
        if (x >= x1 || y >= y1 || x1 > w || y1 > h || pasos != (anterior ? 0u : 2u))
            throw std::runtime_error("Zona o apoyo incorrectos");
        // Una entrada de la cola indirecta representa un bloque 2x2 entero.
        if (reparto) {
            x &= ~1u;
            y &= ~1u;
            x1 += (x1 & 1u) && x1 < w;
            y1 += (y1 & 1u) && y1 < h;
        }
        zona = {x, y, x1 - x, y1 - y};
        apoyo = pasos;
    }
    Rectangulo para(uint32_t instante) const { return instante < apoyo ? todo : zona; }
};
