# Autopsia de las sesiones: 1 (ensayo), 2, 3 y 4 de diciembre de 2026

Cada operación recorrida del resultado hacia atrás (dinero, salida, entrada, control de riesgo, tamaño, plan, señal, datos),
con las pruebas que deja el bot en cada paso, las órdenes de Alpaca paper y las cotizaciones del mercado en cada instante.
Las tablas las genera `tools/autopsy.py` y el resto de cifras se han copiado de su salida. Son 12 operaciones reales: sirven para revisar la
tubería y apuntar hipótesis, no para juzgar la regla. Lo que decide el test es `docs/criterio-test.md`.

Cómo leer las tablas: "porcentaje del riesgo" compara lo ganado o perdido con lo que la operación aceptaba perder si saltaba la
parada (-100 % es perderlo todo, +200 % es llegar al objetivo). Alpaca lo mide sobre el riesgo del precio real de entrada y el
simulador sobre el planeado, por eso un objetivo puede dar +238 % en Alpaca y +200 % en el simulador. Horas de Nueva York.

## Conjunto (12 operaciones reales)
- Alpaca +121,80 $; simulador +157,09 $. 6 de 12 en positivo. Salidas: 4 por objetivo, 3 por parada, 5 por cierre de las 15:55.
- Media por operación: +29 % del riesgo.
- Los 35,29 $ de diferencia con el simulador: 27,01 $ al entrar y 8,28 $ al salir.
- Los 27,01 $ de la entrada, partidos con las cotizaciones reales: 14,46 $ es lo que se movió el precio mientras el bot esperaba
  la vela y enviaba la orden; 10,59 $ es comprar al precio de venta (media horquilla); 2,88 $ se movió durante el propio relleno;
  -0,91 $ es la diferencia entre el cierre de Yahoo y el mercado en ese segundo.
- Espera entre el cierre de la vela de señal y el relleno: de 16 a 74 s (mediana 38 s). De eso, el bot gasta de 2 a 8 s entre
  decidir y enviar; el resto es esperar a que Yahoo muestre la vela y a la siguiente pasada (cada 60 s).
- Tasas de venta cobradas por Alpaca: 0,73 $ (faltan las del 4 de diciembre).

## Día a día
### 1 de diciembre (ensayo, no cuenta para el test)
Solo simulado: -39,25 $.

| Valor | Entrada | Acciones | Salida | Alpaca | Simulador | Desliz. entrada | Retraso | Estuvo del objetivo |
|---|---|---|---|---|---|---|---|---|
| GOOGL | 09:50 | 12 | cierre 15:55 | - | +31 % (+7,80 $) | - | - | 87 % |
| META | 09:50 | 5 | cierre 15:55 | - | +108 % (+35,69 $) | - | - | 79 % |
| TSLA | 09:55 | 8 | parada | - | -100 % (-34,48 $) | - | - | 6 % |
| NVDA | 10:00 | 19 | parada | - | -100 % (-48,26 $) | - | - | 1 % |

Sin entrada: ORCL (mejor cierre -1,21 $ frente al máximo del rango).

### 2 de diciembre
Alpaca -58,70 $, simulador -38,77 $, tasas -0,36 $. Riesgo planeado sumado 149,94 $. Pico de capital en uso: 13041,24 $ en 4 posiciones (presupuesto declarado 5000 $).

| Valor | Entrada | Acciones | Salida | Alpaca | Simulador | Desliz. entrada | Retraso | Estuvo del objetivo |
|---|---|---|---|---|---|---|---|---|
| AMD | 09:50 | 6 | parada | -101 % (-50,09 $) | -100 % (-47,46 $) | +0,38 $ | 33 s | 27 % |
| JPM | 09:50 | 11 | parada | -102 % (-21,45 $) | -100 % (-21,01 $) | +0,01 $ | 29 s | 45 % |
| COST | 10:00 | 3 | objetivo | +173 % (+18,58 $) | +200 % (+19,50 $) | +0,33 $ | 28 s | 104 % |
| TSLA | 10:15 | 8 | cierre 15:55 | +60 % (+19,76 $) | +111 % (+30,60 $) | +0,71 $ | 37 s | 81 % |
| ORCL | 14:50 | 34 | cierre 15:55 | -56 % (-25,50 $) | -46 % (-20,40 $) | +0,04 $ | 38 s | 8 % |

