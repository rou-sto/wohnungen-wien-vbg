/**
 * Gibt nur die Wohnungs-Suchagenten-Mails der letzten 14 Tage weiter, sonst nichts aus dem Postfach.
 * Darf Mails nur lesen (siehe appsscript.json), nicht senden, ändern oder löschen.
 * Die Adresse dieser Web-App ist geheim: Sie steht nur im GitHub-Secret MAIL_URL.
 */
const SUCHE = 'newer_than:14d (from:no-reply@agent.willhaben.at OR from:mailrobot@immmo.at OR from:info@laendleimmo.at)';
const ABSENDER = ['no-reply@agent.willhaben.at', 'mailrobot@immmo.at', 'info@laendleimmo.at'];

function doGet() {
  return ContentService.createTextOutput(JSON.stringify(mails())).setMimeType(ContentService.MimeType.JSON);
}

/** Zum Ausprobieren im Editor: zeigt Anzahl und Betreffzeilen. */
function test() {
  const m = mails();
  console.log(m.length + ' Mails gefunden\n' + m.map(x => x.subject).join('\n'));
}

function mails() {
  const ids = [];
  let token;
  do {
    const r = Gmail.Users.Messages.list('me', {q: SUCHE, maxResults: 100, pageToken: token});
    (r.messages || []).forEach(m => ids.push(m.id));
    token = r.nextPageToken;
  } while (token && ids.length < 300);

  return ids.map(id => {
    const msg = Gmail.Users.Messages.get('me', id, {format: 'full'});
    const kopf = name => (msg.payload.headers.find(h => h.name.toLowerCase() === name) || {}).value || '';
    const von = ABSENDER.find(a => kopf('from').toLowerCase().includes(a));
    const teile = {};
    sammeln(msg.payload, teile);
    const text = teile['text/plain'] || '', html = teile['text/html'] || '';
    if (!von) return null;
    // willhaben schickt auch andere Suchagenten (z. B. Gitarren): nur Immobilien weitergeben
    if (von.includes('willhaben') && !(text + html).includes('c2c_realestate')) return null;
    return {from: von, subject: kopf('subject'), date: new Date(Number(msg.internalDate)).toISOString(),
            text: sauber(text), images: von.includes('laendleimmo') ? {} : bilder(html),
            html: von.includes('laendleimmo') ? sauber(html) : ''};
  }).filter(Boolean);
}

function sammeln(teil, out) {
  const d = teil.body && teil.body.data;
  if (d && !out[teil.mimeType]) {
    const bytes = typeof d === 'string' ? Utilities.base64DecodeWebSafe(d) : d;
    out[teil.mimeType] = Utilities.newBlob(bytes).getDataAsString('UTF-8');
  }
  (teil.parts || []).forEach(t => sammeln(t, out));
}

/** Eigene Mailadresse, Abmelde-, Bestätigungs- und Verwaltungslinks bleiben im Postfach. */
function sauber(t) {
  return t.replace(/https?:\/\/[^\s<>"']*(?:abmeld|unsubscribe|alertstop|alertedit|bestaetig|best%C3%A4tig|confirm|activate|verify)[^\s<>"']*/gi, '')
          .replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, '');
}

/** Vorschaubild je Anzeige: das Bild im Link zur Anzeige. */
function bilder(html) {
  const out = {};
  const re = /<a\b[^>]*href="([^"]+)"[^>]*>(?:(?!<\/a>)[\s\S])*?<img\b[^>]*src="(https:[^"]+)"/gi;
  for (let m; (m = re.exec(html));) {
    let ziel = m[1];
    try { ziel = decodeURIComponent(ziel); } catch (e) {}
    const id = ziel.match(/adId=(\d+)|\/detail\/(\d+)/);
    if (id && !out[id[1] || id[2]]) out[id[1] || id[2]] = m[2].replace(/&amp;/g, '&');
  }
  return out;
}
