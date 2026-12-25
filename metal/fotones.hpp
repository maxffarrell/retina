// Misma tabla de listas y mismos destinos que motor/fotones.blood.
// Se lanza una vez por instante, antes de repartir las filas del trazador.
#pragma once

struct Causticas {
    struct Lanzamiento {
        uint64_t toma, fotones, transformaciones, cristales;
        uint32_t n_cristales, cantidad, semilla;
    };
    static_assert(offsetof(Lanzamiento, semilla) == 40 && sizeof(Lanzamiento) == 48);

    static constexpr size_t cabezas = 524288 * 4;
    Programa programa = nil;
    Bufer mapa = nil;
    const Escena& e;

    Causticas(id<MTLDevice> gpu, const Escena& toma, NSString* ruta) : e(toma) {
        if (!e.n_cristales) return;
        programa = carga(gpu, ruta, e.cab.blender ? @"fotones_luces.metallib" : @"fotones.metallib", &e);
        mapa = reserva(gpu, cabezas + 32ull * e.causticas);
    }

    double lanza(id<MTLCommandQueue> cola, Bufer datos, Acel escena,
                 NSArray<Acel>* mallas, Parametros& p, const Texturas& fotos) const {
        if (!mapa) return 0;
        std::memset(mapa.contents, 0, cabezas);
        p.fotones = mapa.gpuAddress;
        p.cantidad = e.causticas;
        Lanzamiento l{p.toma, p.fotones, datos.gpuAddress + e.cab.vk_offset,
                       datos.gpuAddress + e.cristales, e.n_cristales, p.cantidad, e.semilla};
        Orden orden = [cola commandBuffer];
        auto cod = [orden computeCommandEncoder];
        if (!cod) falla("No se pudo abrir el codificador de fotones");
        [cod setComputePipelineState:programa];
        fotos.vincula(cod);
        [cod setBytes:&l length:sizeof l atIndex:0];
        [cod setAccelerationStructure:escena atBufferIndex:1];
        for (Acel malla in mallas) [cod useResource:malla usage:MTLResourceUsageRead];
        [cod useResource:datos usage:MTLResourceUsageRead];
        [cod useResource:mapa usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        auto hilos = std::min<NSUInteger>(64, programa.maxTotalThreadsPerThreadgroup);
        [cod dispatchThreads:MTLSizeMake(p.cantidad, 1, 1) threadsPerThreadgroup:MTLSizeMake(hilos, 1, 1)];
        [cod endEncoding];
        return ejecuta(orden);
    }

    void usa(id<MTLComputeCommandEncoder> cod) const {
        if (mapa) [cod useResource:mapa usage:MTLResourceUsageRead];
    }
};
