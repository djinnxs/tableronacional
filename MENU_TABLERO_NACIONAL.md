# Guía del menú — Tablero Nacional

**Para quién es esta guía:** dirección, referentes y usuarios del Tablero Nacional.
**Qué explica:** qué hace cada hoja del menú, para qué sirve, cómo se usa y qué precauciones tener al leer sus resultados.

> Esta guía documenta **solo las hojas visibles del menú**. No describe hojas internas, pruebas ni archivos de soporte.

---

## 1. Cómo se navega el tablero

El menú lateral izquierdo reúne las hojas de trabajo. Cada hoja responde a una pregunta distinta:

| Hoja | Pregunta que responde | Cuándo usarla |
|---|---|---|
| **home** | ¿Cuál es la situación general y dónde se concentran los casos? | Primera mirada del día o de la reunión. |
| **Curva Epidemiológica** | ¿Cómo evolucionó un evento semana a semana en un año? | Ver la forma de un brote o de una temporada. |
| **Comparativa Anual** | ¿Este año es peor o mejor que los anteriores en la misma semana? | Comparar magnitud entre años. |
| **Mapa de Calor** | ¿En qué provincias y semanas se concentra la tasa más alta? | Detectar focos geográficos y momentos de subida. |
| **Velocidad y Alertas** | ¿Qué eventos están creciendo rápido ahora? | Alerta temprana semanal. |
| **EpiRumores** | ¿De qué se está hablando en los medios antes de la notificación oficial? | Vigilancia basada en eventos y rumores. |
| **Calidad SNVS** | ¿El dato es confiable o hay sub-notificación? | Antes de concluir que un evento bajó. |
| **Sindémica** | ¿Qué eventos se mueven juntos en tiempo y lugar? | Generar hipótesis de causas compartidas. |
| **Anomalías Complejas** | ¿Hay excesos o silencios que se salen de lo esperado? | Detección estadística de anomalías. |
| **Red Espacial** | ¿Qué provincias son nodos críticos y hacia dónde se difunde? | Priorizar vigilancia y preparación. |
| **EpInvestiga** | ¿Quién es una persona o empresa y qué datos públicos hay? | Verificación de identidad y antecedentes. |
| **Presentación** | ¿Cómo mostrar el tablero en pantalla grande sin manipularlo? | Sala de situación o pantalla de espera. |
| **Geno** | ¿Qué variantes de SARS-CoV-2 circulan y qué gravedad tienen? | Vigilancia genómica nacional. |
| **GenoProv** | ¿Cómo están la cobertura, la latencia y los linajes por provincia? | Gestión y calidad de la vigilancia genómica. |

**Regla de oro:** el tablero muestra **notificaciones**, no necesariamente casos reales. Una caída de casos puede ser una mejora epidemiológica o una caída de la notificación. Por eso existe la hoja **Calidad SNVS**.

---

## 2. home — Situación nacional y provincial

**Para qué sirve:** es la portada. Muestra el mapa del país o de una provincia, los totales principales y la tabla por jurisdicción.

**Cómo se usa:**
1. En la barra lateral elegir **Año**, **Semanas**, **Eventos** y **Jurisdicción**.
2. Elegir la **Métrica Visual**: “Casos” o “Tasas (cada 100k hab.)”.
3. Hacer clic en una provincia del mapa para entrar a su detalle.
4. Usar **“Volver a Vista Nacional”** para regresar.
5. Opcional: tildar **“Mostrar gráfico”** para ver el ranking de eventos detectados.
6. Descargar la tabla en **CSV** o **Excel**.

**Qué muestra:**
- Casos totales, población estimada y tasa general.
- Mapa coroplético con la intensidad de casos o tasas.
- Tabla por jurisdicción ordenada por tasa, con colores.
- Los 10 eventos más frecuentes de la selección.

**Qué hacer con el resultado:** usar la tabla ordenada por tasa para ver dónde la carga relativa es mayor; entrar a la provincia con clic para revisar sus departamentos.

**Cautelas:**
- La tasa usa población proyectada; en provincias chicas un caso puede mover mucho la tasa.
- La provincia “Sin Datos” se excluye de la lista para no ensuciar el menú.
- El mapa y la tabla reflejan la selección de filtros; si no hay datos, aparece un aviso.

---

## 3. Curva Epidemiológica

**Para qué sirve:** ver la evolución semanal de uno o de todos los eventos durante un año.

