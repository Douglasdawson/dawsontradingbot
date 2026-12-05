# Datos de Yahoo frente a Alpaca, y deslizamiento real (3 sesiones: 2, 3 y 4 de diciembre de 2026)

El bot decide con velas de 5 minutos de Yahoo (gratis, sin clave). Desde el 2 de diciembre, al cierre de cada sesión,
`forward/marketdata.py` descarga el mismo día de Alpaca (feed gratuito IEX y feed de pago SIP), lo compara con Yahoo y escribe
`shadow/<día>.json` en el volumen. Nada de esa comparación puede cambiar una decisión ni una fila del diario.
Son 3 sesiones de las 10 del test, 10 valores por sesión: 30 comparaciones. Es poco; sirve para orientarse, no para concluir.

## Resumen
- **Alpaca de pago (SIP) y Yahoo dan casi lo mismo.** Misma entrada en 29 de 30 casos y mismo cierre (con 1 céntimo de margen)
  en el 92,5 % de las velas.
- **Alpaca gratis (IEX) no sirve de sustituto de Yahoo.** Misma entrada solo en 24 de 30 casos y mismo cierre en el 38,5 % de las
  velas. IEX es una sola bolsa, no el mercado entero.
- **El deslizamiento real al entrar es muy superior al supuesto en el backtest:** unos 27 céntimos por acción de media en 12
  entradas (mediana 28), frente a los 2 céntimos que usaban las rondas 1 a 3.
- **Pagar datos en tiempo real no se justifica con esto:** la fuente actual (Yahoo) ya coincide con la de pago en la señal.

## 1. Retraso con que aparece cada vela cerrada
Segundos desde el cierre de una vela hasta la primera vez que cada fuente la devuelve (medido por el propio bot, que consulta
cada 60 s, así que cualquier cifra por debajo de 60 s es solo orientativa):

| Sesión | IEX, media | IEX, máximo | Yahoo, media | Yahoo, máximo |
|---|---|---|---|---|
| 2-dic | 34 s | 65 s | 64 s | 663 s |
| 3-dic | 30 s | 66 s | 74 s | 639 s |
| 4-dic | 33 s | 68 s | 52 s | 660 s |

Yahoo tarda de media entre 52 y 74 s y a veces más de 10 minutos; IEX, entre 30 y 34 s. Las medias de Yahoo se calculan sobre
menos velas (322 a 608 frente a unas 780), seguramente porque el bot no pide Yahoo para los valores que ya cerró (no verificado). El retraso de Yahoo ya
estaba cubierto por la regla del bot (un disparo que se encuentra tarde se anota pero no se envía).

## 2. ¿Dan la misma entrada?
"Misma entrada" = la regla del bot, aplicada a las velas de cada fuente, da el mismo estado y la misma hora de disparo que con
las de Yahoo.

| Fuente frente a Yahoo | Misma entrada | Cierre igual (+-1 céntimo) | Diferencia media de cierre | Máximo de cierre | Máximo de máx./mín. |
|---|---|---|---|---|---|
| Alpaca SIP | 29 de 30 | 92,5 % de las velas | 0,74 c | 77 c | 159 c |
| Alpaca IEX | 24 de 30 | 38,5 % de las velas | 6,95 c | 286 c | 253 c |

La diferencia media de cierre es la media de las medias por valor y día. Diferencia entre máximos del rango de apertura: 2,8 c de
media con SIP y 13,7 c con IEX.

Los 7 casos de disparidad (horas de Nueva York):

| Día | Valor | Yahoo | Fuente | Alpaca |
|---|---|---|---|---|
| 2-dic | COST | dispara 10:00 | SIP | dispara 10:20 |
| 2-dic | ORCL | dispara 14:50 | IEX | dispara 09:55 |
| 2-dic | XOM | no dispara | IEX | dispara 10:25 |
| 2-dic | COST | dispara 10:00 | IEX | dispara 10:05 |
| 3-dic | TSLA | dispara 09:50 | IEX | dispara 09:55 |
| 3-dic | ORCL | dispara 11:00 | IEX | dispara 10:20 |
| 4-dic | XOM | dispara 11:00 | IEX | dispara 09:50 |

Seis de los siete son de IEX. El de SIP (COST, 2-dic) es una vela de diferencia en la que un feed ve la ruptura 20 minutos
después que el otro; con una sola ocurrencia no se puede decir cuál de los dos acierta.

