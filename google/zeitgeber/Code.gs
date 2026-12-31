/**
 * Startet den Abruf bei GitHub, weil GitHubs eigener Zeitplan oft Stunden zu spät kommt.
 * Ein Auslöser ruft start() jede Stunde auf. Angestoßen wird nur um 6, 12 und 18 Uhr,
 * eine Stunde später noch einmal als Reserve. GitHub prüft selbst, ob wirklich ein Lauf fällig ist.
 * Der Schlüssel (Token) steht nur in den Skripteigenschaften unter GITHUB_TOKEN, nie hier im Code.
 */
const ADRESSE = 'https://api.github.com/repos/rou-sto/wohnungen-wien-vbg/actions/workflows/update.yml/dispatches';
const STUNDEN = [6, 7, 12, 13, 18, 19];

function start() {
  const stunde = Number(Utilities.formatDate(new Date(), 'Europe/Vienna', 'H'));
  if (STUNDEN.includes(stunde)) anstossen();
}

/** Zum Ausprobieren im Editor: stößt sofort an, egal wie spät es ist. */
function test() {
  anstossen();
  console.log('GitHub hat den Anstoß angenommen.');
}

function anstossen() {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) throw new Error('Skripteigenschaft GITHUB_TOKEN fehlt.');
  const antwort = UrlFetchApp.fetch(ADRESSE, {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: {Authorization: 'Bearer ' + token.trim(), Accept: 'application/vnd.github+json'},
    payload: JSON.stringify({ref: 'main', inputs: {nur_wenn_faellig: 'true'}}),
  });
  const code = antwort.getResponseCode();
  if (code !== 200 && code !== 204) throw new Error('GitHub antwortet mit ' + code + ': ' + antwort.getContentText().slice(0, 200));
}
