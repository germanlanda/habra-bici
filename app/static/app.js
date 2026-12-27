const $ = (selector) => document.querySelector(selector)
const form = $('#trip')
const DAYS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
const COLORS = { ok: '#0b7a75', empty: '#d1495b', full: '#5b3e96', off: '#8a9698' }

let stations = []
let selected = null // estación abierta en el panel
let week = []
let field = 'bike_share'
const markers = new Map()
const weeks = new Map() // lo habitual en cada estación guardada
let timeChosen = false // si no se ha tocado, el día y la hora siguen al reloj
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
      marker.on('click', () => showStation(s.id)).bindTooltip('').addTo(map)
      markers.set(s.id, marker)
    }
    const text = element('span', `${label(s)}: ${plural(s.bikes, 'bici', 'bicis')}, ${plural(s.docks, 'hueco', 'huecos')}`)
    markers.get(s.id).setStyle({ fillColor: COLORS[stateOf(s)] }).setTooltipContent(text)
  }
}

// Sin tildes ni mayúsculas, para que "avila" encuentre "Ávila".
const simple = (text) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()

// Estaciones cuyo nombre, o número, empieza por lo escrito. Sin nada escrito, todas.
function search (text) {
  const wanted = simple(text).trim()
  return stations.filter((s) => simple(s.name).startsWith(wanted) || String(s.number).startsWith(wanted))
}

const setStation = (name, id) => {
  form[name].value = id
  $(`#${name}-button`).textContent = label(stations.find((s) => s.id === id))
}

// Un desplegable como los demás, con un cuadro para buscar dentro.
function makePicker (name) {
  const field = $(`#${name}`)
  const button = field.querySelector('.picker')
  const panel = field.querySelector('.panel')
  const input = panel.querySelector('input')
  const list = panel.querySelector('ul')
  let found = []
  let active = 0

  const mark = (index) => {
    if (found.length === 0) return input.removeAttribute('aria-activedescendant')
    active = index
    for (const [i, option] of [...list.children].entries()) option.setAttribute('aria-selected', i === active)
    input.setAttribute('aria-activedescendant', list.children[active].id)
  }
  const show = () => list.children[active]?.scrollIntoView({ block: 'nearest' })
  const fill = () => {
    found = search(input.value)
    list.replaceChildren(...found.map((s, i) => {
      const option = element('li', label(s))
      option.id = `${name}-option-${i}`
      option.role = 'option'
      option.addEventListener('mousemove', () => mark(i))
      option.addEventListener('click', () => choose(s))
      return option
    }))
    if (found.length === 0) list.append(element('li', 'Ninguna estación empieza así', 'none'))
    mark(0)
    list.scrollTop = 0
  }
  const open = () => {
    input.value = ''
    fill()
    panel.hidden = false
    button.setAttribute('aria-expanded', 'true')
    mark(Math.max(0, found.findIndex((s) => s.id === Number(form[name].value))))
    show()
    // En pantallas táctiles no, para que el teclado no tape la lista.
    if (matchMedia('(hover: hover)').matches) input.focus()
  }
  const close = () => {
    panel.hidden = true
    button.setAttribute('aria-expanded', 'false')
  }
  const choose = (s) => {
    setStation(name, s.id)
    close()
    button.focus()
    form[name].dispatchEvent(new Event('change', { bubbles: true }))
  }

  button.addEventListener('click', () => panel.hidden ? open() : close())
  button.addEventListener('keydown', (event) => {
    const letter = event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey
    if (!letter && event.key !== 'ArrowDown') return
    if (event.key === 'ArrowDown') event.preventDefault()
    if (panel.hidden) open()
    input.focus() // la letra pulsada se escribe ya en el cuadro
  })
  input.addEventListener('input', fill)
  // Lo que cuenta como cambio es elegir una estación, no escribir.
  input.addEventListener('change', (event) => event.stopPropagation())
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      close()
      button.focus()
    } else if (event.key === 'Enter') {
      event.preventDefault()
      if (found.length > 0) choose(found[active])
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (found.length === 0) return
      mark((active + (event.key === 'ArrowDown' ? 1 : -1) + found.length) % found.length)
      show()
    }
  })
  document.addEventListener('pointerdown', (event) => { if (!field.contains(event.target)) close() })
  field.addEventListener('focusout', (event) => {
    if (event.relatedTarget && !field.contains(event.relatedTarget)) close()
  })
}

function fillForm () {
  setStation('origin', stations[0].id)
  setStation('destination', stations[Math.min(1, stations.length - 1)].id)
  form.hour.replaceChildren(...Array.from({ length: 24 }, (_, h) => new Option(`${h}:00`, h)))
  setTimeToNow()
}

function setTimeToNow () {
  const now = new Date()
  form.weekday.value = now.getDay() || 7
  form.hour.value = now.getHours()
}