**Cómo se usa:**
1. Elegir **Año** y **Evento** en la barra lateral. “Todos” agrupa todos los eventos.
2. Leer la curva de casos por semana epidemiológica.
3. Revisar la tabla inferior: total por semana o desglose por evento.
4. Descargar **CSV** o **Excel**.

**Qué muestra:** una línea con los casos por semana, con las semanas 1 a 52/53 completas (las semanas sin datos aparecen en cero). Para el año en curso, la serie se corta en la **semana actual menos 2** para no mostrar datos incompletos por retraso de notificación.

**Qué hacer con el resultado:** identificar el momento de subida, el pico y la bajada; comparar la forma con la de otro año en la hoja **Comparativa Anual**.

**Cautelas:**
- Las últimas dos semanas se ocultan a propósito: todavía están entrando notificaciones.
- Un cero puede significar “no se notificó”, no “no hubo casos”.
- La fecha usada es la de **registro clínico**, no la de inicio de síntomas.

---

## 4. Comparativa Anual

**Para qué sirve:** comparar un mismo evento entre varios años, en la misma semana epidemiológica o como serie continua.

**Cómo se usa:**
1. Elegir uno o varios **Años**.
2. Elegir un **Evento**.
3. Elegir **Tipo de Gráfico**: Líneas, Apilado o Área.
4. Elegir **Modo de Visualización**:
   - *Comparativa (Superpuesta):* cada año es una línea sobre las mismas semanas.
   - *Serie Temporal (Continua):* los años se encadenan uno detrás de otro.
5. Revisar la **Matriz Comparativa** (semanas × años) o los **Datos Detallados**.
6. Descargar **CSV** o **Excel**.

**Qué muestra:** la magnitud del año actual contra años previos para el mismo evento y la misma altura del calendario.

**Qué hacer con el resultado:** responder “¿estamos por encima o por debajo de lo habitual para esta época?”. Es la comparación correcta, en lugar de comparar años completos contra años en curso.

**Cautelas:**
- Solo se compara un evento por vez.
- Los años con datos incompletos pueden verse artificialmente bajos.
- La comparación es descriptiva: no prueba que una diferencia se deba a una causa.

---

## 5. Mapa de Calor

**Para qué sirve:** ver de un vistazo en qué provincias y en qué semanas se concentra la tasa más alta de un evento.

**Cómo se usa:**
1. Elegir **Año** y **Evento**.
2. Leer el mapa de calor: filas = provincias, columnas = semanas, color = tasa cada 100.000 habitantes.
3. Pasar el cursor para ver el valor exacto.

**Qué muestra:** una grilla provincia × semana. Los colores más intensos indican mayor tasa relativa.

**Qué hacer con el resultado:** detectar focos persistentes, semanas de aumento simultáneo en varias provincias y provincias que se adelantan o se atrasan respecto del resto.

**Cautelas:**
- Es una **tasa**, no un número absoluto: una provincia con poca población puede verse muy intensa con pocos casos.
- Las celdas vacías o en cero pueden ser falta de notificación.
- No reemplaza el análisis por departamento; para eso usar la vista provincial de **home**.

---

## 6. Velocidad y Alertas

**Para qué sirve:** detectar rápido qué eventos están acelerando, comparando la semana actual con la anterior.

**Cómo se usa:**
1. Abrir la hoja; no requiere filtros.
2. Leer la tabla **Estado por Evento**: casos de la semana actual, casos de la semana previa, variación y crecimiento porcentual.
3. Revisar el aviso rojo de **ALERTAS DE CRECIMIENTO (>20%)**.

**Qué muestra:** la comparación entre la **semana actual menos 2** y la **semana actual menos 3** del año en curso. Se usa ese par de semanas por el retraso normal de notificación.

**Qué hacer con el resultado:** si un evento crece más de 20%, verificar con la hoja **Calidad SNVS** si el aumento es real o es un artefacto de carga de datos; después revisar **EpiRumores** y **Anomalías Complejas**.

**Cautelas:**
- Una sola semana puede ser muy volátil; un brote pequeño puede dar un porcentaje enorme.
- Si no hay datos suficientes para esas semanas, la hoja muestra un error y no inventa resultados.
- La alerta es una señal para mirar, no un diagnóstico.

---

## 7. EpiRumores

**Para qué sirve:** vigilar rumores y noticias de salud en medios antes de que exista una notificación formal. Es vigilancia basada en eventos (EBS).

