# Configuración global de git de los repos de prueba: el mantenimiento automático se espera en vez de quedar en segundo
# plano, donde escribiría en la carpeta temporal mientras se borra. No se desactiva: eso taparía lo que comprueban los
# tests de `NO_MAINTENANCE`.
FOREGROUND_MAINTENANCE = "[maintenance]\n\tautoDetach = false\n[gc]\n\tautoDetach = false\n"