// La lista se queda en este navegador. El servidor no la guarda.
const FAVORITES = 'habra-bici:estaciones'
let favorites = []
try {
  const saved = JSON.parse(localStorage.getItem(FAVORITES))
  if (Array.isArray(saved)) favorites = saved.filter(Number.isInteger)
} catch {} // sin permiso para guardar o con datos estropeados, se empieza de cero

function toggleFavorite (id) {
  favorites = favorites.includes(id) ? favorites.filter((f) => f !== id) : [...favorites, id]
  try { localStorage.setItem(FAVORITES, JSON.stringify(favorites)) } catch {}
  drawStation()
  loadFavorites().catch(console.error)
}

async function loadFavorites () {
  drawFavorites()
  await Promise.all(favorites
    .filter((id) => stations.some((s) => s.id === id))
    .map(async (id) => weeks.set(id, await getJSON(`api/stations/${id}/week`))))
  drawFavorites()
}

function usualText (id) {
  const when = `${form.weekday.selectedOptions[0].text}, ${form.hour.value}:00`
  const slot = weeks.get(id)?.find((w) => w.weekday === Number(form.weekday.value) && w.hour === Number(form.hour.value))
  return slot?.enough_data
    ? `${when}: había bici el ${percent(slot.bike_share)} y hueco el ${percent(slot.dock_share)}`
    : `${when}: faltan datos para saber lo habitual`
}

function drawFavorites () {
  const mine = favorites.map((id) => stations.find((s) => s.id === id)).filter(Boolean)
  $('#favorites').hidden = mine.length === 0
  $('#favorites ul').replaceChildren(...mine.map((s) => {
    const button = element('button', '', `show ${stateOf(s)}`)
    button.type = 'button'
    button.append(
      element('strong', label(s)),
      element('span', plural(s.bikes, 'bici', 'bicis')),
      element('span', plural(s.docks, 'hueco', 'huecos')),
      element('small', s.in_service ? usualText(s.id) : 'Ahora está fuera de servicio')
    )
    button.addEventListener('click', () => showStation(s.id))

    const remove = element('button', '', 'remove')
    remove.type = 'button'
    remove.title = 'Quitar de mis estaciones'
    remove.setAttribute('aria-label', `Quitar ${label(s)} de mis estaciones`)
    remove.innerHTML = '<svg width="14" height="14" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M1 1l12 12M13 1 1 13"/></svg>'
    remove.addEventListener('click', () => toggleFavorite(s.id))

    const row = element('li')
    row.append(button, remove)
    return row
  }))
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

// Abre una estación y baja hasta ella, que en el móvil queda fuera de la vista.
function showStation (id) {
  openStation(id)
    .then(() => $('#station').scrollIntoView({ block: 'nearest' }))
    .catch(console.error)
}

function drawStation () {
  const s = stations.find((station) => station.id === selected)
  if (!s) return
  $('#station-name').textContent = label(s)
  $('#station-now').textContent = s.in_service
    ? `Ahora: ${plural(s.bikes, 'bici', 'bicis')} y ${plural(s.docks, 'hueco', 'huecos')}`
    : 'Ahora está fuera de servicio'

  $('#favorite').textContent = favorites.includes(s.id) ? 'Quitar de mis estaciones' : 'Guardar en mis estaciones'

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
  if (status.imported_from) {
    const month = (text) => new Date(`${text}T12:00:00`).toLocaleDateString('es-ES', { month: 'long', year: 'numeric' })
    const [from, to] = [month(status.imported_from), month(status.imported_to)]
    $('#history-months').textContent = from === to ? from : `de ${from} a ${to}`
    $('#history').hidden = false
  }
  drawMap()
  if (form.hour.options.length === 0) fillForm()
  else if (!timeChosen) {
    setTimeToNow()
    answerTrip()
  }
  if (selected !== null) drawStation()
  loadFavorites().catch(console.error)
}

form.addEventListener('change', (event) => {
  if (['weekday', 'hour'].includes(event.target.name)) timeChosen = true
  answerTrip()
  drawFavorites()
  if (event.target.name === 'origin') openStation(Number(form.origin.value)).catch(console.error)
  else if (selected !== null) drawStation()
})
makePicker('origin')
makePicker('destination')
$('#swap').addEventListener('click', () => {
  const [origin, destination] = [Number(form.origin.value), Number(form.destination.value)]
  setStation('origin', destination)
  setStation('destination', origin)
  form.origin.dispatchEvent(new Event('change', { bubbles: true }))
})
$('#favorite').addEventListener('click', () => toggleFavorite(selected))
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
    const first = favorites.find((id) => stations.some((s) => s.id === id)) ?? stations[0].id
    setStation('origin', first)
    await Promise.all([answerTrip(), openStation(first)])
  }
} catch (error) {
  console.error(error)
  $('#notice').textContent = 'No se han podido cargar los datos. Recarga la página.'
  $('#notice').hidden = false
}
setInterval(() => refresh().catch(console.error), 120_000)