**Cómo se usa:**
1. Elegir el **filtro territorial**: Toda Argentina o una provincia. También se puede hacer clic en el mapa.
2. Elegir la **antigüedad**: últimas 48 horas, última semana o último mes.
3. Presionar **“Iniciar Rastreo Global”**.
4. Leer las noticias encontradas, el mapa y la tabla de resultados.
5. Descargar los resultados si se necesitan.

**Qué muestra:** noticias de Google News Argentina sobre más de 120 eventos bajo vigilancia (respiratorios, vectoriales, intoxicaciones, brotes, alertas sanitarias), ubicadas en el mapa cuando se puede inferir la provincia.

**Qué hacer con el resultado:** usar la noticia como **pista** para preguntar al referente provincial o buscar la confirmación oficial. No reemplaza el dato del SNVS.

**Cautelas:**
- Una noticia puede ser un caso aislado, una opinión o un error.
- Puede haber duplicados y falsos positivos.
- La hoja no mide incidencia ni gravedad; mide circulación de información.
- Si el rastreo falla, muestra un mensaje de error y no resultados inventados.

---

## 8. Calidad SNVS

**Para qué sirve:** auditar la calidad y el sesgo de la notificación **antes** de interpretar una caída o un silencio. Un silencio puede ser sub-notificación, no una mejora epidemiológica.

**Cómo se usa:**
1. En la barra lateral elegir el **Evento a auditar** (“(Todos)” o uno puntual).
2. Elegir el **Rango de años**.
3. Ajustar el umbral de **semanas consecutivas sin notificación** para la alerta de silencio (viene en 4).

**Sobre ese umbral (cómo usarlo):**

- Define cuántas semanas seguidas en cero hacen falta para que una provincia aparezca en la tabla como “silencio”. No modifica los datos: solo decide **qué aparece** y **con qué etiqueta**.
- **En 2:** aparece casi cualquier provincia con dos semanas sin casos. Detecta antes, pero genera muchas alertas por el retraso normal de notificación. Es para monitoreo temprano, no para sacar conclusiones.
- **En 4 (valor sugerido):** deja pasar el retraso habitual y marca silencios de un mes o más. Etiquetas: aviso 4–5 semanas, alerta 6–11, crítico 12 o más.
- **En 6:** solo muestra silencios largos. Hay menos falsas alarmas, pero se puede descubrir tarde una caída real de la notificación; además “crítico” recién aparece a las 18 semanas.
- El umbral actúa **solo en la pestaña Silencios**. El gráfico de abajo marca en rojo todas las semanas en cero sin importar el valor elegido.
- En la tabla aparecen solo jurisdicciones que en algún momento notificaron ese evento. Una provincia que nunca notificó no se muestra como silencio.

4. Recorrer las cinco pestañas:
   - **Completitud:** heatmap semana × año.
   - **ICN provincial:** índice de consistencia de notificación por provincia.
   - **CUSUM / Quiebres:** cambios estructurales en la serie; se puede ajustar sensibilidad (k) y umbral (h).
   - **Sub-notificación:** radar de provincias con notificación latente baja.
   - **Silencios:** eventos y provincias con ausencias inesperadas; permite descargar y ver la serie con los silencios marcados.

**Qué muestra:** patrones de carga incompleta, provincias que dejan de notificar, quiebres en la serie y silencios que no se explican por estacionalidad.

**Qué hacer con el resultado:** antes de decir “bajaron los casos”, revisar esta hoja. Si hay un silencio, contactar a la jurisdicción y aclarar si es falta de carga. Documentar la hipótesis.

**Cautelas:**
- Un silencio no prueba ausencia de enfermedad.
- Los quiebres pueden deberse a cambios de sistema, de personal o de definición del evento.
- El CUSUM y el ICN son herramientas de apoyo; requieren lectura epidemiológica.

---

## 9. Sindémica

**Para qué sirve:** estudiar cómo varios eventos interactúan en el tiempo y en el espacio. Busca señales con coherencia biológica, social y espacial, no correlaciones casuales.

**Cómo se usa:**
1. Elegir una **tríada conocida** (opcional) o seleccionar manualmente los **eventos**.
2. Elegir el **rango de años**.
3. Elegir **Nivel geográfico**: Nacional o Por Provincia.
4. Ajustar los **lags** (semanas de desfase) que se quieren explorar.
5. Recorrer las pestañas:
   - **Tendencias paralelas:** series normalizadas (Z-score).
   - **CCF cruzada:** correlación entre pares y desfase óptimo.
   - **Co-ocurrencia espacial:** score sindémico por provincia.
   - **Heatmap doble:** dos eventos comparados por provincia y año.
   - **Señales débiles:** pares con correlación por encima del umbral elegido; se pueden descargar.

