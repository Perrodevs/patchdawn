# Continuum Code · Plan de 2.0 a 5.0

Propuesta de trabajo de Skydive y la comunidad. Los números ordenan objetivos. Cada entrega necesita evidencia propia. El [changelog](CHANGELOG.md) registra lo que ya está implementado.

La consola sigue siendo interactiva. El historial permanece local. El proveedor externo es opcional y requiere permiso explícito. Al recuperar una tarea se vuelve al modo aislado, sin heredar autorizaciones de otra sesión.

## 2.0 · Criterios de salida para macOS

- Validar los roles de arquitectura, implementación, revisión y pruebas en proyectos de uno y dos archivos. Mostrar el plan, limitar recursos y conservar el resultado verificable.
- Probar con LM Studio y Ollama, en Aislado y Local. Confirmar que una denegación evita la operación y que cancelar devuelve el control a la terminal.
- Verificar la copia temporal, el rechazo de cambios, los conflictos con ediciones manuales, la integración y el deshacer. Ante pruebas fallidas conservar el original salvo excepción manual.
- Probar cierre inesperado, reanudación y cambio de conversación con propuestas pendientes. Comparar los archivos y el historial tras reiniciar. Medir tiempos y resultados en ejercicios pequeños y en el proyecto sintético de 1200 archivos.
- Repetir instalación limpia en otro entorno macOS, actualización y desinstalación sin perder las sesiones. Conservar un respaldo restaurable, comprobar el ZIP y registrar problemas conocidos antes de distribuir.
- Separar modelos y navegador reales de las simulaciones y de lo pendiente. Las pruebas con servidores MCP reales están pausadas. MCP queda experimental y fuera de la garantía de compatibilidad.

## 2.x · Consolidar la coordinación

| Objetivo | Cómo demostrarlo |
|---|---|
| 2.1 · Sesiones resistentes | Ya hay pausa entre turnos y selección con /chats. Falta retomar una tarea desde su última fase segura tras interrumpirla, sin repetir operaciones confirmadas. |
| 2.2 · Contexto confiable | Consultar el origen de cada recuerdo, deshacer un resumen y avisar qué quedó fuera. Comprobar que el historial completo sigue disponible. |
| 2.3 · Trabajo paralelo | Ampliar las propuestas en paralelo a copias o ramas por agente. Provocar conflictos y aprobar una vista conjunta antes de integrar. |
| 2.4 · Evaluación | Comparar modelos sobre los mismos proyectos y regresiones. Publicar metodología, tiempos, fallos y resultados reales separados de fallos inducidos. |
| 2.5 · Modelos y recursos | Asignar tareas por presupuesto, memoria y latencia. Comprobar que ningún contexto sale antes de aceptar el destino. |
| 2.6 · Diagnóstico | Identificar agente, permisos, recursos, cambios, errores recuperables y deshacer desde la consola. |

## 3.x · Proyectos reales

| Objetivo | Cómo demostrarlo |
|---|---|
| 3.0 · Base estable | Documentar compatibilidad y validar migración reversible, instalación limpia y recuperación del orquestador. |
| 3.1 · Índice local | Actualizar símbolos, dependencias y referencias tras cambios y mostrar la fuente. |
| 3.2 · Adaptadores | Detectar herramientas de Python, TypeScript, Rust y Go. Pedir permiso para instalar o ejecutar. |
| 3.3 · Extensiones | Probar contratos versionados, permisos por operación, aislamiento y desconexión segura de plugins y MCP cuando se autorice. |
| 3.4 · Privacidad | Verificar exclusiones de secretos, registros mínimos y tratamiento de archivos y respuestas como datos no confiables. |
| 3.5 · Rendimiento | Medir RAM, CPU, GPU y latencia en Apple Silicon y adaptar concurrencia con opción de agente único. |
| 3.6 · Distribución | Repetir instalación, actualización y retiro en distintos equipos. Evaluar otros sistemas solo si hay capacidad de mantenerlos. |

## 4.x · Flujos complejos

| Objetivo | Cómo demostrarlo |
|---|---|
| 4.0 · Multiproyecto | Aislar permisos por carpeta y revisar cada conjunto de cambios y sus dependencias. |
| 4.1 · Flujos reutilizables | Editar, revisar y cancelar plantillas de investigación, implementación y verificación. |
| 4.2 · Automatización opcional | Limitar tiempo y alcance de trabajos aislados activados por el usuario y detenerse ante acciones nuevas. |
| 4.3 · Colaboración opcional | Exportar planes y diffs elegidos sin enviar repositorios ni historiales automáticamente. |
| 4.4 · Comunidad | Validar accesibilidad de terminal, guías sin conexión y ejemplos de mantenimiento de extensiones. |
| 4.5 · Preparación | Completar pruebas prolongadas en diferentes equipos, auditar límites y documentar recuperación y problemas conocidos. |

## 5.0 · Madurez

Validar en proyectos reales la consola local, la coordinación de agentes y las extensiones con límites verificables y cambios reversibles. Revisar los resultados de cada etapa antes de decidir la publicación.
