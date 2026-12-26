// Ejecutor Metal autónomo. La ruta Vulkan no carga ni enlaza este archivo.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#include "muestreo.hpp"
#include "zona.hpp"
#include "pasos.hpp"

#include "escena.hpp"
#include "geometria_plan.hpp"
#include "temporal_plan.hpp"
#include "limpia.hpp"
#include "pfm.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include "planos.hpp"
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

#include "texturas.hpp"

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

Acel geometria(id<MTLCommandQueue> cola, const Escena &e, Bufer datos, NSMutableArray<Acel> *mallas,
               NSArray<Acel> *previas = nil, const PlanGeometria& plan = {}) {
    // El desplazamiento de los vértices ha de ser múltiplo del paso en Metal.
    // Solo se copia para construir el BLAS cuando la exportación no lo cumple.
    // Libera los temporales por lotes incluso con miles de mallas.
    for (size_t lote = 0; lote < e.mallas.size(); lote += 64) @autoreleasepool {
        Orden orden = nil;
        for (size_t i = lote; i < std::min(e.mallas.size(), lote + 64); ++i) {
            if (previas && plan.conserva[i]) {
                [mallas addObject:[previas objectAtIndex:i]];
                continue;
            }
            if (!orden) orden = [cola commandBuffer];
            const Malla &m = e.mallas[i];
            if (m.curvas) {
                // Cada índice señala el primero de dos puntos con radio en el campo u.
                auto c = [MTLAccelerationStructureCurveGeometryDescriptor descriptor];
                c.controlPointBuffer = datos;
                c.controlPointBufferOffset = m.verts;
                c.controlPointFormat = MTLAttributeFormatFloat3;
                c.controlPointCount = m.vertices;
                c.controlPointStride = 32;
                c.radiusBuffer = datos;
                c.radiusBufferOffset = m.verts + 12;
                c.radiusFormat = MTLAttributeFormatFloat;
                c.radiusStride = 32;
                c.indexBuffer = datos;
                c.indexBufferOffset = m.indices;
                c.indexType = MTLIndexTypeUInt32;
                c.segmentCount = m.triangulos;
                c.segmentControlPointCount = 2;
                c.curveBasis = MTLCurveBasisLinear;
                c.curveType = MTLCurveTypeRound;
                c.curveEndCaps = MTLCurveEndCapsSphere;
                c.opaque = YES;
                auto desc = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
                desc.geometryDescriptors = @[c];
                [mallas addObject:construye(orden, desc)];
                continue;
            }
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
        if (orden) ejecuta(orden);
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
Programa carga(id<MTLDevice> gpu, NSString *ruta, NSString *nombre, const Escena *e = nullptr,
               bool movimiento = false, bool estable = false) {
    if (e && !estable && !e->fotos.empty())
        nombre = [nombre stringByReplacingOccurrencesOfString:@".metallib" withString:@"_fotos.metallib"];
    NSURL *url = [NSURL fileURLWithPath:[ruta stringByAppendingPathComponent:nombre]];
    NSError *error = nil;
    auto lib = [gpu newLibraryWithURL:url error:&error];
    if (!lib) falla("No se pudo leer la biblioteca Metal", error);
    id<MTLFunction> fn;
    if (e) {
        auto opciones = [MTLFunctionConstantValues new];
        uint32_t segunda = estable ? e->revelado.detalle : e->cab.lamparas;
        [opciones setConstantValue:&e->cab.opciones type:MTLDataTypeUInt atIndex:0];
        if (estable || (e->cab.blender && !movimiento)) [opciones setConstantValue:&segunda type:MTLDataTypeUInt atIndex:1];
        if ([nombre hasPrefix:@"trazador"]) {
            uint32_t alta = e->cab.opciones_2;
            [opciones setConstantValue:&alta type:MTLDataTypeUInt atIndex:2];
        }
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

// Piel y expresiones antes de construir los BLAS y antes de leer una
// postura vecina. El mismo búfer contiene las entradas y la salida separadas.
void dobla(id<MTLCommandQueue> cola, NSString* ruta, const Escena& e, Bufer datos) {
    if (e.piel.empty()) return;
    auto programa = carga(cola.device, ruta, @"piel.metallib");
    Orden orden = [cola commandBuffer];
    auto cod = [orden computeCommandEncoder];
    if (!cod) falla("No se pudo abrir el codificador de piel");
    [cod setComputePipelineState:programa];
    [cod useResource:datos usage:MTLResourceUsageRead | MTLResourceUsageWrite];
    for (auto p : e.piel) {
        for (auto d : {&p.reposo, &p.pesos, &p.huesos, &p.salida, &p.formas, &p.cuanto})
            if (*d) *d += datos.gpuAddress;
        [cod setBytes:&p length:sizeof p atIndex:0];
        [cod dispatchThreads:MTLSizeMake(p.n, 1, 1)
            threadsPerThreadgroup:MTLSizeMake(std::min<NSUInteger>(64, programa.maxTotalThreadsPerThreadgroup), 1, 1)];
    }
    [cod endEncoding];
    ejecuta(orden);
}

#include "temporal.hpp"

void corrige_diagonales(id<MTLCommandQueue> cola, NSString* ruta, const Escena& e, Bufer planos, Bufer mapa) {
    auto programa = carga(cola.device, ruta, @"revelado.metallib");
    ParametrosRevelado p{planos.gpuAddress, mapa.gpuAddress, 0, {e.ancho, e.alto},
                          {e.ancho/2, e.alto/2}, 3, e.revelado};
    Orden orden = [cola commandBuffer];
    auto cod = [orden computeCommandEncoder];
    if (!cod) falla("No se pudo corregir el entrelazado");
    [cod setComputePipelineState:programa];
    [cod setBytes:&p length:sizeof p atIndex:0];
    [cod useResource:planos usage:MTLResourceUsageRead | MTLResourceUsageWrite];
    if (mapa) [cod useResource:mapa usage:MTLResourceUsageRead];
    [cod dispatchThreads:MTLSizeMake(p.ra.ancho, p.ra.alto, 1) threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
    [cod endEncoding];
    ejecuta(orden);
}

uint32_t ajuste(const char* nombre, uint32_t maximo);

// El revelado y la óptica corresponden al final de la exposición también
// al leer un crudo o al aplicar otro revelado sin trazar.
Bufer postura_final(id<MTLDevice> gpu, const std::string& entrada, Escena& e, Bufer datos) {
    const auto ultimo = e.trozos * e.turnos() - 1;
    if (!e.paso || !ultimo) return datos;
    auto b = lee(gpu, entrada + "." + std::to_string(ultimo));
    auto final = analiza(b.contents, b.length);
    e.paso = ultimo;
    if (!e.siguiente(final)) falla("Postura final incompatible");
    e = std::move(final);
    return b;
}

void traza(id<MTLCommandQueue> cola, NSString* ruta, const std::string& entrada, Escena& e,
           Bufer datos, Bufer planos, Temporal* temporal, Limpiador* limpia) {
    auto gpu = cola.device;
    size_t plano = size_t(e.ancho)*e.alto*12;
    uint64_t base = planos.gpuAddress;
    const char* anterior_crudo = std::getenv("METAL_BASE");
    ZonaMetal recorte(e.ancho, e.alto, std::getenv("METAL_ZONA"), anterior_crudo != nullptr, e.reparto > 1);
    if (anterior_crudo) {
        auto archivo = std::string(anterior_crudo) + "." + std::to_string(e.revelado.fotograma);
        std::ifstream f(archivo, std::ios::binary);
        if (!f.read(static_cast<char*>(planos.contents), plano * 3))
            falla("No se pudo leer el entorno de la zona");
    }
    Bufer mapa = nil;
    if (!e.baldosas.empty()) {
        mapa = reserva(gpu, e.baldosas.size()*4);
        std::memcpy(mapa.contents, e.baldosas.data(), mapa.length);
    }
    const auto sufijo = "." + std::to_string(e.revelado.fotograma);
    if (const char* previo = std::getenv("METAL_LEER_PLANOS")) {
        auto archivo = std::string(previo) + sufijo;
        // En una ventana temporal pueden faltar vecinos. Solo esos se trazan.
        if (std::ifstream(archivo, std::ios::binary)) {
            datos = postura_final(gpu, entrada, e, datos);
            if (temporal) temporal->inicia(e, datos, e.fases, mapa);
            lee_planos(archivo, plano / 12, planos.contents, temporal ? temporal->pasos(e) : nullptr);
            if (temporal) temporal->guarda(e, planos, *limpia, datos);
            else if (limpia) limpia->pasa();
            return;
        }
    }
    auto programa = carga(gpu, ruta, e.cab.blender ? @"trazador_luces.metallib" : @"trazador.metallib", &e);
    Muestreo m(e);
    // El cuarto plano fuera de la zona puede conservar el resultado del limpiador.
    if (m.rebaja && anterior_crudo) std::memset(static_cast<char*>(planos.contents) + plano * 3, 0, plano);
    Programa pr = m.ruleta ? carga(gpu, ruta, @"ruleta.metallib") : nil;
    Programa pg = m.guia ? carga(gpu, ruta, @"guia.metallib") : nil;
    Programa pc = m.cache ? carga(gpu, ruta, @"cache.metallib") : nil;
    Programa pa = m.cola ? carga(gpu, ruta, @"reparte.metallib") : nil;
    // Las sumas empiezan a cero y se mantienen entre trozos.
    Bufer ruleta = pr ? reserva(gpu, m.ruleta) : nil;
    Bufer guia = pg ? reserva(gpu, m.guia) : nil;
    Bufer cache = pc ? reserva(gpu, m.cache) : nil;
    Bufer colas[2] = {pa ? reserva(gpu, m.cola) : nil, pa ? reserva(gpu, m.cola) : nil};
    e.reubica(datos.contents, datos.gpuAddress, base, base + plano, base + plano * 2);

    for (Bufer b : {ruleta, guia, cache})
        if (b) std::memset(b.contents, 0, b.length);
    auto t0 = Reloj::now();
    NSMutableArray<Acel> *mallas = [NSMutableArray array];
    dobla(cola, ruta, e, datos);
    Acel escena = geometria(cola, e, datos, mallas);
    auto t1 = Reloj::now();

    // Los punteros indirectos de P y Toma no declaran la residencia ni los accesos.
    // Cada envío termina antes de cambiar la muestra y el trozo en memoria compartida.
    Parametros p{};
    p.guia = guia.gpuAddress;
    p.cache = cache.gpuAddress;
    p.ruleta = ruleta.gpuAddress;
    p.cache_px = m.cache_px();
    // La ronda indirecta emplea 64 hilos por grupo en trazador.comp.
    if (pa && programa.maxTotalThreadsPerThreadgroup < 64) falla("No caben 64 hilos para reparto");
    NSUInteger ancho = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup);
    NSUInteger alto = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup / ancho);
    auto grupo = MTLSizeMake(ancho, alto, 1);
    const bool reutiliza = !std::getenv("METAL_REUTILIZAR") || ajuste("METAL_REUTILIZAR", 1);
    // Sólo se agrupan losas sin colas adaptativas ni aprendizaje compartido.
    // Mantener los límites de losa conserva la forma de los grupos y las semillas.
    // El lote termina antes de reescribir Toma o iniciar otra fase.
    const bool agrupa = !std::getenv("METAL_AGRUPAR_LOSAS") || ajuste("METAL_AGRUPAR_LOSAS", 1);
    const size_t por_envio = agrupa && m.rondas == 1 && !guia && !ruleta && !cache ? 8 : 1;
    size_t repetidas = 0, conjuntos = 0, envios_trazador = 0;
    double gpu_ms = 0;
    for (uint32_t envio = 0; envio < e.trozos*e.turnos(); ++envio) @autoreleasepool {

        // Cambian las tablas pero sólo se reconstruye la geometría modificada.
        // Los planos y el aprendizaje siguen vivos durante toda la exposición.
        if (envio && e.paso) {
            Bufer siguiente = lee(gpu, entrada + "." + std::to_string(envio));
            Escena nueva = analiza(siguiente.contents, siguiente.length);
            if (!e.siguiente(nueva)) falla("Instantes incompatibles o desordenados");
            if (!e.mismo_programa(nueva)) {
                programa = carga(gpu, ruta, nueva.cab.blender ? @"trazador_luces.metallib" : @"trazador.metallib", &nueva);
                if (programa.maxTotalThreadsPerThreadgroup < grupo.width * grupo.height)
                    falla("El nuevo trazador no admite el grupo de hilos");
            }
            nueva.reubica(siguiente.contents, siguiente.gpuAddress, base, base + plano, base + plano * 2);
            dobla(cola, ruta, nueva, siguiente);
            PlanGeometria plan;
            if (reutiliza) plan = PlanGeometria(e, datos.contents, nueva, siguiente.contents);
            datos = siguiente;
            e = std::move(nueva);
            repetidas += plan.repetidas;
            if (plan.conjunto) {
                ++conjuntos;
            } else {
                NSMutableArray<Acel> *actuales = [NSMutableArray array];
                escena = geometria(cola, e, datos, actuales, reutiliza ? mallas : nil, plan);
                mallas = actuales;
            }
        }
        auto toma = static_cast<char *>(datos.contents) + 64;
        p.toma = datos.gpuAddress + 64;
        Texturas fotos(gpu, e, datos);
        Causticas luz(gpu, e, ruta);
        p.fotones = 0;
        p.cantidad = 0;
        const uint32_t ronda = e.ronda(envio);
        for (uint32_t parte = 0; parte < e.partes; ++parte) @autoreleasepool {
            const uint32_t trozo = envio / e.turnos() * e.partes + parte;
            uint32_t muestra = trozo * e.muestras;
            std::memcpy(toma + 136, &muestra, 4);
            std::memcpy(toma + 160, &trozo, 4);
            gpu_ms += luz.lanza(cola, datos, escena, mallas, p, fotos);
            const auto z = recorte.para(envio / e.turnos());
            const auto d = z.hilos(ronda);
            const size_t w = d.ancho, h = d.alto;
            p.desde[0] = d.x;
            Orden lote = nil;
            size_t losas = 0;
            auto termina_lote = [&] {
                if (!lote) return;
                gpu_ms += ejecuta(lote);
                ++envios_trazador;
                lote = nil;
                losas = 0;
            };
            for (size_t y = 0; y < h; y += m.filas) @autoreleasepool {
                p.desde[1] = d.y + uint32_t(y);
                for (uint32_t r = 0; r < m.rondas; ++r) {
                    p.ronda = ronda + r;
                    Bufer anterior = r ? colas[(r - 1) & 1] : nil;
                    Bufer nueva = p.ronda + 1 < m.rondas ? colas[p.ronda & 1] : nil;
                    if (anterior && !static_cast<uint32_t *>(anterior.contents)[0]) break;
                    if (nueva) {
                        const uint32_t vacia[] = {0, 1, 1, 0};
                        std::memcpy(nueva.contents, vacia, sizeof vacia);
                    }
                    p.cola_in = mapa ? mapa.gpuAddress : anterior.gpuAddress;
                    p.cola_out = nueva.gpuAddress;
                    if (!lote) lote = [cola commandBuffer];
                    auto cod = [lote computeCommandEncoder];
                    if (!cod) falla("No se pudo abrir el codificador del trazador");
                    [cod setComputePipelineState:programa];
                    [cod setBytes:&p length:sizeof p atIndex:0];
                    [cod setAccelerationStructure:escena atBufferIndex:1];
                    luz.usa(cod);
                    fotos.vincula(cod);
                    if (mapa) [cod useResource:mapa usage:MTLResourceUsageRead];
                    for (Acel malla in mallas) [cod useResource:malla usage:MTLResourceUsageRead];
                    [cod useResource:datos usage:MTLResourceUsageRead];
                    for (Bufer b : {planos, guia, ruleta, cache, nueva})
                        if (b) [cod useResource:b usage:MTLResourceUsageRead | MTLResourceUsageWrite];
                    if (anterior) {
                        [cod useResource:anterior usage:MTLResourceUsageRead];
                        [cod dispatchThreadgroupsWithIndirectBuffer:anterior indirectBufferOffset:0
                            threadsPerThreadgroup:grupo];
                    } else {
                        [cod dispatchThreads:MTLSizeMake(w, std::min(m.filas, h - y), 1)
                            threadsPerThreadgroup:grupo];
                    }
                    [cod endEncoding];
                    // El siguiente despacho adaptativo consulta la cola desde CPU.
                    if (++losas == por_envio) termina_lote();
                }
            }
            termina_lote();
            if ((envio+1) % e.turnos()) continue;
            if (trozo + 1 == m.trozos) continue;
            if (pa) gpu_ms += actualiza(cola, pa, planos, {p.toma, z.x, z.y, z.ancho, z.alto},
                                        MTLSizeMake((z.ancho+15)/16, (z.alto+15)/16, 1),
                                        MTLSizeMake(8, 8, 1), datos);
            if (m.actualiza_ruleta(trozo))
                gpu_ms += actualiza(cola, pr, ruleta, {p.ruleta, e.ancho, e.alto, trozo, 0},
                                    MTLSizeMake((m.bx + 7) / 8, (m.by + 7) / 8, 1), MTLSizeMake(8, 8, 1));
            if (m.actualiza_guia(trozo))
                gpu_ms += actualiza(cola, pg, guia, {p.guia, m.zx, m.zy, uint32_t(trozo == 0), 0},
                                    MTLSizeMake(m.zx, m.zy, 1), MTLSizeMake(16, 16, 1));
            if (pc && parte + 1 == e.partes) gpu_ms += actualiza(cola, pc, cache, {p.cache, 1u << m.exponente, 0, 0, 0},
                                        MTLSizeMake((1u << m.exponente) / 256, 1, 1), MTLSizeMake(256, 1, 1));
        }
        if (temporal && e.central(envio)) {
            const auto archivo = envio ? entrada + "." + std::to_string(envio) : entrada;
            temporal->movimiento(e, datos, escena, mallas, fotos, archivo+".antes", archivo+".despues",
                                 e.fases, mapa, ronda == 22);
        }
    }
    if (m.rebaja) gpu_ms += quita_puntos(cola, ruta, e, planos);
    auto t2 = Reloj::now();
    if (limpia && e.fases == 2) corrige_diagonales(cola, ruta, e, planos, mapa);
    if (const char* salida = std::getenv("METAL_PLANOS"))
        escribe_planos(std::string(salida) + sufijo, plano / 12, planos.contents,
                       temporal ? temporal->pasos(e) : nullptr);
    if (temporal) temporal->guarda(e, planos, *limpia, datos);
    else if (limpia) limpia->pasa();
    using Ms = std::chrono::duration<double, std::milli>;
    std::fprintf(stderr, "%s %ux%u %u x %u muestras | BLAS/TLAS inicial %.3f ms | exposición %.3f ms (GPU %.3f ms)\n",
                 gpu.name.UTF8String, e.ancho, e.alto, e.trozos, e.muestras*e.partes,
                 Ms(t1 - t0).count(), Ms(t2 - t1).count(), gpu_ms);
    if (std::getenv("METAL_ENVIOS"))
        std::fprintf(stderr, "Envíos del trazador: %zu\n", envios_trazador);
    if (e.paso > 1)
        std::fprintf(stderr, "Estructuras reutilizadas | BLAS %zu | TLAS %zu\n", repetidas, conjuntos);
}

uint32_t ajuste(const char* nombre, uint32_t maximo) {
    auto valor = std::getenv(nombre);
    if (!valor) return 0;
    char* fin;
    auto n = std::strtoul(valor, &fin, 10);
    if (fin == valor || *fin || n > maximo) falla(nombre);
    return uint32_t(n);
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
    size_t pixeles = size_t(e.ancho) * e.alto;
    if (pixeles > gpu.maxBufferLength / 48) falla("La imagen no cabe en un búfer de Metal");
    size_t plano = pixeles * 12;
    Bufer planos = reserva(gpu, plano * 4);
    uint32_t radio = ajuste("METAL_ESTABILIZA", 4), previos = ajuste("METAL_PREVIOS", 4);
    if (previos + radio > 4 || (previos && !radio)) falla("Ventana temporal incorrecta");
    if (const char* archivo = std::getenv("METAL_REVELAR")) {
        datos = postura_final(gpu, entrada, e, datos);
        lee_pfm(archivo, e.ancho, e.alto, static_cast<float*>(planos.contents));
    } else {
        std::unique_ptr<Limpiador> limpia;
        if (radio || ajuste("METAL_LIMPIAR", 1))
            limpia = std::make_unique<Limpiador>((__bridge void*)cola, (__bridge void*)planos,
                                                  planos.length, e.ancho, e.alto);
        if (!radio) {
            traza(cola, ruta, entrada, e, datos, planos, nullptr, limpia.get());
        } else {
            Temporal temporal(cola, ruta, radio, previos);
            uint32_t n = e.revelado.fotograma, margen = radio + previos;
            uint64_t fin = uint64_t(n) + margen;
            if (std::getenv("METAL_ULTIMO")) fin = std::min<uint64_t>(fin, ajuste("METAL_ULTIMO", UINT32_MAX));
            if (fin < n || fin >= UINT32_MAX) falla("Fin de toma incorrecto");
            for (uint64_t j = n - std::min(n, margen); j <= fin; ++j) @autoreleasepool {
                if (j == n) {
                    traza(cola, ruta, entrada, e, datos, planos, &temporal, limpia.get());
                    datos = nil;
                } else {
                    auto nombre = std::string(entrada) + ".f" + std::to_string(j);
                    auto b = lee(gpu, nombre);
                    auto vecina = analiza(b.contents, b.length);
                    if (vecina.revelado.fotograma != j || vecina.ancho != e.ancho || vecina.alto != e.alto ||
                        vecina.revelado.detalle != e.revelado.detalle) falla("Fotograma vecino incompatible");
                    traza(cola, ruta, nombre, vecina, b, planos, &temporal, limpia.get());
                }
            }
            temporal.junta(e, planos, *limpia);
        }
        if (limpia) std::memcpy(planos.contents, static_cast<char*>(planos.contents) + plano*3, plano);
    }
    escribe_pfm(salida, e, static_cast<const float *>(planos.contents));
    if (png) revela(cola, e, planos, ruta, png);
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