**Qué muestra:** qué eventos suben y bajan juntos, con qué retraso y en qué provincias.

**Qué hacer con el resultado:** generar hipótesis para investigar (por ejemplo, causas ambientales o sociales compartidas) y priorizar estudios focalizados.

**Cautelas:**
- **Correlación no es causalidad.**
- Dos eventos pueden coincidir por estacionalidad o por un tercer factor.
- Al probar muchos pares, algunas correlaciones aparecen por azar; el umbral ayuda, pero no elimina el problema.
- Los resultados son exploratorios.

---

## 10. Anomalías Complejas

**Para qué sirve:** separar el ruido de notificación de la señal epidemiológica real. Reúne métodos de detección de excesos, estacionalidad, silencios y dispersión espacio-temporal.

**Cómo se usa:**
1. En la barra lateral elegir **Evento**, **Geografía** (Nacional o provincia), **Período histórico** y **Años de baseline** para Farrington.
2. Ajustar los **umbrales de alerta** (percentil 95 para nivel 1 y 99 para nivel 2).
3. Recorrer las pestañas:
   - **Farrington:** excesos respecto de lo esperado; permite exportar alertas.
   - **STL residuos:** separa tendencia, estacionalidad y ruido; incluye calendario de semanas de mayor riesgo.
   - **Silencios inesperados:** detecta ausencias donde se esperaban casos.
   - **IDET espacial:** índice de dispersión espacio-temporal.
   - **Panel de alertas:** resume todos los eventos activos en la ventana elegida; se puede descargar.

**Qué muestra:** semanas y lugares que se apartan de lo esperado, tanto por exceso como por defecto.

**Qué hacer con el resultado:** usar el panel de alertas como lista de prioridades para la semana; verificar cada alerta con la jurisdicción y con **Calidad SNVS**.

**Cautelas:**
- Una alerta estadística no es un brote confirmado.
- Con números chicos los métodos son inestables.
- Los cambios de notificación pueden generar falsos positivos y falsos negativos.
- Farrington y STL requieren suficiente historia; si no la hay, el resultado es débil.

---

## 11. Red Espacial

**Para qué sirve:** tratar a las provincias como nodos de una red de transmisión y estimar qué nodos son críticos y hacia dónde podría difundirse un evento.

**Cómo se usa:**
1. Elegir **Evento**, **Período**, **Umbral mínimo |r| para arista** y **Lag espacial máximo**.
2. Recorrer las pestañas:
   - **Grafo de red:** provincias conectadas según correlación histórica.
   - **Lag espacial:** quién precede a quién entre dos provincias.
   - **Moran & LISA:** autocorrelación espacial global y local por año.
   - **Centralidad:** nodos críticos de la red.
   - **Difusión:** simulación con provincia de origen, casos iniciales, semanas y tasa de difusión; requiere presionar **“Ejecutar simulación”**.

**Qué muestra:** estructura de asociación entre provincias, retrasos temporales y provincias con mayor centralidad. La simulación ilustra escenarios de propagación.

**Qué hacer con el resultado:** priorizar vigilancia en nodos centrales y revisar rutas probables de difusión para preparar respuesta.

**Cautelas:**
- La red se basa en **correlación histórica**, no en movilidad real de personas.
- La simulación es un ejercicio ilustrativo, no una predicción.
- Moran y LISA dependen de la definición de vecindad y del año elegido.
- Con pocos casos, las correlaciones son inestables.

---

## 12. EpInvestiga (Epi-Seek)

**Para qué sirve:** buscar y ordenar información pública sobre una persona o empresa a partir de un nombre, DNI, CUIT, usuario, correo o teléfono.

**Cómo se usa:**
1. Escribir el dato en el buscador.
2. Presionar **“Ejecutar análisis profundo”**.
3. Recorrer las pestañas:
   - **Mapa de trayectoria** y **Timeline:** actividad geográfica y temporal.
   - **Desplazamientos:** velocidad y coherencia de los movimientos.
   - **Identidad:** datos de CuitOnline, ARCA/Arcadb y BCRA (situación IVA, monotributo, ganancias, actividad, empleador, deudas y cheques rechazados).
   - **iNaturalist** y **GBIF:** observaciones y registros de biodiversidad asociados.
   - **Enlaces OSINT:** enlaces de investigación generados.
   - **Wayback:** perfiles y páginas archivadas.
   - **Informe:** resumen descargable en Markdown y datos GPS en CSV.

