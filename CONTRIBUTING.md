# Colaborar con Continuum Code

Para desarrollar necesitas macOS, Python 3.12 o posterior, Git y Node con soporte para `--test-isolation=none`. La aplicación y las pruebas de unidad usan la biblioteca estándar de Python.

1. Crea una rama para un cambio concreto. Incluye una prueba que reproduzca el problema y actualiza el changelog si cambia la experiencia del usuario.
2. Ejecuta `python3 verify.py` desde la raíz. Usa una cuenta temporal para validar el instalador y no necesita generar respuestas con un modelo. Algunos casos consultan metadatos del servicio local si está disponible.
3. Para los recorridos opcionales con Qwen en LM Studio, instala `pexpect` en un entorno de desarrollo. Ejecuta `python3 acceptance.py /ruta/a/un/laboratorio` con una carpeta de pruebas existente. Se usan subcarpetas temporales. El modo `--carrito` requiere un ejercicio adicional externo al repositorio.
   Para comprobar MCP ejecuta `python3 acceptance_mcp.py /ruta/a/un/laboratorio`. Comprueba el servidor incluido, el bloqueo de escritura y Ctrl+C con un servidor lento. Añade `--qwen` para consultar a Qwen3.5-9B en LM Studio. Los dos recorridos usan pexpect y carpetas temporales.
4. Genera un paquete local con `python3 package_macos.py`. Desde `dist`, comprueba la integridad con `shasum -a 256 -c SHA256SUMS.txt`.
5. Describe qué cambió, cómo lo probaste y cualquier límite conocido. No adjuntes modelos, credenciales, rutas personales, historiales o registros de uso.

El ejemplo de tienda tiene un fallo deliberado. La batería principal se ejecuta desde la raíz. No corrijas el ejercicio como parte de otro cambio. Para problemas sensibles consulta [SECURITY.md](SECURITY.md).

## Revisión previa a una distribución

- Ejecuta la verificación en las versiones de Python admitidas y en una Mac distinta de la de desarrollo. Prueba también un usuario sin configuración previa.
- Comprueba ambos modos de escritura y la recuperación de una propuesta después de reiniciar.
- Revisa el contenido del ZIP y los permisos de publicación. Generar el ZIP no crea una versión en GitHub.
