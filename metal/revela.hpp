#pragma once
#include "pasos.hpp"

// Bloque P de revelado.comp con el mismo empaquetado escalar que en GLSL.
struct ParametrosRevelado {
    uint64_t de, a, brillo;
    Tamano rde, ra;
    uint32_t modo;
    Revelado ajustes;
};
static_assert(offsetof(ParametrosRevelado, ajustes) == 44 && sizeof(ParametrosRevelado) == 96);

void escribe_png(const char *ruta, Bufer entrada, Tamano tam) {
    // El proveedor conserva el puntero, no el dueño del almacenamiento.
    __attribute__((objc_precise_lifetime)) Bufer rgba = entrada;
    // El revelador ya aplicó la transferencia sRGB. No volver a convertir.
    auto espacio = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    if (!espacio) falla("No se pudo abrir el espacio sRGB");
    auto datos = CGDataProviderCreateWithData(nullptr, rgba.contents, rgba.length, nullptr);
    auto imagen = datos ? CGImageCreate(tam.ancho, tam.alto, 8, 32, 4ull * tam.ancho, espacio,
                                        kCGImageAlphaLast, datos, nullptr, false,
                                        kCGRenderingIntentDefault) : nullptr;
    if (datos) CGDataProviderRelease(datos);
    CGColorSpaceRelease(espacio);
    if (!imagen) falla("No se pudo crear la imagen RGBA");
    NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:ruta]];
    auto destino = CGImageDestinationCreateWithURL((__bridge CFURLRef)url, CFSTR("public.png"), 1, nullptr);
    if (destino) CGImageDestinationAddImage(destino, imagen, nullptr);
    bool guardada = destino && CGImageDestinationFinalize(destino);
    if (destino) CFRelease(destino);
    CGImageRelease(imagen);
    if (!guardada) falla("No se pudo escribir el PNG");
}

void revela(id<MTLCommandQueue> cola, const Escena &e, Bufer planos, NSString *directorio,
            const char *salida) {
    auto programa = carga(cola.device, directorio, @"revelado.metallib");
    PlanRevelado plan(e.ancho, e.alto, e.revelado.detalle, e.revelado.resplandor);
    NSMutableArray<Bufer> *niveles = [NSMutableArray arrayWithObject:planos];
    for (size_t i = 1; i < plan.niveles.size(); ++i)
        [niveles addObject:reserva(cola.device, plan.niveles[i].pixeles() * 12, MTLResourceStorageModePrivate)];
    Bufer rgba = reserva(cola.device, plan.salida.pixeles() * 4);
    Orden orden = [cola commandBuffer];
    for (auto paso : plan.pasos) {
        // Separamos los codificadores para que cada pasada vea lo que acaba
        // de escribir la anterior. Las direcciones GPU requieren useResource.
        auto cod = [orden computeCommandEncoder];
        if (!cod) falla("No se pudo abrir el codificador de revelado");
        bool final = paso.modo == 2;
        Bufer de = niveles[paso.de], a = final ? rgba : niveles[paso.a];
        Bufer brillo = niveles[plan.base];
        ParametrosRevelado p{de.gpuAddress, a.gpuAddress, brillo.gpuAddress,
                             plan.niveles[final ? plan.base : paso.de],
                             final ? plan.salida : plan.niveles[paso.a], paso.modo, e.revelado};
        [cod setComputePipelineState:programa];
        [cod setBytes:&p length:sizeof p atIndex:0];
        [cod useResource:de usage:MTLResourceUsageRead];
        [cod useResource:a usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        if (final && plan.base) [cod useResource:brillo usage:MTLResourceUsageRead];
        [cod dispatchThreads:MTLSizeMake(p.ra.ancho, p.ra.alto, 1)
            threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
        [cod endEncoding];
    }
    ejecuta(orden);
    escribe_png(salida, rgba, plan.salida);
}