**Qué muestra:** un informe consolidado con las coincidencias encontradas y la fuente de cada dato. Cuando no hay información, muestra **“Sin dato”** o un aviso, en lugar de inventarla.

**Qué hacer con el resultado:** usar el informe como punto de partida para verificar identidad, actividad económica o antecedentes financieros públicos. Guardar la fuente y la fecha de consulta.

**Cautelas:**
- Son **datos públicos**, pero pueden estar desactualizados o incompletos.
- **No hay domicilio de personas físicas** en fuentes públicas automatizables; el sistema lo informa explícitamente.
- Un DNI o nombre puede coincidir con varias personas: no atribuir datos sin verificar.
- Usar solo para fines legítimos y con base legal; no es una herramienta de vigilancia masiva.
- No sirve para diagnóstico clínico ni para tomar decisiones sobre una persona sin verificación humana.

---

## 13. Presentación

**Para qué sirve:** mostrar el tablero en una pantalla grande sin que nadie tenga que tocar la computadora.

**Cómo se usa:**
1. Abrir la hoja **Presentación**.
2. La barra lateral se oculta automáticamente.
3. El sistema muestra la situación nacional del año en curso y **rota solo** entre los eventos cada pocos segundos.
4. Usar **“Salir”** para volver a la navegación normal.

**Qué muestra:** mapa nacional, indicadores y el evento que va rotando, con la semana epidemiológica actual.

**Qué hacer con el resultado:** dejarla fija en una sala de situación, oficina o pantalla de espera para que el equipo vea el panorama general sin manipular filtros.

**Cautelas:**
- No permite elegir evento ni provincia: es una vista automática.
- Usa el año en curso; si la base no tiene datos del año, muestra un aviso.
- No reemplaza el análisis detallado de las otras hojas.

---

## 14. Geno — Vigilancia genómica nacional

**Para qué sirve:** analizar la circulación de linajes de SARS-CoV-2, su gravedad, la vacunación y la distribución geográfica y temporal.

**Cómo se usa:**
1. En la barra lateral elegir **Provincia**, **Departamento**, **Linaje**, **Clasificación manual**, **Éxito de secuenciación**, **Sexo** y **Grupo etario**.
2. Elegir el **rango de años y semanas** en los selectores superiores.
3. Recorrer las diez pestañas:
   - **Descriptivos:** perfil demográfico, éxito y fallos de secuenciación, clasificación de variantes.
   - **Linajes:** evolución temporal, transiciones, distribución y dominancia por provincia, nuevas variantes, diversidad.
   - **Gravedad:** indicadores por linaje, odds ratio de hospitalización, gravedad por edad y comorbilidades.
   - **Vacunación:** cobertura por linaje, tipos de vacuna, efectividad contra hospitalización, tiempo desde la última dosis.
   - **Geográfico:** mapas por provincia y departamento, top de departamentos, importación de variantes.
   - **Temporal:** serie de casos secuenciados, velocidad de reemplazo y estacionalidad.
   - **Correlaciones:** matriz de correlación entre variables.
   - **Alertas:** señales de vigilancia.
   - **Reporte:** resumen para lectura.
   - **Exportar:** descargas.

**Qué muestra:** qué linajes circulan, cómo cambian en el tiempo, en qué provincias y qué asociación tienen con hospitalización, gravedad y vacunación.

**Qué hacer con el resultado:** detectar linajes emergentes, evaluar velocidad de reemplazo y revisar si la gravedad cambió. Usar el reporte para reuniones y la exportación para análisis propios.

**Cautelas:**
- La muestra secuenciada **no es representativa** de todos los casos: depende de la estrategia de muestreo.
- Los datos de gravedad y vacunación pueden faltar; “Sin dato” no significa “sin riesgo”.
- Las asociaciones son observacionales; no prueban causalidad.
- La comparación entre provincias puede estar afectada por distinta capacidad de secuenciación.

---

## 15. GenoProv — Genómica por provincia

**Para qué sirve:** mirar la vigilancia genómica desde la gestión provincial: cobertura, latencia, calidad y linajes.

