# Primera cuota de prestamos por dias reales / 30

Version preparada: `18.0.1.0.21` (incluye tambien el pago unico al vencimiento).

En **Condiciones financieras**, para un **Prestamo** con **Cuota nivelada**, active
**Primera cuota por dias reales / 30** e indique la **Fecha de otorgamiento /
desembolso** y la **Primera cuota**. La fecha inicial propuesta es la de la
operacion; puede ajustarse antes de aprobar. Pulse **Calcular plan**.

La opcion es voluntaria y esta desactivada por defecto. Al actualizar el modulo
no se recalcula ningun plan ni se activa en prestamos existentes. No admite
editar condiciones ya aprobadas, contratadas, activas o finalizadas, ni las que
estan pendientes de la autorizacion exclusiva de Luis Moran.

## Calculo

Intereses iniciales = monto financiado × tasa mensual × dias reales / 30.

Se excluye el dia inicial y se incluye el primer vencimiento. Se cuentan dias
calendario reales, incluidos el 31 y el 29 de febrero. No es la convencion 30E/360.
Una tasa anual se convierte a mensual nominal dividiendola entre 12.

El abono a capital de la primera cuota se calcula con el interes mensual
ordinario del metodo de cuota nivelada. Despues se sustituye solo su interes por
el importe diario. Las fechas, el capital amortizado, el saldo y las cuotas
posteriores permanecen iguales al plan ordinario; la ultima conserva el ajuste
normal de centavos. El interes diario se redondea una sola vez en la moneda.

Ejemplo de referencia solicitado, sin modificar una operacion real:

| Concepto | Valor |
| --- | ---: |
| Monto financiado | L150,000.00 |
| Tasa mensual | 4.50% |
| Plazo | 18 meses |
| Otorgamiento / desembolso | 21/12/2026 |
| Primer vencimiento | 05/02/2027 |
| Dias reales | 46 |
| Intereses primera cuota | L10,350.00 |
| Capital primera cuota | L5,585.53 |
| Primera cuota | L15,935.53 |
| Cuota ordinaria posterior | L12,335.53 |

Cambiar la opcion, su fecha inicial u otra condicion que afecte el primer periodo
en una cotizacion editable elimina ese plan calculado para exigir uno nuevo.
No cambia otros prestamos. La opcion no es compatible con los metodos de solo
intereses, capital fijo, bombas o planes personalizados.

La fecha es una condicion contractual explicita. No se toma automaticamente de
una entrega parcial posterior, no crea desembolsos ni asientos, ni modifica la
fecha contable del banco. Si la fecha efectiva cambia despues de la aprobacion,
debe revisarse el contrato y sus importes. El asistente antiguo que cambia fechas
conservando importes rechaza estos prestamos porque su interes depende de ellas.

## Instalacion y comprobacion

Actualizar exclusivamente `lenka_financiero` mediante el despliegue autorizado.
No actualizar otros modulos, crear datos demo ni tocar prestamos reales para
probar. Comprobar version `18.0.1.0.21`, carga de la vista, acceso a la opcion en
cotizaciones de prestamos nivelados y conservacion de planes formalizados.

Las pruebas automatizadas usan registros sinteticos en bases aisladas. Incluyen
el ejemplo, periodos cortos, febrero bisiesto, tasas anual y cero, un solo pago,
conservacion del capital y cuotas posteriores, bloqueo de aprobaciones y
actualizacion de datos historicos. La cotizacion PDF muestra la base de dias y
el plan resultante. Un commit o una prueba aprobada no acredita instalacion en
produccion: esta debe verificarse por separado.