## 3. Deslizamiento real al entrar
Es la diferencia entre el precio de relleno de Alpaca paper y el precio de entrada que supone el simulador (cierre de la vela de
disparo). Positivo = peor para el bot. Fuente: el diario del bot, campo `slippage` de cada fila.

| Día | Valor | Deslizamiento por acción | Acciones |
|---|---|---|---|
| 2-dic | AMD | 0,38 $ | 6 |
| 2-dic | COST | 0,33 $ | 3 |
| 2-dic | JPM | 0,01 $ | 11 |
| 2-dic | ORCL | 0,04 $ | 34 |
| 2-dic | TSLA | 0,71 $ | 8 |
| 3-dic | AMD | -0,75 $ (a favor) | 7 |
| 3-dic | COST | 0,70 $ | 3 |
| 3-dic | NVDA | 0,23 $ | 22 |
| 3-dic | ORCL | 0,20 $ | 35 |
| 3-dic | TSLA | 0,41 $ | 8 |
| 4-dic | COST | 0,97 $ | 3 |
| 4-dic | XOM | 0,07 $ | 23 |

- Media por operación: 0,27 $ por acción. Mediana: 0,28 $. Media ponderada por acciones: 0,17 $.
- Coste total al entrar en las 12 operaciones: unos 27 $.
- En porcentaje del precio, la media es del 0,07 %. Los 2 céntimos del backtest eran el 0,007 % de una acción de 300 $.
- Resultado por sesión, simulador frente a Alpaca:

| Sesión | Simulador | Alpaca | Diferencia |
|---|---|---|---|
| 2-dic | -38,77 $ | -58,70 $ | -19,93 $ |
| 3-dic | +203,90 $ | +197,40 $ | -6,50 $ |
| 4-dic | -8,04 $ | -16,90 $ | -8,86 $ |
| Total | +157,09 $ | +121,80 $ | -35,29 $ |

La diferencia total (35 $) es mayor que el coste al entrar (27 $) porque en las salidas también hay diferencias (8 $). El
desglose operación por operación está en `docs/autopsia-sesiones.md`.

## 4. Incidencia en el cierre de las 15:55
Corregido el 5 de diciembre: la primera versión decía "2 de las 3 sesiones (3 posiciones)". Pasa en las 3 sesiones y en las 5
posiciones que seguían abiertas a las 15:55.

| Día | Valor | Venta real | Tarde |
|---|---|---|---|
| 2-dic | TSLA | 15:56:41 | 101 s |
| 2-dic | ORCL | 15:56:39 | 99 s |
| 3-dic | COST | 15:56:43 | 103 s |
| 3-dic | NVDA | 15:56:46 | 107 s |
| 4-dic | XOM | 15:56:16 | 76 s |

El bot cancela las dos órdenes de salida y 1 s después intenta vender. La orden de objetivo tarda de 12 a 21 s en cancelarse,
así que Alpaca rechaza la venta (`403 insufficient qty available`, registrado los días 3 y 4; del día 2 no queda el aviso, pero
las horas son las mismas) y el bot no reintenta hasta la pasada siguiente. Durante ese minuto la posición está abierta sin
parada. La cuenta quedó plana los tres días. Arreglarlo (esperar a que se cancelen las órdenes o reintentar dentro de
`broker.flatten`) toca `forward/` y solo se hace con orden expresa del dueño del proyecto. Detalle por operación en
`docs/autopsia-sesiones.md`.

## 5. Qué NO se puede concluir
- 3 sesiones y 12 operaciones: el deslizamiento medio tiene mucho margen de error (va de a favor a casi 1 $ por acción).
- El retraso de Yahoo se mide con un sondeo de 60 s: no distingue entre 5 y 55 segundos.
- No se ha comparado el precio de relleno con lo que habría dado una orden con precio máximo: eso sería cambiar la forma de
  entrar, y el test no se toca a mitad.

## 6. Qué decidir al terminar las 10 sesiones
1. Si el deslizamiento medio sigue muy por encima de 2 céntimos, las conclusiones del backtest (que ya eran negativas con 2
   céntimos) quedan aún más lejos de una ventaja real.
2. Si se quiere reducir el deslizamiento, hay dos candidatos: orden con precio máximo en vez de a mercado, o limitarse a
   valores muy líquidos. Los dos tocan `forward/` y reinician el conteo de `docs/criterio-test.md`.
3. Datos: seguir con Yahoo. IEX no sustituye a Yahoo; SIP coincide con él en 29 de 30 casos y cuesta dinero.
