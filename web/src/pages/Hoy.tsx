import { Link, useNavigate } from 'react-router-dom'
import { api, invalidar, useApi } from '../api'
import { Boton, Cifras, Contenido, Encabezado, Marca, Nota, Riesgo, Seccion, Selector, Tabla, useAccion, useAvisar, useConfirmar } from '../ui'
import { BotonLlamar } from '../Llamada'
import { BotonMensaje } from '../Mensaje'
import { useCambiarCita } from './acciones'
import { ESTADOS_CITA, fecha, num, TIPOS } from '../formato'

export default function Hoy() {
  const q = useApi('/hoy', { cada: 10000 })
  const estado = useApi('/estado', { cada: 15000 })
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const confirmar = useConfirmar()
  const navegar = useNavigate()
  const [cambiando, cambiarCita] = useCambiarCita()
  const manual = !!estado.datos?.manual

  async function cambiarModo(v: 'auto' | 'manual') {
    if ((v === 'manual') === manual) return
    const seguro = await confirmar(v === 'manual'
      ? { titulo: 'Hacer los contactos a mano', texto: 'El sistema dejará de enviar mensajes y de llamar solo. Los contactos aparecerán en "Por atender" para que usted los haga. El bot seguirá respondiendo a los pacientes que le escriban.', aceptar: 'Pasar a manual' }
      : { titulo: 'Volver a envíos automáticos', texto: 'El sistema volverá a enviar mensajes y a llamar a los pacientes por su cuenta.', aceptar: 'Activar envíos' })
    if (seguro) ejecutar(async () => { await api('/modo', { metodo: 'PUT', cuerpo: { manual: v === 'manual' } }); invalidar() })
  }

  async function revisar() {
    const seguro = await confirmar(manual
      ? { titulo: 'Preparar los contactos', texto: 'Se actualizará la lista de pacientes por atender con las citas que ya están en plazo. No se envía nada.', aceptar: 'Preparar lista' }
      : { titulo: 'Contactar ahora', texto: 'Se enviarán ya los mensajes y llamadas que correspondan a las citas en plazo. El sistema también lo hace solo cada pocos minutos.', aceptar: 'Contactar ahora' })
    if (!seguro) return
    ejecutar(async () => {
      const { resultado: r } = await api('/contactar', { metodo: 'POST' })
      const enviados = (r.enviados_telegram ?? 0) + (r.enviados_sms ?? 0) + (r.llamadas_automaticas ?? 0)
      const manuales = (r.pendientes_manuales ?? 0) + (r.derivados_al_personal ?? 0)
      avisar(`Revisión terminada: ${enviados} enviados, ${manuales} por atender.`)
      if (r.errores) avisar(`${r.errores} envíos fallaron; revise Contactos realizados.`, true)
      invalidar()
    })
  }

  const copiar = (texto: string) => navigator.clipboard.writeText(texto)
    .then(() => avisar('Mensaje copiado.'), () => avisar('No se pudo copiar el mensaje.', true))

  return (
    <>
      <Encabezado titulo="Hoy" descripcion={`Pendientes de ${fecha(new Date().toLocaleDateString('sv'))}`}>
        <span>Contactos:</span>
        <Selector nombre="Quién hace los contactos" valor={manual ? 'manual' : 'auto'} cambiar={cambiarModo}
          opciones={[{ valor: 'auto', texto: 'Automáticos' }, { valor: 'manual', texto: 'Los hago yo' }]} />
        <Boton ocupado={ocupado} onClick={revisar}>{manual ? 'Preparar lista' : 'Contactar ahora'}</Boton>
      </Encabezado>
      <Contenido q={q}>{(d) => (
        <>
          <Cifras items={[
            { rotulo: 'Por atender', valor: num(d.pendientes.length), detalle: 'llamadas y gestiones suyas' },
            { rotulo: 'Sin confirmar', valor: num(d.sin_confirmar), detalle: `citas de los próximos ${d.dias} días` },
            { rotulo: 'Confirmadas', valor: num(d.confirmadas), detalle: `citas de los próximos ${d.dias} días` },
            { rotulo: 'Piden reprogramar', valor: num(d.reprogramar.length) },
            { rotulo: 'Cupos libres', valor: num(d.cupos_libres), detalle: <Link to="/espera">ir a la lista de espera</Link> },
          ]} />

          <Seccion titulo="Por atender">
            <Tabla alta filas={d.pendientes} clave={(f: any) => f.id} vacio="No tiene llamadas ni gestiones pendientes." columnas={[
              { titulo: 'Paciente', ver: (f: any) => <b>{f.id_paciente}</b> },
              { titulo: 'Cita', ver: (f: any) => fecha(f.fecha_cita) },
              { titulo: 'Qué hacer', largo: true, ver: (f: any) => <>{TIPOS[f.tipo] ?? f.tipo}{f.motivo && <small>{f.motivo}</small>}{f.intentos > 0 && <small>No contestó {f.intentos} {f.intentos === 1 ? 'vez' : 'veces'}</small>}</> },
              { titulo: 'Riesgo de faltar', ver: (f: any) => <Riesgo nivel={f.nivel} valor={f.probabilidad} /> },
              { titulo: 'Acciones', acciones: true, ver: (f: any) => (
                <>
                  <BotonLlamar principal destino={{ id_paciente: f.id_paciente, id_cita: f.id_cita, id_pendiente: f.id }} />
                  {f.mensaje && <Boton chico onClick={() => copiar(f.mensaje)}>Copiar mensaje</Boton>}
                </>
              ) },
            ]} />
          </Seccion>

          {d.reprogramar.length > 0 && (
            <Seccion titulo="Piden reprogramar">
              <Tabla filas={d.reprogramar} clave={(f: any) => f.id_cita} columnas={[
                { titulo: 'Paciente', ver: (f: any) => <b>{f.id_paciente}</b> },
                { titulo: 'Cita actual', ver: (f: any) => fecha(f.fecha_cita) },
                { titulo: 'Especialidad', ver: (f: any) => f.servicio },
                { titulo: 'Acciones', acciones: true, ver: (f: any) => (
                  <>
                    <Boton chico tipo="principal" onClick={() => navegar(`/nueva-cita?paciente=${encodeURIComponent(f.id_paciente)}&reemplaza=${encodeURIComponent(f.id_cita)}`)}>Dar nueva fecha</Boton>
                    <BotonLlamar destino={{ id_paciente: f.id_paciente, id_cita: f.id_cita }} />
                    <BotonMensaje id_paciente={f.id_paciente} id_cita={f.id_cita} />
                  </>
                ) },
              ]} />
            </Seccion>
          )}

          <Seccion titulo={`Citas de los próximos ${d.dias} días`} accion={<Link to="/citas">Ver todas las citas</Link>}>
            <Tabla alta filas={d.proximas} clave={(f: any) => f.id_cita} vacio={<>No hay citas en estos días. <Link to="/nueva-cita">Dar una cita</Link></>} columnas={[
              { titulo: 'Paciente', ver: (f: any) => <b>{f.id_paciente}</b> },
              { titulo: 'Cita', ver: (f: any) => fecha(f.fecha_cita) },
              { titulo: 'Especialidad', ver: (f: any) => `${f.servicio} (${f.hora || f.turno.toLowerCase()})` },
              { titulo: 'Estado', ver: (f: any) => <Marca tono={f.estado === 'confirmada' ? 'bajo' : 'neutro'}>{ESTADOS_CITA[f.estado]}</Marca> },
              { titulo: 'Riesgo de faltar', ver: (f: any) => <Riesgo nivel={f.nivel} valor={f.probabilidad} /> },
              { titulo: 'Acciones', acciones: true, ver: (f: any) => (
                <>
                  <BotonLlamar destino={{ id_paciente: f.id_paciente, id_cita: f.id_cita }} />
                  <BotonMensaje id_paciente={f.id_paciente} id_cita={f.id_cita} />
                  {f.estado !== 'confirmada' && <Boton chico disabled={cambiando} onClick={() => cambiarCita(f, 'confirmada')}>Confirmar</Boton>}
                  <Boton chico disabled={cambiando} onClick={() => cambiarCita(f, 'cancelada')}>Cancelar</Boton>
                </>
              ) },
            ]} />
            <Nota>Primero las citas sin confirmar, ordenadas por fecha y riesgo de inasistencia.</Nota>
          </Seccion>
        </>
      )}</Contenido>
    </>
  )
}
