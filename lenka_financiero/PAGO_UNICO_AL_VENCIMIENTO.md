# Pago unico al vencimiento - capital e intereses acumulados

Version preparada `18.0.1.0.21`. Esta entrega incluye tambien la primera cuota
opcional por dias reales / 30. No se instala automaticamente por crear la PR.

En una cotizacion de **Prestamo**, seleccione el metodo **Pago unico al
vencimiento - Capital e intereses acumulados**. Complete Fecha de la operacion
como fecha de otorgamiento, monto financiado, tasa y plazo en meses; pulse
**Calcular plan**. El formulario muestra el vencimiento calculado, los intereses
simples del plazo y el pago total. La fecha de primera cuota mensual queda oculta
y no se utiliza en esta modalidad.

## Calculo y ejemplo sintetico

Interes = capital financiado × tasa mensual × meses. Una tasa anual nominal se
divide entre doce para obtener la mensual. Se redondea una sola vez en la moneda
de la operacion; no se suman intereses al capital para generar otros intereses.
El vencimiento es la fecha de otorgamiento mas el plazo en meses calendario.

| Concepto | Valor |
| --- | ---: |
| Capital financiado | L250,000.00 |
| Otorgamiento | 22/12/2026 |
| Tasa mensual | 4.00% |
| Plazo | 12 meses |
| Intereses simples del plazo | L120,000.00 |
| Unico vencimiento | 22/12/2027 |
| Pago unico | L370,000.00 |

Se crea una sola linea: capital L250,000 e intereses L120,000. No se generan doce
cuotas mensuales ni mora antes del vencimiento. Despues se respeta la tasa de mora
y los dias de gracia pactados; la base de mora sobre saldo de capital excluye los
intereses acumulados.

## Cobros y documentos

En la fecha de vencimiento o despues, el cobro sigue la distribucion existente:
mora que corresponda, intereses exigibles y capital. Se admite un pago parcial al
vencimiento y completar el resto, conservando los importes originales del plan.
El cobro completo del ejemplo separa L120,000 de intereses y L250,000 de capital.
La accion contable prepara un borrador en las cuentas correspondientes; no
publica asientos ni envia dinero al banco.

Luis confirmo el 21/12/2026 que los anticipos requieren revision manual y que,
por ahora, los cobros de esta modalidad se registran desde el vencimiento. Un
cobro o calculo automatico de liquidacion anterior se bloquea expresamente.
Asi no se perdonan intereses futuros ni se cobra todo el plazo anticipadamente
sin revision de sus condiciones. Los metodos anteriores conservan su tratamiento
de anticipos.

El contrato y la cotizacion muestran la modalidad, el vencimiento unico y el
desglose de capital e intereses. El estado de cuenta muestra las condiciones
originales pactadas y los cobros del periodo por separado. Su saldo final sigue
siendo el saldo de capital, claramente identificado; el interes original del plazo
no se presenta como un nuevo cargo mensual ni como saldo restante despues de pagar.
Esta funcionalidad es el plan de cobro contractual; no contabiliza devengos
mensuales de intereses por instalarla.

## Proteccion e instalacion

- No cambia el metodo predeterminado ni recalcula operaciones anteriores.
- No altera prestamos aprobados, contratados, activos, finalizados o pendientes
  de autorizacion exclusiva. Cambiar las condiciones de una cotizacion editable
  exige calcular nuevamente solo su plan.
- No combina el prorrateo de la primera cuota con este metodo. El asistente de
  correccion de un calendario mensual no modifica estos contratos.
- Pruebas unicamente con registros sinteticos en bases Odoo 18 aisladas. No
  modificar las cotizaciones reales LENKA-OP-000014/000015 ni publicar movimientos
  contables reales para probar.
- Actualizar solo `lenka_financiero` a `18.0.1.0.21` mediante una ruta autorizada,
  conservar la punta vigente y verificar modulo y vistas. `lenka_banks` permanece
  en `18.0.1.0.2`; no se actualizan otros modulos ni permisos.
- Se conserva la restriccion expresa sobre publicaciones cruzadas a
  `rzavalatk/grupomegatk`; si sigue siendo necesaria esa ruta para produccion,
  informar el bloqueo y no afirmar que la mejora esta instalada.
