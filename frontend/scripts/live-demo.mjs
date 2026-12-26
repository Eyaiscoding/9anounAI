import { chromium } from 'playwright';
import { copyFile, mkdir, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const baseURL = process.env.JURY_URL ?? 'http://127.0.0.1:8000';
const target = resolve(process.env.JURY_OUT ?? '../.verification/live');
const channel = process.env.PLAYWRIGHT_CHANNEL || undefined;
const fixtures = await fetch(new URL('/api/lawyers?city=Tunis&specialty=Droit%20du%20Travail', baseURL)).then(r => r.json());
if (fixtures.count < 2 || fixtures.lawyers.some(lawyer => !lawyer.is_demo)) {
  throw new Error('La répétition doit utiliser la base isolée avec ses deux profils fictifs.');
}
await mkdir(target, { recursive: true });
const record = process.env.JURY_RECORD === '1';
const browser = await chromium.launch({ channel, headless: true });
const context = await browser.newContext({
  baseURL, viewport: { width: 1440, height: 900 },
  ...(record ? { recordVideo: { dir: target, size: { width: 1440, height: 900 } } } : {}),
});
const page = await context.newPage();
const video = page.video();
const videoPath = video ? await video.path() : undefined;
const created = performance.now();
const timings = { waitingIntervals: [] };
const captions = [];
let started;
let completed = false;
const stamp = value => new Date(Math.max(0, value)).toISOString().slice(11, 23);
const time = () => Math.round((performance.now() - started) / 10) / 100;
const caption = text => captions.push({ timestamp: performance.now() - started, text });
const button = name => page.getByRole('button', { name, exact: true });
const heading = name => page.getByRole('heading', { name, exact: true });
const navigation = label => page.getByRole('navigation').getByRole('link', { name: label, exact: true });
const waitFor = locator => locator.waitFor({ state: 'visible', timeout: 115_000 });

async function capture(name) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: resolve(target, name + '.png') });
}

async function analysisClick(label, endpoint) {
  const pending = page.waitForResponse(response => response.url().endsWith(endpoint)
    && response.request().method() === 'POST', { timeout: 115_000 });
  const begin = time();
  await button(label).click();
  const response = await pending;
  timings.waitingIntervals.push([begin, time()]);
  if (!response.ok()) throw new Error(endpoint + ' HTTP ' + response.status());
  return response.json();
}

try {
  await page.goto('/app/compte/connexion');
  const password = process.env.JURY_PASSWORD ?? 'Repetition-fictive-2026';
  const email = process.env.JURY_EMAIL ?? 'jury-verification@example.com';
  const account = await context.request.post('/api/auth/signup', {
    data: { full_name: 'Camille Démonstration', email, password },
  });
  if (![200, 409].includes(account.status())) throw new Error('Compte fictif indisponible.');
  await page.getByLabel('Adresse e-mail').fill(email);
  await page.getByLabel('Mot de passe', { exact: true }).fill(password);
  await button('Me connecter').click();
  await page.getByText('Camille Démonstration', { exact: true }).waitFor();
  await navigation('Contrats').click();
  started = performance.now();
  timings.videoLeadSeconds = (started - created) / 1000;
  caption('Lecture d’un contrat de remplacement fictif.');
  await button('Utiliser le contrat d’exemple').click();
  const result = await analysisClick('Analyser le contrat', '/api/analyze-contract');
  await waitFor(heading('Analyse du contrat'));
  timings.contract = time();
  timings.contractFlags = result.flagged_clauses.length;
  timings.contractReview = result.review_status;
  const evidence = result.flagged_clauses.find(flag => flag.evidence.some(e => e.article_number === 'Article 6-4'));
  if (!evidence) {
    await capture('contrat-service-reel');
    throw new Error('Le modèle n’a pas produit de constat étayé par l’article 6-4.');
  }
  await capture('contrat-rendu');
  caption('La clause d’essai est reliée au passage de l’article 6-4.');
  await page.getByRole('button', { name: 'Code du travail, article 6-4', exact: true }).first().click();
  await capture('contrat-service-reel');
  timings.contractAt = time();

  caption('La question du fondateur est posée séparément.');
  await navigation('Questions').click();
  await button('Recruter en CDD pour un poste permanent').click();
  const founder = await analysisClick('Envoyer la question', '/api/chat');
  if (!founder.citations.some(c => c.article_number === 'Article 6-4')) {
    timings.founderSources = founder.citations.map(c => c.article_number);
    await capture('question-fondateur-sans-preuve');
    throw new Error('Source 6-4 absente de la réponse du fondateur.');
  }
  await page.getByRole('button', { name: 'Code du travail, article 6-4', exact: true }).first().click();
  await capture('question-fondateur');
  await page.getByText('Publication au JORT', { exact: true }).first().scrollIntoViewIfNeeded();
  await capture('source-datee');
  timings.founderAt = time();

  caption('La contestation de la rupture ouvre un brouillon de dossier.');
  await button('Préparer un dossier après une rupture de CDD').click();
  const employee = await analysisClick('Envoyer la question', '/api/chat');
  timings.employeeRisk = employee.risk_level;
  timings.employeeBrief = !!employee.case_brief;
  const prepare = page.locator('.turn').last().getByRole('button', { name: 'Préparer mon dossier', exact: true });
  await waitFor(prepare);
  await prepare.click();
  await page.getByLabel('Votre déclaration').fill('Je conteste la rupture de mon CDD. La date de notification reste à confirmer.');
  await button('Choisir un avocat').click();
  const choices = page.getByRole('button', { name: 'Demander un rendez-vous', exact: true });
  await waitFor(choices.nth(1));
  await capture('avocats-service-reel');
  caption('Deux profils d’exemple à Tunis. La personne choisit l’avocat et relit sa déclaration.');
  await choices.nth(1).click();
  await button('Relire la demande').click();
  await page.getByRole('checkbox', { name: 'Je confirme le contenu et le profil choisi.' }).check();
  const submitAt = time();
  await button('Enregistrer la demande').click();
  await waitFor(heading('Demande enregistrée'));
  timings.saveAndCase = Math.round((time() - submitAt) * 100) / 100;
  const pendingPdf = page.waitForEvent('download', { timeout: 30_000 });
  await button('Télécharger la fiche PDF').click();
  const pdf = await pendingPdf;
  await pdf.saveAs(resolve(target, 'fiche-service-reel.pdf'));
  await capture('demande-service-reel');
  timings.end = time();
  completed = true;
  caption('La demande est enregistrée en attente. La fiche PDF est téléchargée.');
  if (record) await page.waitForTimeout(1500);
} finally {
  await context.close();
  await browser.close();
  await writeFile(resolve(target, 'mesures.json'), JSON.stringify({ ...timings, completed }, null, 2));
  if (videoPath && started) {
    const length = Math.max(120_000, (timings.end ?? 120) * 1000 + 500);
    await copyFile(videoPath, resolve(target, 'repetition-brute.webm'));
    await writeFile(resolve(target, 'repetition-fr.vtt'), 'WEBVTT\n\n' + captions.map((item, index) =>
      stamp(item.timestamp) + ' --> ' + stamp(captions[index + 1]?.timestamp ?? length) + '\n' + item.text,
    ).join('\n\n') + '\n');
  }
  console.log(JSON.stringify({ ...timings, completed }));
}

