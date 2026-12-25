// Tamaños de carga.blood y calendario de aprende() en envio.blood.
// La imagen se divide en filas pares para no partir los bloques 2×2 del reparto.
#pragma once
#include "escena.hpp"
#include <cstddef>

struct Muestreo {
    uint32_t ancho, alto, trozos, zx, zy, bx, by, exponente = 19, rondas;
    uint32_t lado;
    bool rebaja;
    size_t filas, cola, guia, ruleta, cache;
    explicit Muestreo(const Escena &e) : ancho(e.ancho), alto(e.alto), trozos(e.trozos*e.partes) {
        auto grupos = [](uint32_t n, uint32_t lado) { return 1u + (n - 1u) / lado; };
        zx = grupos(ancho, 16); zy = grupos(alto, 16);
        bx = grupos(ancho, 8); by = grupos(alto, 8);
        uint32_t opciones = e.cab.opciones;
        size_t puntos = uint64_t(ancho) * alto;
        size_t por_casilla = uint64_t(trozos) * e.muestras < 32 ? 4 : 2;
        while (exponente < 23 && (por_casilla << exponente) < puntos) ++exponente;
        // El mismo bit reserva el plano de máximos en el modo exacto.
        bool exacto = opciones & (1u << 20);
        rebaja = exacto && (opciones & (1u << 26));
        cache = !exacto && (opciones & (1u << 26)) ? size_t(36) << exponente : 0;
        lado = cache ? e.lado_cache : 0;
        ruleta = opciones & (1u << 27) ? size_t(20) * bx * by : 0;
        constexpr size_t zona = 4 * (4 + 17 + 16 * 17 + 256 + 5 + 2 * 128 + 1);
        guia = opciones & (1u << 25) ? zona * zx * zy : 0;
        rondas = e.reparto > 1 ? std::min(16u, std::max(e.cristal, e.reparto)) : 1;
        filas = std::max<size_t>(2, (262144 / (size_t(ancho) * e.muestras)) & ~size_t(1));
        cola = rondas > 1 ? 16 + size_t(4) * grupos(ancho, 2) * grupos(std::min<size_t>(alto, filas), 2) : 0;
    }

    uint32_t cache_px() const { return (exponente << 24) | lado; }

    bool actualiza_guia(uint32_t trozo) const {
        uint32_t van = trozo + 1;
        return guia && van < trozos && van <= 16 && !(van & trozo);
    }

    bool actualiza_ruleta(uint32_t trozo) const {
        return ruleta && trozo && trozo + 1 < trozos;
    }
};