Sin entrada: GOOGL (mejor cierre -3,73 $ frente al máximo del rango); META (mejor cierre -8,08 $ frente al máximo del rango); NFLX (mejor cierre -0,78 $ frente al máximo del rango); NVDA (mejor cierre -0,02 $ frente al máximo del rango); XOM (mejor cierre -0,81 $ frente al máximo del rango).

### 3 de diciembre
Alpaca +197,40 $, simulador +203,90 $, tasas -0,37 $. Riesgo planeado sumado 189,60 $. Pico de capital en uso: 17085,09 $ en 5 posiciones (presupuesto declarado 5000 $).

| Valor | Entrada | Acciones | Salida | Alpaca | Simulador | Desliz. entrada | Retraso | Estuvo del objetivo |
|---|---|---|---|---|---|---|---|---|
| COST | 09:50 | 3 | cierre 15:55 | -72 % (-22,59 $) | -68 % (-20,04 $) | +0,70 $ | 74 s | 21 % |
| TSLA | 09:50 | 8 | objetivo | +158 % (+36,16 $) | +200 % (+39,20 $) | +0,41 $ | 70 s | 123 % |
| AMD | 10:20 | 7 | objetivo | +238 % (+98,49 $) | +200 % (+93,24 $) | -0,75 $ | 44 s | 101 % |
| NVDA | 10:55 | 22 | cierre 15:55 | +6 % (+3,15 $) | +7 % (+3,30 $) | +0,23 $ | 28 s | 48 % |
| ORCL | 11:00 | 35 | objetivo | +161 % (+82,19 $) | +200 % (+88,20 $) | +0,20 $ | 56 s | 103 % |
| GOOGL | 11:05 | 12 | bloqueada (límite diario) | - | hipotético -8 % (-1,26 $) | - | - | - |
| JPM | 11:10 | 11 | bloqueada (límite diario) | - | hipotético +6 % (+1,43 $) | - | - | - |

Sin entrada: META (mejor cierre -0,80 $ frente al máximo del rango); NFLX (mejor cierre -0,38 $ frente al máximo del rango); XOM (mejor cierre -0,42 $ frente al máximo del rango).

### 4 de diciembre
Alpaca -16,90 $, simulador -8,04 $, tasas aún sin apuntar. Riesgo planeado sumado 28,28 $. Pico de capital en uso: 7073,15 $ en 2 posiciones (presupuesto declarado 5000 $).

| Valor | Entrada | Acciones | Salida | Alpaca | Simulador | Desliz. entrada | Retraso | Estuvo del objetivo |
|---|---|---|---|---|---|---|---|---|
| COST | 10:15 | 3 | parada | -105 % (-14,37 $) | -100 % (-10,80 $) | +0,97 $ | 16 s | 74 % |
| XOM | 11:00 | 23 | cierre 15:55 | -13 % (-2,53 $) | +16 % (+2,76 $) | +0,07 $ | 69 s | 32 % |

Sin entrada: AMD (mejor cierre -9,55 $ frente al máximo del rango); GOOGL (mejor cierre -5,16 $ frente al máximo del rango); JPM (mejor cierre -2,43 $ frente al máximo del rango); META (mejor cierre -13,07 $ frente al máximo del rango); NFLX (mejor cierre -0,63 $ frente al máximo del rango); NVDA (mejor cierre -1,55 $ frente al máximo del rango); ORCL (mejor cierre -2,00 $ frente al máximo del rango); TSLA (mejor cierre -9,00 $ frente al máximo del rango).

"Estuvo del objetivo" es la parte del camino entre la entrada y el objetivo que llegó a recorrer el precio mientras la
operación estuvo abierta. Las bloqueadas son hipotéticas: lo que habría dado la misma regla, no una operación.

