import { useState, type FormEvent } from 'react'
import { api, invalidar, useApi } from '../api'
import { Boton, Campo, Contenido, ElegirPaciente, Encabezado, Marca, Nota, Seccion, Tabla, useAccion, useAvisar, useConfirmar } from '../ui'
import { BotonLlamar } from '../Llamada'
import { ESTADOS_ESPERA, ESTADOS_OFERTA, fecha, fechaHora } from '../formato'

export default function Espera() {
  const q = useApi('/cupos', { cada: 10000 })
  const pacientes = useApi('/pacientes')
  const [paciente, setPaciente] = useState('')
  const [servicio, setServicio] = useState('')
  const [ocupado, ejecutar] = useAccion()
  const avisar = useAvisar()
  const confirmar = useConfirmar()

  const agregar = (e: FormEvent) => {
    e.preventDefault()
    ejecutar(async () => {
      await api('/cupos/espera', { cuerpo: { id_paciente: paciente, servicio } })
      avisar('Paciente agregado a la lista de espera.')
      setPaciente('')
      invalidar()
    })
  }
  async function ofrecer(n: number) {
    if (!await confirmar({ titulo: 'Ofrecer los cupos libres', aceptar: 'Ofrecer cupos', texto: `Cada uno de los ${n} cupos se ofrecerá a quien más tiempo espera en esa especialidad.` })) return
    ejecutar(async () => {
      const r = await api('/cupos/reasignar', { metodo: 'POST' })
      const con = r.resultado.filter((x: any) => x.id_espera).length
      avisar(con ? `${con} cupos asignados a la lista de espera.` : 'No hay pacientes en espera para esas especialidades.', !con)
      invalidar()
    })
  }
  async function retirar(f: any) {
    if (!await confirmar({ titulo: 'Retirar de la lista', aceptar: 'Retirar', peligro: true, texto: `El paciente ${f.id_paciente} dejará de esperar un cupo.` })) return
    ejecutar(async () => { await api(`/cupos/espera/${f.id_espera}/retirar`, { metodo: 'POST' }); invalidar() })
  }

  return (
    <>
      <Encabezado titulo="Lista de espera" descripcion="Cuando una cita se cancela o no se confirma, su cupo pasa a quien está esperando" />
      <Contenido q={q}>{(d) => (
        <>
          <Seccion titulo="Cupos libres ahora" accion={d.libres.length > 0 && <Boton tipo="principal" ocupado={ocupado} onClick={() => ofrecer(d.libres.length)}>Ofrecer a la lista de espera</Boton>}>
            <Tabla filas={d.libres} clave={(f: any) => f.id_cita} vacio="No hay cupos libres por ofrecer." columnas={[
              { titulo: 'Fecha', ver: (f: any) => fecha(f.fecha_cita) },
              { titulo: 'Especialidad', ver: (f: any) => f.servicio || '—' },
              { titulo: 'Motivo', largo: true, ver: (f: any) => f.motivo },
            ]} />
            <Nota>Un cupo se libera si el paciente cancela o pide reprogramar, o si una cita prioritaria sigue sin confirmar {d.horas} horas antes.</Nota>
          </Seccion>

          <Seccion titulo="Pacientes en espera">
            <form className="caja formulario-linea" onSubmit={agregar}>
              <ElegirPaciente valor={paciente} cambiar={setPaciente} pacientes={pacientes.datos?.pacientes ?? []} />
              <Campo rotulo="Especialidad">
                <select value={servicio} onChange={(e) => setServicio(e.target.value)}>
                  <option value="">Cualquiera</option>
                  {d.servicios.map((s: string) => <option key={s}>{s}</option>)}
                </select>
              </Campo>
              <Boton type="submit" ocupado={ocupado} disabled={!paciente.trim()}>Agregar a la lista</Boton>
            </form>
            <Tabla alta filas={d.espera} clave={(f: any) => f.id_espera} vacio="Nadie está en lista de espera." columnas={[
              { titulo: 'Paciente', ver: (f: any) => <b>{f.id_paciente}</b> },
              { titulo: 'Especialidad', ver: (f: any) => f.servicio || 'Cualquiera' },
              { titulo: 'Espera desde', ver: (f: any) => fechaHora(f.ingreso) },
              { titulo: 'Estado', ver: (f: any) => <Marca tono={f.estado === 'ofrecido' ? 'medio' : 'neutro'}>{ESTADOS_ESPERA[f.estado] ?? f.estado}</Marca> },
              { titulo: 'Acciones', acciones: true, ver: (f: any) => (
                <>
                  <BotonLlamar destino={{ id_paciente: f.id_paciente }} />
                  <Boton chico disabled={ocupado} onClick={() => retirar(f)}>Retirar</Boton>
                </>
              ) },
            ]} />
          </Seccion>

          {d.reasignaciones.length > 0 && (
            <Seccion titulo="Cupos ofrecidos">
              <Tabla alta filas={d.reasignaciones} clave={(f: any) => f.id} columnas={[
                { titulo: 'Cupo', ver: (f: any) => `${fecha(f.fecha_cita)}${f.servicio ? `, ${f.servicio}` : ''}` },
                { titulo: 'Ofrecido a', ver: (f: any) => d.espera.find((e: any) => e.id_espera === f.id_espera)?.id_paciente ?? f.id_espera },
                { titulo: 'Estado', ver: (f: any) => <Marca tono={f.estado === 'aceptada' ? 'bajo' : f.estado === 'rechazada' ? 'alto' : 'medio'}>{ESTADOS_OFERTA[f.estado] ?? f.estado}</Marca> },
                { titulo: 'Fecha de la oferta', ver: (f: any) => fechaHora(f.creado) },
              ]} />
            </Seccion>
          )}
        </>
      )}</Contenido>
    </>
  )
}
