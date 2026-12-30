# Plan hasta la 1.0.0

**Estado:** decidido por la persona el 2026-12-10 (Q-69 a Q-73) y el 2026-12-11 (equipos, v0.4); **rehecho desde la
0.8 el 2026-12-21** (Q-128 a Q-134, todo según la recomendación). La 1.0.0 cierra la beta: desde ella, ningún Repo de
datos se rompe al actualizar.

Cada versión sigue el camino de siempre: ramas de trabajo → `version/<x.y.z>` → `main`, con las tres fases antes de
`main` (`AGENTS.md`). El alcance de una versión se puede mover a la siguiente; lo que no se mueve son los criterios
de la 1.0.0.

## Versiones publicadas

| Versión | Tema | Qué |
|---|---|---|
| 0.2 | Pulido | Barridos `CLI-1`, `SKL-1`, `APP-1` y `APP-2`; tema claro y fuentes dentro del binario; notas de release y `SHA256SUMS` |
| 0.3 | La app trabaja sola | Vigía sin ventana, Notificaciones del Buzón y de versión nueva ([`v0.3.md`](v0.3.md)) |
| 0.4 | Equipos | Repo de datos compartido; permisos por correo en `members/` |
| 0.5 | Petición de activos con archivos | Entrega con archivos, Piezas, Devolución y `gvsd fetch` ([`v0.5.md`](v0.5.md)) |
| 0.6 | Cambios de contrato | Consumos declarados y Canal Cambio de contrato ([`v0.6.md`](v0.6.md)) |
| 0.7 | Más canales | Propuesta al flujo y Consultas ([`v0.7.md`](v0.7.md)); cierra con `harvest.py` retirado en el flujo y una Consulta respondida |

## Versiones hasta la 1.0.0

| Versión | Tema | Qué | Cierra cuando |
|---|---|---|---|
| 0.8 | Nada se queda parado ([`v0.8.md`](v0.8.md)) | `gvsd inbox --all` (todos los Repos de una vez; el Vigía deja de tardar ~2 min); avisos de plazo vencido y de mensajes sin moverse en N días; relación «bloqueada por» entre mensajes; `gvsd doctor` (instalación, PATH, remoto, permisos, copia de la CLI) | la primera ronda del Vigía con todos los Repos en segundos; una Petición con plazo vencido y una bloqueada se ven como tales en la CLI y en la app; `doctor` en verde en la Deck y en Windows |
| 0.9 | Mensajes con contexto | Tipos de petición y de aviso, Área, Prioridad, Referencias y Tanda ([`mensajes-con-contexto.md`](mensajes-con-contexto.md), Q-144 a Q-163); Prioridad que sube con el Plazo, Interrupción de lo `urgente`, Hilo en los Avisos, Preguntas, Modificación de un pedido, Retraso por estado, normas vigentes y texto al entregar y cerrar | un pedido real entre dos Repos con Prioridad y Referencias, y un Aviso en Tanda; una 0.8 sigue viendo todos los mensajes |
| 0.10 | La app escribe | Crear desde la app Peticiones (también Consultas), Avisos y Propuestas al flujo; búsqueda y filtros en el Buzón | una Petición real creada desde la app sin tocar la CLI |
| 0.11 | Integraciones | Contrato `gvsd.inbox/1` congelado (con lo que añadan la 0.8, la 0.9 y la 0.10) y documentado para terceros; los paneles del ADE y de GVTerm se piden a esos Repos con una Petición, pero **no** bloquean la 1.0 (Q-130) | `gvsd.inbox/1` congelado, con test que lo fija, y las Peticiones a ADE y GVTerm enviadas |
| 0.12 | Solidez | ADR de compatibilidad de esquemas y migraciones (la `/2` lee la `/1`), con un test que lee datos de cada versión; copia y recuperación del Repo de datos; rendimiento con miles de eventos; barrido de los leves que queden; ronda guiada de pruebas en máquina (Deck y Windows) de todo lo «por comprobar, la persona» | todos los criterios de la 1.0.0 en verde salvo el mes de uso y la guía |
| 1.0.0-rc.N | Candidata (Q-132) | Guía de usuario en inglés; uso completo con teclado. Empieza el mes de uso real; cada fallo se arregla y sale la rc siguiente | un mes sin incidencias sobre la misma rc |
| 1.0.0 | Fin de la beta | La última rc, sin cambios de código; solo número de versión y notas | publicada |

**Los leves (Q-131):** cada versión cierra los leves de `docs/records/pending.md` de los módulos que toca; la 0.12 barre
los que queden. Así el barrido final es corto y no se acumulan.

## Criterios de la 1.0.0

- **Compatibilidad (Q-73):** desde la 1.0 no se rompe ningún Repo de datos; todo cambio de esquema trae su migración
  y un test que lee datos de cada versión anterior.
- Se actualiza desde cualquier 0.x sin pasos a mano.
- Ningún leve abierto en `docs/records/pending.md`.
- Nada «por comprobar, la persona» sin comprobar en la Deck y en Windows.
- Un mes de uso real sin incidencias sobre una 1.0.0-rc, en la Deck y en Windows.
- Guía de usuario en inglés publicada.

## Fuera de la 1.0

- Lanzar una sesión en el Repo Destino al llegar una Petición (Q-5, Q-70, Q-133): después de la 1.0.
- Paneles del ADE y de GVTerm (Q-130): los hacen esos Repos cuando quieran; la 1.0 no los espera.
- Plantillas de Petición y panel de métricas entre Repos (Q-129): después de la 1.0.
- macOS (Q-71): sin máquina donde probarlo; después de la 1.0.
- Firma del instalador de Windows (Q-72): no; se publican los `SHA256SUMS` y la guía explica el aviso de SmartScreen.
- Lo que ya estaba fuera en `ddd.md` (§Fuera): coordinar la máquina, escribir en los Repos Destino, sustituir los
  issues de GitHub para terceros.
