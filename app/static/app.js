const $ = (selector) => document.querySelector(selector)
const form = $('#trip')
const DAYS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
const COLORS = { ok: '#0b7a75', empty: '#d1495b', full: '#5b3e96', off: '#8a9698' }

let stations = []
let selected = null // estación abierta en el panel
let week = []
let field = 'bike_share'
const markers = new Map()
let map = null

const getJSON = async (url) => {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${url}: ${response.status}`)
  return response.json()
}
const label = (s) => s.number === null ? s.name : `${s.name} (${s.number})`
const percent = (share) => `${Math.round(share * 100)} %`
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`
const stateOf = (s) => {
  if (!s.in_service) return 'off'
  if (s.bikes === 0) return 'empty'
  return s.docks === 0 ? 'full' : 'ok'
}

// Los textos se ponen siempre con textContent: los nombres vienen de fuera.
const element = (tag, text = '', className = '') => {
  const node = document.createElement(tag)
  node.textContent = text
  node.className = className
  return node
}

function drawMap () {
  if (!window.L) { // sin conexión a unpkg, el resto de la página funciona
    $('#map').textContent = 'No se ha podido cargar el mapa.'
    return
  }
  if (map === null) {
    map = L.map('map', { zoomControl: false })
    L.control.zoom({ position: 'bottomright' }).addTo(map)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    }).addTo(map)
    map.fitBounds(stations.map((s) => [s.lat, s.lon]), { padding: [40, 40] })
  }
  for (const s of stations) {
    if (!markers.has(s.id)) {
      const marker = L.circleMarker([s.lat, s.lon], { radius: 9, weight: 2, color: '#fff', fillOpacity: 1 })
      marker.on('click', () => openStation(s.id)).bindTooltip('').addTo(map)
      markers.set(s.id, marker)
    }
    const text = element('span', `${label(s)}: ${plural(s.bikes, 'bici', 'bicis')}, ${plural(s.docks, 'hueco', 'huecos')}`)
    markers.get(s.id).setStyle({ fillColor: COLORS[stateOf(s)] }).setTooltipContent(text)
  }
}

function fillForm () {
  for (const name of ['origin', 'destination']) {
    form[name].replaceChildren(...stations.map((s) => new Option(label(s), s.id)))
  }
  form.destination.selectedIndex = Math.min(1, stations.length - 1)
  form.hour.replaceChildren(...Array.from({ length: 24 }, (_, h) => new Option(`${h}:00`, h)))
  const now = new Date()
  form.weekday.value = now.getDay() || 7
  form.hour.value = now.getHours()
}

function answerBox (title, slot, minDays) {
  const box = element('div', title)
  box.append(slot.share === null
    ? element('strong', `Faltan datos: ${slot.days} de ${minDays} días`, 'wait')
    : element('strong', percent(slot.share)))
  box.append(slot.share === null ? 'Vuelve en unas semanas' : `de las veces, en ${slot.days} días`)
  return box
}

let lastQuestion = 0
async function answerTrip () {
  const question = ++lastQuestion
  try {
    const trip = await getJSON(`api/trip?${new URLSearchParams(new FormData(form))}`)
    if (question !== lastQuestion) return // ya se ha preguntado otra cosa
    $('#answer').replaceChildren(
      answerBox('Bici al salir', trip.bike_at_origin, trip.min_days),
      answerBox('Hueco al llegar', trip.dock_at_destination, trip.min_days)
    )
  } catch {
    if (question === lastQuestion) $('#answer').replaceChildren(element('div', 'No se ha podido consultar. Inténtalo de nuevo.', 'error'))
  }
}

async function openStation (id) {
  selected = id
  const data = await getJSON(`api/stations/${id}/week`)
  if (selected !== id) return
  week = data
  $('#station').hidden = false
  drawStation()
}

function drawStation () {
  const s = stations.find((station) => station.id === selected)
  if (!s) return
  $('#station-name').textContent = label(s)
  $('#station-now').textContent = s.in_service
    ? `Ahora: ${plural(s.bikes, 'bici', 'bicis')} y ${plural(s.docks, 'hueco', 'huecos')}`
    : 'Ahora está fuera de servicio'

  const what = field === 'bike_share' ? 'bici' : 'hueco'
  const slots = new Map(week.map((slot) => [`${slot.weekday}-${slot.hour}`, slot]))
  const head = element('tr')
  head.append(element('th'))
  for (let hour = 0; hour < 24; hour += 3) {
    const th = element('th', `${hour}h`)
    th.colSpan = 3
    head.append(th)
  }
  const rows = DAYS.map((day, i) => {
    const row = element('tr')
    row.append(element('th', day))
    for (let hour = 0; hour < 24; hour++) {
      const slot = slots.get(`${i + 1}-${hour}`)
      const cell = element('td')
      if (slot?.enough_data) {
        cell.style.background = `color-mix(in srgb, #07605c ${Math.round(slot[field] * 100)}%, #e2efee)`
        cell.title = `${day}, ${hour}:00: había ${what} el ${percent(slot[field])} de las veces`
      } else {
        cell.className = 'few'
        cell.title = `${day}, ${hour}:00: faltan datos`
      }
      if (i + 1 === Number(form.weekday.value) && hour === Number(form.hour.value)) cell.classList.add('chosen')
      row.append(cell)
    }
    return row
  })
  $('#week').replaceChildren(head, ...rows)
  $('#week-help').textContent = `Cuanto más oscuro, más veces había ${what}. Rayado: faltan datos. El recuadro marca el día y la hora elegidos.`
}

async function refresh () {
  stations = await getJSON('api/stations')
  const status = await getJSON('api/status')
  const notice = $('#notice')
  if (status.demo) notice.textContent = 'Demostración: el historial es inventado.'
  else if (stations.length === 0) notice.textContent = 'Todavía no hay datos. La primera recogida tarda unos segundos: recarga la página.'
  else if (!status.up_to_date) notice.textContent = 'Los datos no están al día: hace rato que no se reciben.'
  else notice.textContent = ''
  notice.hidden = notice.textContent === ''
  if (stations.length === 0) return

  const newest = stations.map((s) => s.observed_at).reduce((a, b) => (new Date(a) > new Date(b) ? a : b))
  const date = new Date(newest).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Madrid' })
  $('#updated').textContent = `Última actualización: ${date}`
  drawMap()
  if (selected !== null) drawStation()
}

form.addEventListener('change', (event) => {
  answerTrip()
  if (event.target.name === 'origin') openStation(Number(form.origin.value)).catch(console.error)
  else if (selected !== null) drawStation()
})
form.addEventListener('submit', (event) => event.preventDefault())
for (const button of document.querySelectorAll('.tabs button')) {
  button.addEventListener('click', () => {
    field = button.dataset.field
    for (const b of document.querySelectorAll('.tabs button')) b.setAttribute('aria-pressed', b === button)
    drawStation()
  })
}

try {
  await refresh()
  if (stations.length > 0) {
    fillForm()
    await Promise.all([answerTrip(), openStation(stations[0].id)])
  }
} catch (error) {
  console.error(error)
  $('#notice').textContent = 'No se han podido cargar los datos. Recarga la página.'
  $('#notice').hidden = false
}
setInterval(() => refresh().catch(console.error), 120_000)
