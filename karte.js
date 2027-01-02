// Kartenansicht. Wird erst geladen, wenn die Karte zum ersten Mal geöffnet wird.
// Kartenbild: OpenFreeMap. Fällt es aus oder blockt ein Werbeblocker es, springt die Karte von basemap.at ein.
import * as maplibregl from './maplibre/maplibre-gl.mjs';

const STYLE = 'https://tiles.openfreemap.org/styles/positron';   // andere Looks: bright, liberty
const ERSATZ = {version:8, sources:{b:{type:'raster', tileSize:256, maxzoom:19,
    tiles:['https://mapsneu.wien.gv.at/basemap/bmapgrau/normal/google3857/{z}/{y}/{x}.png'],
    attribution:'Datenquelle: <a href="https://basemap.at" target="_blank" rel="noopener">basemap.at</a>'}},
  layers:[{id:'b', type:'raster', source:'b'}]};
const AUSSCHNITT = {Wien:[[16.29,48.14],[16.47,48.265]], Vorarlberg:[[9.56,47.19],[9.83,47.56]]};
const NAH = 46;          // Kreise, die näher beieinander liegen (Pixel), werden zusammengefasst
const TRENNEN = 13;     // ab dieser Zoomstufe stehen genaue Lagen (Preis) getrennt von ungefähren (Kreis)
const RANG = {genau:0, gegend:1, plz:2};

// Weltkoordinaten in Pixeln bei Zoomstufe z, damit die Kreise beim Verschieben gleich bleiben
function px(lat, lng, z){
  const s = 512 * 2 ** z, r = Math.sin(lat * Math.PI / 180);
  return [(lng + 180) / 360 * s, (0.5 - Math.log((1 + r) / (1 - r)) / (4 * Math.PI)) * s];
}

// Erst nach Ort sammeln, dann nahe Orte zusammenfassen. Der größte Ort behält seine Stelle.
export function gruppen(items, z){
  const orte = new Map();
  for(const x of items){
    if(!x.geo) continue;
    const k = x.geo.join();
    if(!orte.has(k)) orte.set(k, {lat:x.geo[0], lng:x.geo[1], art:x.geo[2], items:[]});
    orte.get(k).items.push(x);
  }
  const out = [];
  for(const o of [...orte.values()].sort((a, b) => b.items.length - a.items.length || RANG[a.art] - RANG[b.art])){
    const [x, y] = px(o.lat, o.lng, z);
    const g = out.find(g => (z < TRENNEN || g.orte[0].art === o.art) && Math.hypot(g.x - x, g.y - y) < NAH);
    if(g){ g.orte.push(o); g.items.push(...o.items); }
    else out.push({x, y, lat:o.lat, lng:o.lng, orte:[o], items:[...o.items]});
  }
  return out;
}

export async function starte(el, {onOpen, onFree, fmt}){
  let ersatz = false, fehler = 0, items = [], marker = [], stufe = null, aktiv = new Set();
  let stil = STYLE;
  try{
    const r = await fetch(STYLE, {signal:AbortSignal.timeout(8000)});
    if(!r.ok) throw 0;
    stil = await r.json();
    // Deutsche Namen, sonst steht dort "Vienna"
    for(const l of stil.layers) if(JSON.stringify(l.layout?.['text-field'] ?? '').includes('name'))
      l.layout['text-field'] = ['coalesce', ['get','name:de'], ['get','name:latin'], ['get','name']];
  }catch{ stil = ERSATZ; ersatz = true; }
  const map = new maplibregl.Map({container:el, style:stil, bounds:AUSSCHNITT.Wien, fitBoundsOptions:{padding:20},
    minZoom:6, maxZoom:17, maxBounds:[[8.6,46.2],[17.6,49.2]], dragRotate:false, pitchWithRotate:false, touchPitch:false,
    attributionControl:false,
    locale:{'NavigationControl.ZoomIn':'Vergrößern', 'NavigationControl.ZoomOut':'Verkleinern', 'Map.Title':'Karte'}});
  map.touchZoomRotate.disableRotation();
  map.keyboard.disableRotation();
  map.addControl(new maplibregl.AttributionControl({compact:false}), 'bottom-right');
  map.addControl(new maplibregl.NavigationControl({showCompass:false}), 'top-right');
  map.on('error', e => {
    if(ersatz || !e.sourceId) return;
    if(e.tile && ++fehler < 4) return;
    ersatz = true; map.setStyle(ERSATZ);
  });
  map.on('idle', () => { fehler = 0; });

  function zeichne(){
    stufe = Math.round(map.getZoom());
    marker.forEach(m => m.remove());
    marker = gruppen(items, stufe).map(g => {
      const n = g.items.length, b = document.createElement('button');
      const preis = g.orte.every(o => o.art === 'genau'), ab = '€ ' + fmt(Math.round(Math.min(...g.items.map(x => x.rent))));
      b.type = 'button';
      b.className = preis ? 'mk preis' : 'mk kreis' + (g.orte.every(o => o.art === 'plz') ? ' plz' : '');
      b.textContent = !preis ? fmt(n) : n === 1 ? ab : `${n} × ab ${ab}`;
      if(!preis) b.style.width = b.style.height = Math.min(58, 30 + Math.round(Math.sqrt(n) * 2.2)) + 'px';
      if(g.items.some(x => aktiv.has(x.id))) b.classList.add('an');
      b.addEventListener('click', e => { e.stopPropagation(); tippe(g); });
      const m = new maplibregl.Marker({element:b}).setLngLat([g.lng, g.lat]).addTo(map);
      b.setAttribute('aria-label', preis ? `Lage genau, ${b.textContent}` : `${n} ${n === 1 ? 'Wohnung' : 'Wohnungen'}`);
      return m;
    });
  }
  // Viele Wohnungen an mehreren Orten: hineinzoomen. Sonst gleich die Liste zeigen.
  function tippe(g){
    if(g.orte.length > 1 && g.items.length > 12){
      const b = new maplibregl.LngLatBounds();
      g.orte.forEach(o => b.extend([o.lng, o.lat]));
      const c = map.cameraForBounds(b, {padding:70, maxZoom:16});
      if(c && Math.round(c.zoom) > stufe){ onFree(); map.easeTo(c); return; }
      if(stufe < 15){ onFree(); map.easeTo({center:b.getCenter(), zoom:stufe + 1}); return; }
    }
    aktiv = new Set(g.items.map(x => x.id));
    zeichne();
    onOpen(g.items);
    map.easeTo({center:[g.lng, g.lat], padding:rand()});
  }
  // Platz, den die geöffnete Liste verdeckt
  const rand = () => innerWidth < 700 ? {bottom:el.clientHeight * .6, left:0} : {bottom:0, left:400};

  map.on('zoom', () => { if(Math.round(map.getZoom()) !== stufe) zeichne(); });
  map.on('click', () => onFree());
  return {
    zeige(neu){ items = neu; zeichne(); },
    frei(){ aktiv.clear(); zeichne(); map.easeTo({padding:{bottom:0, left:0}, duration:200}); },
    region(r){ map.fitBounds(AUSSCHNITT[r], {padding:20}); },
    groesse(){ map.resize(); },
    map,
  };
}