**Cómo se usa:**
1. En la barra lateral elegir **Años**, **rango de semanas**, **Provincia**, **Departamento**, **Linaje**, **Estado de secuenciación**, **Sexo** y **Grupo etario**.
2. Elegir la **variable del mapa/ranking**.
3. Recorrer la página:
   - **Resumen por provincia** y **cobertura con denominador externo**.
   - **Distribución espacial** y detalle por departamento.
   - **Mapas de calor** provincia × semana.
   - **Evolución de linajes** (top 8 + Otros) y **linaje × provincia**.
   - **Linaje dominante**, **diversidad de Shannon** y **nuevas variantes** de las últimas dos semanas.
   - **Fallos de secuenciación** por provincia y motivo.
   - **Tasa de éxito** en el tiempo y **auditoría de completitud** de fechas y latencias.
   - **Desenlaces clínicos y estado vacunal**.
   - **Exportación** del resumen semanal por provincia y de los datos filtrados.

**Qué muestra:** cuánto se secuencia en relación con el total de casos, cuánto tarda la información, qué linajes predominan y dónde hay fallos o datos incompletos.

**Qué hacer con el resultado:** identificar provincias con baja cobertura o alta latencia, revisar la calidad de las fechas y priorizar apoyo técnico. El resumen semanal por provincia está pensado para cruzarlo con las bases de `epitools`.

**Cautelas:**
- La cobertura depende del denominador elegido; comparar provincias sin mirar el denominador puede engañar.
- Una latencia alta puede reflejar demora administrativa, no biológica.
- Los fallos de secuenciación no son casos negativos.
- “Sin dato” en desenlaces clínicos o vacunación no equivale a “sin evento”.

---

## 16. Límites generales de los datos

Estos límites aplican a casi todas las hojas y conviene tenerlos presentes al presentar resultados:

1. **Es notificación, no incidencia real.** Un caso aparece cuando se registra, no cuando ocurrió.
2. **Las últimas dos semanas están incompletas.** Por eso varias hojas cortan en la semana actual menos 2.
3. **La fecha es de registro clínico.** No es la fecha de inicio de síntomas.
4. **Faltan variables clave en la base nacional.** No hay muertes, internación, sexo de los casos, fecha del evento, localidad, genómica ni vacunación en la base semanal. Cuando corresponde, el tablero muestra **“Sin dato”** o un aviso; eso **no significa cero**.
5. **Las tasas usan población proyectada.** En jurisdicciones pequeñas, pocos casos mueven mucho la tasa.
6. **Los métodos estadísticos generan señales, no certezas.** Farrington, CUSUM, Moran, CCF y los índices de diversidad son apoyo para la decisión; siempre requieren verificación epidemiológica.
7. **Las asociaciones no son causalidad.** El tablero es observacional y descriptivo.
8. **Los datos personales de EpInvestiga son públicos pero sensibles.** Verificar identidad antes de atribuir cualquier dato y usar la herramienta con fines legítimos.

---

## 17. Glosario mínimo

- **SE (semana epidemiológica):** semana de referencia usada en vigilancia; la semana 1 es la que contiene el primer jueves del año.
- **Evento:** enfermedad o condición bajo vigilancia (por ejemplo, bronquiolitis, diarrea, neumonía, influenza).
- **Tasa cada 100.000:** casos divididos por población y multiplicados por 100.000; permite comparar jurisdicciones de distinto tamaño.
- **Notificación:** registro de un caso en el sistema de vigilancia.
- **Sub-notificación:** casos que existen pero no se registran.
- **Silencio epidemiológico:** período en que se esperaban casos y no se notificaron.
- **CUSUM:** método que detecta cambios sostenidos en una serie.
- **Farrington:** método que compara los casos observados con los esperados según historia y estacionalidad.
- **STL:** descomposición de una serie en tendencia, estacionalidad y ruido.
- **CCF:** correlación cruzada; mide si un evento se adelanta o atrasa respecto de otro.
- **Moran / LISA:** medidas de autocorrelación espacial (global y local).
- **Linaje:** variante genética de un virus.
- **Latencia:** tiempo entre el evento y la disponibilidad del dato.
- **OSINT:** información obtenida de fuentes públicas.

---

*Documento de apoyo para el uso del Tablero Nacional. No reemplaza los protocolos epidemiológicos ni la verificación con las jurisdicciones.*
