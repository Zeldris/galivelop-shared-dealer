# Los mensajes viven en un repo git de datos aparte

Los mensajes de GVSDealer (Peticiones, Avisos, Anuncios, Propuestas al flujo) se guardan como un archivo JSON por
mensaje, con esquema en `gart`, en un repo git privado y separado del código; la herramienta hace commit y push.
Así funciona igual en local y en las sesiones en la nube (contenedores temporales sin acceso a la máquina), deja
historia, no depende de la API de GitHub y nunca escribe en el repo Destino, que para los demás repos es de solo
lectura.

## Considered Options

- **Issues de GitHub:** ya se usaron en tres casos y no tuvieron acuse; atan el dominio a GitHub y a la red.
- **Archivos en cada repo (`peticion-*.md`):** es el sistema actual; la petición vive solo en el Origen y la persona
  hace de mensajero.
- **Base de datos local:** las sesiones en la nube no la alcanzan.
