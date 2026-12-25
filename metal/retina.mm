// Ejecutor Metal autónomo. La ruta Vulkan no carga ni enlaza este archivo.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#include "muestreo.hpp"
#include "pasos.hpp"

#include "escena.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <string>
#include <utility>

namespace {
using Reloj = std::chrono::steady_clock;
using Acel = id<MTLAccelerationStructure>;
using Bufer = id<MTLBuffer>;
using Orden = id<MTLCommandBuffer>;

// Bloque P de trazador.comp. La estructura de aceleración se enlaza aparte.
struct Parametros {
    uint64_t toma;
    uint32_t desde[2];
    uint64_t cola_in, cola_out;
    uint32_t ronda, cache_px;
    uint64_t ruleta, guia, cache, fotones;
    uint32_t cantidad;
};
static_assert(offsetof(Parametros, cantidad) == 72 && sizeof(Parametros) == 80);

[[noreturn]] void falla(const char *donde, NSError *error = nil) {
    if (!error) throw std::runtime_error(donde);
    throw std::runtime_error(std::string(donde) + " — " + error.localizedDescription.UTF8String);
}

double ejecuta(Orden orden) {
    [orden commit];
    [orden waitUntilCompleted];
    if (orden.status != MTLCommandBufferStatusCompleted) falla("Falló el envío a Metal", orden.error);
    return 1000.0 * (orden.GPUEndTime - orden.GPUStartTime);
}

Bufer reserva(id<MTLDevice> gpu, size_t tam, MTLResourceOptions uso = MTLResourceStorageModeShared) {
    Bufer b = [gpu newBufferWithLength:tam options:uso];
    if (!b) falla("No hay memoria para el búfer");
    return b;
}

Acel construye(Orden orden, MTLAccelerationStructureDescriptor *desc) {
    id<MTLDevice> gpu = orden.device;
    auto tam = [gpu accelerationStructureSizesWithDescriptor:desc];
    Acel acel = [gpu newAccelerationStructureWithSize:tam.accelerationStructureSize];
    if (!acel) falla("No se pudo reservar la estructura de aceleración");
    Bufer temporal = reserva(gpu, std::max<NSUInteger>(tam.buildScratchBufferSize, 256),
                             MTLResourceStorageModePrivate);
    auto cod = [orden accelerationStructureCommandEncoder];
    if (!cod) falla("No se pudo abrir el codificador de geometría");
    [cod buildAccelerationStructure:acel descriptor:desc scratchBuffer:temporal scratchBufferOffset:0];
    [cod endEncoding];
    return acel;
}

Acel geometria(id<MTLCommandQueue> cola, const Escena &e, Bufer datos, NSMutableArray<Acel> *mallas) {
    // El desplazamiento de los vértices ha de ser múltiplo del paso en Metal.
    // Solo se copia para construir el BLAS cuando la exportación no lo cumple.
    // Libera los temporales por lotes incluso con miles de mallas.
    for (size_t lote = 0; lote < e.mallas.size(); lote += 64) @autoreleasepool {
        Orden orden = [cola commandBuffer];
        for (size_t i = lote; i < std::min(e.mallas.size(), lote + 64); ++i) {
            const Malla &m = e.mallas[i];
            auto tri = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
            tri.vertexFormat = MTLAttributeFormatFloat3;
            tri.vertexStride = 32;
            if (m.verts % tri.vertexStride) {
                Bufer copia = reserva(cola.device, size_t(m.vertices) * tri.vertexStride);
                std::memcpy(copia.contents, static_cast<const char *>(datos.contents) + m.verts, copia.length);
                tri.vertexBuffer = copia;
            } else {
                tri.vertexBuffer = datos;
                tri.vertexBufferOffset = m.verts;
            }
            tri.indexBuffer = datos;
            tri.indexBufferOffset = m.indices;
            tri.indexType = MTLIndexTypeUInt32;
            tri.triangleCount = m.triangulos;
            tri.opaque = YES;
            auto desc = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
            desc.geometryDescriptors = @[tri];
            [mallas addObject:construye(orden, desc)];
        }
        ejecuta(orden);
    }

    using Ficha = MTLAccelerationStructureUserIDInstanceDescriptor;
    Bufer fichas = reserva(cola.device, sizeof(Ficha) * e.objetos.size());
    size_t i = 0;
    for (const Objeto &o : e.objetos) {
        Ficha f{};
        f.userID = o.id_mascara & 0xffffffu;
        f.mask = o.id_mascara >> 24;
        f.accelerationStructureIndex = uint32_t(o.malla);
        uint32_t flags = o.flags >> 24;
        f.options = (flags & 8) ? MTLAccelerationStructureInstanceOptionNonOpaque
                                : MTLAccelerationStructureInstanceOptionOpaque;
        if (flags & 1) f.options |= MTLAccelerationStructureInstanceOptionDisableTriangleCulling;
        float columnas[12];
        for (int c = 0; c < 4; ++c)
            for (int r = 0; r < 3; ++r)
                columnas[c * 3 + r] = o.matriz[r * 4 + c];
        static_assert(sizeof columnas == sizeof f.transformationMatrix);
        std::memcpy(&f.transformationMatrix, columnas, sizeof columnas);
        std::memcpy(static_cast<char *>(fichas.contents) + i++ * sizeof(Ficha), &f, sizeof f);
    }
    auto conjunto = [MTLInstanceAccelerationStructureDescriptor descriptor];
    conjunto.instanceDescriptorType = MTLAccelerationStructureInstanceDescriptorTypeUserID;
    conjunto.instanceDescriptorStride = sizeof(Ficha);
    conjunto.instanceDescriptorBuffer = fichas;
    conjunto.instanceCount = i;
    conjunto.instancedAccelerationStructures = mallas;
    Orden orden = [cola commandBuffer];
    Acel escena = construye(orden, conjunto);
    ejecuta(orden);
    return escena;
}

using Programa = id<MTLComputePipelineState>;
Programa carga(id<MTLDevice> gpu, NSString *ruta, NSString *nombre, const Escena *e = nullptr) {
    NSURL *url = [NSURL fileURLWithPath:[ruta stringByAppendingPathComponent:nombre]];
    NSError *error = nil;
    auto lib = [gpu newLibraryWithURL:url error:&error];
    if (!lib) falla("No se pudo leer la biblioteca Metal", error);
    id<MTLFunction> fn;
    if (e) {
        auto opciones = [MTLFunctionConstantValues new];
        uint32_t luces = uint32_t(e->cab.reservado1);
        [opciones setConstantValue:&e->cab.opciones type:MTLDataTypeUInt atIndex:0];
        if (e->cab.blender) [opciones setConstantValue:&luces type:MTLDataTypeUInt atIndex:1];
        fn = [lib newFunctionWithName:@"main0" constantValues:opciones error:&error];
    } else {
        fn = [lib newFunctionWithName:@"main0"];
    }
    if (!fn) falla("No se pudo crear la función Metal", error);
    auto programa = [gpu newComputePipelineStateWithFunction:fn error:&error];
    if (!programa) falla("No se pudo compilar el programa", error);
    return programa;
}

#include "revela.hpp"
#include "fotones.hpp"

// Estos programas actualizan las tablas una vez terminadas todas las losas del trozo.
struct Paso {
    uint64_t sitio;
    uint32_t x, y, a, b;
};

double actualiza(id<MTLCommandQueue> cola, Programa programa, Bufer tabla, Paso p,
                 MTLSize grupos, MTLSize hilos, Bufer datos = nil) {
    Orden orden = [cola commandBuffer];
    auto cod = [orden computeCommandEncoder];
    if (!cod || hilos.width * hilos.height > programa.maxTotalThreadsPerThreadgroup)
        falla("No se pudo ejecutar una fase auxiliar");
    [cod setComputePipelineState:programa];
    [cod setBytes:&p length:sizeof p atIndex:0];
    if (datos) [cod useResource:datos usage:MTLResourceUsageRead];
    [cod useResource:tabla usage:MTLResourceUsageRead | MTLResourceUsageWrite];
    [cod dispatchThreadgroups:grupos threadsPerThreadgroup:hilos];
    [cod endEncoding];
    return ejecuta(orden);
}

void escribe_pfm(const char *ruta, const Escena &e, const float *rgb) {
    size_t fila = size_t(e.ancho) * 3;
    for (size_t i = 0; i < fila * e.alto; ++i) {
        if (!std::isfinite(rgb[i])) falla("El trazador devolvió un valor no finito");
    }
    std::ofstream f(ruta, std::ios::binary);
    f << "PF\n" << e.ancho << " " << e.alto << "\n-1.0\n";
    for (size_t y = e.alto; y > 0; --y)
        f.write(reinterpret_cast<const char *>(rgb + (y - 1) * fila), fila * sizeof(float));
    f.close();
    if (!f) falla("No se pudo escribir el PFM");
}

Bufer lee(id<MTLDevice> gpu, const std::string& entrada) {
    std::ifstream f(entrada, std::ios::binary | std::ios::ate);
    std::streamoff bytes = f.tellg();
    if (bytes <= 0 || uint64_t(bytes) > gpu.maxBufferLength) falla("Tamaño de escena no válido");
    Bufer datos = reserva(gpu, size_t(bytes));
    if (!f.seekg(0).read(static_cast<char *>(datos.contents), bytes)) falla("Lectura incompleta");
    return datos;
}

void render(const char *entrada, const char *salida, const char *directorio, const char *png) {
    id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
    if (!gpu.supportsRaytracing || ![gpu supportsFamily:MTLGPUFamilyMetal3])
        falla("Hace falta una GPU con Metal 3 y trazado de rayos");
    auto cola = [gpu newCommandQueue];
    if (!cola) falla("No se pudo crear la cola de Metal");
    Bufer datos = lee(gpu, entrada);
    Escena e = analiza(datos.contents, datos.length);
    if (e.paso > 1) falla("Falta el primer instante");
    auto ruta = [NSString stringWithUTF8String:directorio];
    auto programa = carga(gpu, ruta, e.cab.blender ? @"trazador_luces.metallib" : @"trazador.metallib", &e);
    Muestreo m(e);
    Programa pr = m.ruleta ? carga(gpu, ruta, @"ruleta.metallib") : nil;
    Programa pg = m.guia ? carga(gpu, ruta, @"guia.metallib") : nil;
    Programa pc = m.cache ? carga(gpu, ruta, @"cache.metallib") : nil;
    Programa pa = m.cola ? carga(gpu, ruta, @"reparte.metallib") : nil;
    // Las sumas empiezan a cero y se mantienen entre trozos.
    Bufer ruleta = pr ? reserva(gpu, m.ruleta) : nil;
    Bufer guia = pg ? reserva(gpu, m.guia) : nil;
    Bufer cache = pc ? reserva(gpu, m.cache) : nil;
    Bufer colas[2] = {pa ? reserva(gpu, m.cola) : nil, pa ? reserva(gpu, m.cola) : nil};
    size_t pixeles = size_t(e.ancho) * e.alto;
    if (pixeles > gpu.maxBufferLength / 48) falla("La imagen no cabe en un búfer de Metal");
    size_t plano = pixeles * 12;
    Bufer planos = reserva(gpu, plano * 4);
    uint64_t base = planos.gpuAddress;
    e.reubica(datos.contents, datos.gpuAddress, base, base + plano, base + plano * 2);

    for (Bufer b : {ruleta, guia, cache})
        if (b) std::memset(b.contents, 0, b.length);
    auto t0 = Reloj::now();
    NSMutableArray<Acel> *mallas = [NSMutableArray array];
    Acel escena = geometria(cola, e, datos, mallas);
    auto t1 = Reloj::now();

    // Los punteros indirectos de P y Toma no declaran la residencia ni los accesos.
    // Cada envío termina antes de cambiar la muestra y el trozo en memoria compartida.
    Parametros p{};
    p.guia = guia.gpuAddress;
    p.cache = cache.gpuAddress;
    p.ruleta = ruleta.gpuAddress;
    uint32_t lado = uint32_t(e.cab.reservado1 >> 32);
    p.cache_px = (m.exponente << 24) | (lado ? lado : 16);
    // La ronda indirecta emplea 64 hilos por grupo en trazador.comp.
    if (pa && programa.maxTotalThreadsPerThreadgroup < 64) falla("No caben 64 hilos para reparto");
    NSUInteger ancho = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup);
    NSUInteger alto = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup / ancho);
    auto grupo = MTLSizeMake(ancho, alto, 1);
    double gpu_ms = 0;
    for (uint32_t trozo = 0; trozo < e.trozos; ++trozo) @autoreleasepool {
        // Con posturas distintas se sustituyen las tablas y la aceleración.
        // Los planos y el aprendizaje siguen vivos durante toda la exposición.
        if (trozo && e.paso) {
            datos = lee(gpu, std::string(entrada) + "." + std::to_string(trozo));
            Escena nueva = analiza(datos.contents, datos.length);
            if (!e.siguiente(nueva)) falla("Instantes incompatibles o desordenados");
            e = std::move(nueva);
            e.reubica(datos.contents, datos.gpuAddress, base, base + plano, base + plano * 2);
            mallas = [NSMutableArray array];
            escena = geometria(cola, e, datos, mallas);
        }
        auto toma = static_cast<char *>(datos.contents) + 64;
        p.toma = datos.gpuAddress + 64;
        Causticas luz(gpu, e, ruta);
        p.fotones = 0;
        p.cantidad = 0;
        uint32_t muestra = trozo * e.muestras;
        std::memcpy(toma + 136, &muestra, 4);
        std::memcpy(toma + 160, &trozo, 4);
        gpu_ms += luz.lanza(cola, datos, escena, mallas, p);
        for (size_t y = 0; y < e.alto; y += m.filas) @autoreleasepool {
            p.desde[1] = uint32_t(y);
            for (p.ronda = 0; p.ronda < m.rondas; ++p.ronda) {
                Bufer anterior = p.ronda ? colas[(p.ronda - 1) & 1] : nil;
                Bufer nueva = p.ronda + 1 < m.rondas ? colas[p.ronda & 1] : nil;
                if (anterior && !static_cast<uint32_t *>(anterior.contents)[0]) break;
                if (nueva) {
                    const uint32_t vacia[] = {0, 1, 1, 0};
                    std::memcpy(nueva.contents, vacia, sizeof vacia);
                }
                p.cola_in = anterior.gpuAddress;
                p.cola_out = nueva.gpuAddress;
                Orden orden = [cola commandBuffer];
                auto cod = [orden computeCommandEncoder];
                if (!cod) falla("No se pudo abrir el codificador del trazador");
                [cod setComputePipelineState:programa];
                [cod setBytes:&p length:sizeof p atIndex:0];
                [cod setAccelerationStructure:escena atBufferIndex:1];
                luz.usa(cod);
                for (Acel malla in mallas) [cod useResource:malla usage:MTLResourceUsageRead];
                [cod useResource:datos usage:MTLResourceUsageRead];
                for (Bufer b : {planos, guia, ruleta, cache, nueva})
                    if (b) [cod useResource:b usage:MTLResourceUsageRead | MTLResourceUsageWrite];
                if (anterior) {
                    [cod useResource:anterior usage:MTLResourceUsageRead];
                    [cod dispatchThreadgroupsWithIndirectBuffer:anterior indirectBufferOffset:0
                        threadsPerThreadgroup:grupo];
                } else {
                    [cod dispatchThreads:MTLSizeMake(e.ancho, std::min(m.filas, e.alto - y), 1)
                        threadsPerThreadgroup:grupo];
                }
                [cod endEncoding];
                gpu_ms += ejecuta(orden);
            }
        }
        if (trozo + 1 == e.trozos) break;
        if (pa) gpu_ms += actualiza(cola, pa, planos, {p.toma, 0, 0, e.ancho, e.alto},
                                    MTLSizeMake(m.zx, m.zy, 1), MTLSizeMake(8, 8, 1), datos);
        if (m.actualiza_ruleta(trozo))
            gpu_ms += actualiza(cola, pr, ruleta, {p.ruleta, e.ancho, e.alto, trozo, 0},
                                MTLSizeMake((m.bx + 7) / 8, (m.by + 7) / 8, 1), MTLSizeMake(8, 8, 1));
        if (m.actualiza_guia(trozo))
            gpu_ms += actualiza(cola, pg, guia, {p.guia, m.zx, m.zy, uint32_t(trozo == 0), 0},
                                MTLSizeMake(m.zx, m.zy, 1), MTLSizeMake(16, 16, 1));
        if (pc) gpu_ms += actualiza(cola, pc, cache, {p.cache, 1u << m.exponente, 0, 0, 0},
                                    MTLSizeMake((1u << m.exponente) / 256, 1, 1), MTLSizeMake(256, 1, 1));
    }
    auto t2 = Reloj::now();
    escribe_pfm(salida, e, static_cast<const float *>(planos.contents));
    if (png) revela(cola, e, planos, ruta, png);
    using Ms = std::chrono::duration<double, std::milli>;
    std::fprintf(stderr, "%s %ux%u %u x %u muestras | BLAS/TLAS inicial %.3f ms | exposición %.3f ms (GPU %.3f ms)\n",
                 gpu.name.UTF8String, e.ancho, e.alto, e.trozos, e.muestras,
                 Ms(t1 - t0).count(), Ms(t2 - t1).count(), gpu_ms);
}
} // namespace

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc < 3 || argc > 5) {
            std::fprintf(stderr, "Uso: retina-metal escena.rtm salida.pfm [directorio_metallib [salida.png]]\n");
            return 2;
        }
        try {
            render(argv[1], argv[2], argc >= 4 ? argv[3] : ".", argc == 5 ? argv[4] : nullptr);
        } catch (const std::exception &error) {
            std::fprintf(stderr, "retina-metal: %s\n", error.what());
            return 1;
        }
    }
    return 0;
}