## Hallazgos de proceso (el bot no hace lo que se espera de él)
1. **El cierre de las 15:55 llega siempre tarde.** Las 5 posiciones abiertas a las 15:55 (TSLA y ORCL el 2, COST y NVDA el 3,
   XOM el 4) se vendieron entre 76 y 107 s tarde. El bot cancela las órdenes de salida y 1 s después intenta vender; la orden
   de objetivo tarda de 12 a 21 s en cancelarse, Alpaca rechaza la venta y no se reintenta hasta la pasada siguiente. Durante
   ese minuto la posición está abierta sin parada. Efecto en dinero: 9,02 $ en contra en total (3 veces peor, 2 mejor).
2. **El presupuesto de 5.000 $ vale para cada operación, no para el conjunto.** Cada operación se dimensiona como si fuera la
   única. Capital en uso a la vez: 13.041 $ el 2, 17.085 $ el 3, 7.073 $ el 4. La cuenta paper (100.000 $) lo admite; una cuenta
   de 5.000 $ sin crédito solo admitiría una posición a la vez. Los +121,80 $ no son el resultado de una cuenta de 5.000 $.
   Lo que sí se aplica al conjunto: 5 operaciones y 250 $ de riesgo sumado al día.
3. **El tope de 50 $ por operación se mide con el precio planeado.** Con el relleno real, el riesgo pasó del tope en NVDA
   (54,92 $) y ORCL (51,05 $) el 3 de diciembre, y la pérdida real lo superó en AMD el 2 (-50,09 $).
4. **Yahoo corrigió una vela después de la decisión.** NVDA, 3 de diciembre: mínimo del rango 146,10 $ al decidir, 146,18 $
   hoy. La parada habría cambiado 4 céntimos.

## Hipótesis para después del test (12 casos no demuestran nada)
- **Rupturas de céntimos.** En 4 de 12 la vela cerró 5 céntimos o menos por encima del máximo del rango (COST el 2 y XOM el 4
  por 2 céntimos, TSLA el 3 por 3, ORCL el 2 por 5): 2 ganaron y 2 perdieron. NVDA se quedó a 2 céntimos de entrar el 2. Con
  esos márgenes decide la fuente de datos (con el feed de pago, COST del 2 habría dado señal 20 minutos después).
- **Tamaño desigual en dólares.** Riesgo planeado de 9,75 a 49,94 $. En 9 de 12 decide el tope de posición, no el de pérdida:
  el resultado lo dominan los valores con la parada lejos (AMD y ORCL: 180,68 de los 197,40 $ del día 3).
- **Entradas tardías.** ORCL entró el 2 a las 14:50; la máquina del tiempo le daba un 0,3 % de llegar al objetivo.
- **La máquina del tiempo como filtro.** Se inclinaba hacia la parada en 7 de 12: 4 perdieron, 1 quedó en casi cero y 2 fueron
  los dos mayores beneficios. Solo informa; no frena.
- **Coste de la espera.** El precio se movió en contra en 9 de 12 entradas: 14,46 $ en total, y 20,97 $ sin contar AMD del 3
  (93 céntimos a favor). La horquilla pesa sobre todo
  en COST (cerca de 1 $ entre compra y venta, 3 acciones).
- **Dependencia del día.** Solo compra: +197,40 $ el día que el mercado subió, -16,90 $ el día que bajó (8 de 10 valores sin
  entrada), -58,70 $ el día plano.
- **Límite de 5 por orden de llegada.** El 3 se llenó a las 11:00; GOOGL y JPM quedaron fuera y habrían dado -1,26 y +1,43 $.

## Qué se ha tocado y qué no
El hallazgo 1 (cierre de las 15:55) se arregló el 5 de diciembre por orden del dueño del proyecto: ver
`docs/excepcion-2026-12-05.md`. El resto no se ha aplicado: está como propuestas en `docs/pendiente.md`, toca `forward/` y solo
se hace con orden expresa. Las hipótesis cambiarían la regla: serían un test nuevo.

## Cómo repetirlo tras cada sesión
1. Foto de los datos del volumen, las órdenes de Alpaca y las velas a una carpeta fuera del repo (lleva datos de la cuenta).
2. `python3 tools/autopsy.py build FOTO SALIDA.json` (sale con error si alguna comprobación no cuadra, y dice cuál).
3. `python3 tools/autopsy.py report SALIDA.json` para las tablas y `page SALIDA.json tools/autopsy_page.html` para la página.
