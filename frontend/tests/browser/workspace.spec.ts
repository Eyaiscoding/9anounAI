import { expect, test, type Page } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { installFixtures, uploadReference } from './fixtures';

const screens = '../.verification/screens';
async function capture(page: Page, name: string, fullPage = true) {
  await page.mouse.move(1, 1);
  await page.evaluate(() => document.fonts.ready);
  await mkdir(screens, { recursive: true });
  await page.screenshot({ path: screens + '/' + name + '.png', fullPage, animations: 'disabled' });
}
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.scrollingElement!.scrollWidth <= innerWidth)).toBe(true);
}
async function contract(page: Page) {
  await page.goto('/app/');
  await uploadReference(page);
  await expect(page.getByRole('heading', { name: 'Analyse du contrat' })).toBeVisible();
}
async function go(page: Page, label: string) {
  const menu = page.getByRole('button', { name: 'Menu', exact: true });
  if (await menu.isVisible()) await menu.click();
  await page.getByRole('navigation').getByRole('link', { name: label, exact: true }).click();
}

for (const layout of [{ width: 1568, height: 1003, dpr: 1 }, { width: 420, height: 936, dpr: 2 }]) {
  test('approved reference and disclosures at ' + layout.width, async ({ browser }) => {
    const page = await browser.newPage({ viewport: layout, deviceScaleFactor: layout.dpr, baseURL: 'http://127.0.0.1:5173' });
    await installFixtures(page);
    await contract(page);
    const target = layout.width === 420 ? 25 : 112;
    const title = (await page.locator('h1').boundingBox())!;
    expect(Math.abs(title.x - target)).toBeLessThan(4);
    const panel = (await page.locator('.findings-panel').boundingBox())!;
    if (layout.width > 420) {
      expect(Math.abs(panel.x - 1020)).toBeLessThan(8);
      expect(Math.abs((await page.locator('.contract-paper').boundingBox())!.y - 340)).toBeLessThan(8);
    }
    await noOverflow(page);
    await capture(page, 'reference-' + layout.width, false);
    await page.getByRole('button', { name: 'Code du travail, article 6-4' }).click();
    await expect(page.getByText('1296 du JORT')).toBeVisible();
    await page.getByRole('button', { name: 'Afficher le texte de l’article' }).click();
    if (layout.width === 420) {
      await page.getByRole('button', { name: 'Voir dans le contrat' }).click();
      await expect(page.locator('#passage-0')).toBeFocused();
      await page.getByRole('button', { name: 'Retour à la clause' }).click();
      await expect(page.getByRole('button', { name: 'Voir dans le contrat' })).toBeFocused();
    }
    const originalDownload = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Télécharger le PDF original' }).click();
    expect((await originalDownload).suggestedFilename()).toBe('Contrat_CDD.pdf');
    await page.close();
  });
}

for (const viewport of [{ width: 1440, height: 900 }, { width: 1366, height: 768 }, { width: 768, height: 1024 },
  { width: 390, height: 844 }, { width: 360, height: 800 }]) {
  test('reflows at ' + viewport.width, async ({ page }) => {
    await page.setViewportSize(viewport);
    await installFixtures(page);
    await contract(page);
    await noOverflow(page);
    await capture(page, 'contract-' + viewport.width, false);
    const icons = await page.locator('svg, [class*=icon], img').count();
    expect(icons).toBe(0);
    await page.getByRole('button', { name: 'Remplacer le contrat' }).click();
    await page.locator('input[type=file]').setInputFiles({
      name: 'Examen_long.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.6 long fixture'),
    });
    await page.getByRole('button', { name: 'Analyser le contrat' }).click();
    await expect(page.getByRole('alert')).toContainText('Analyse incomplète');
    await page.getByRole('button', { name: 'Voir les autres clauses' }).click();
    await page.getByRole('button', { name: 'Autres conditions · À vérifier' }).click();
    await expect(page.locator('.finding-title')).toHaveText('Autres conditions');
    await noOverflow(page);
    if (viewport.width === 360) await capture(page, 'multi-360');
  });
}

for (const width of [1440, 390]) {
  test('complete workflow and page captures at ' + width, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    await installFixtures(page);
    await page.goto('/app/');
    await noOverflow(page); await capture(page, 'upload-' + width);
    await go(page, 'Questions');
    await capture(page, 'questions-empty-' + width);
    await page.getByLabel('Votre question').fill('Question sans réponse');
    await page.getByRole('button', { name: 'Envoyer la question' }).click();
    await expect(page.getByRole('alert')).toContainText('temporairement');
    await capture(page, 'questions-error-' + width);
    await page.getByRole('button', { name: 'Recruter en CDD', exact: false }).click();
    await page.getByRole('button', { name: 'Envoyer la question' }).click();
    await expect(page.getByText('Un poste permanent relève en principe', { exact: false })).toBeVisible();
    await page.getByRole('button', { name: 'Préparer un dossier après une rupture de CDD' }).click();
    await page.getByRole('button', { name: 'Envoyer la question' }).click();
    await expect(page.getByRole('button', { name: 'Préparer mon dossier' })).toBeVisible();
    await noOverflow(page); await capture(page, 'questions-' + width);
    await page.getByRole('button', { name: 'Préparer mon dossier' }).click();
    await expect(page.getByLabel('Votre déclaration')).toHaveValue(/Mon employeur a rompu mon CDD/);
    await page.getByLabel('Votre déclaration').fill('Déclaration révisée, pièces à réunir.');
    await capture(page, 'dossier-' + width);
    await page.getByRole('button', { name: 'Choisir un avocat' }).click();
    await expect(page.getByText('Maître Youssef Trabelsi')).toBeVisible();
    await page.getByLabel('Ville').fill('Ville absente');
    await page.getByRole('button', { name: 'Rechercher' }).click();
    await expect(page.getByText('Aucun profil ne correspond à ces filtres.')).toBeVisible();
    await capture(page, 'avocats-vide-' + width);
    await page.getByRole('button', { name: 'Étendre la recherche à toutes les villes' }).click();
    await expect(page.getByText('Maître Youssef Trabelsi')).toBeVisible();
    await noOverflow(page); await capture(page, 'avocats-' + width);
    await page.getByRole('button', { name: 'Demander un rendez-vous' }).nth(1).click();
    await page.getByRole('button', { name: width === 390 ? 'Relire la demande' : 'Se connecter pour continuer' }).click();
    await expect(page.getByRole('heading', { name: 'Se connecter' })).toBeVisible();
    await capture(page, 'connexion-' + width);
    await page.getByRole('link', { name: 'Créer un compte' }).click();
    await expect(page.getByRole('heading', { name: 'Créer un compte' })).toHaveCSS('text-align', 'center');
    const signupCenter = await page.locator('main form').evaluate(form => {
      const { x, width } = form.getBoundingClientRect();
      return x + width / 2;
    });
    expect(Math.abs(signupCenter - width / 2)).toBeLessThanOrEqual(1);
    await noOverflow(page);
    await capture(page, 'inscription-' + width);
    await page.getByRole('link', { name: 'J’ai déjà un compte' }).click();
    await page.getByLabel('Adresse e-mail').fill('camille@example.com');
    await page.getByLabel('Mot de passe', { exact: true }).fill('invalide');
    await page.getByRole('button', { name: 'Me connecter' }).click();
    await expect(page.getByRole('alert')).toContainText('incorrect');
    await page.getByLabel('Mot de passe', { exact: true }).fill('exemple-1234');
    await page.getByRole('button', { name: 'Me connecter' }).click();
    await expect(page.getByLabel('Votre déclaration')).toHaveValue('Déclaration révisée, pièces à réunir.');
    await page.getByRole('button', { name: 'Relire la demande' }).click();
    await expect(page.getByRole('heading', { name: 'Relire la demande' })).toBeVisible();
    await capture(page, 'confirmation-' + width);
    const submit = page.getByRole('button', { name: 'Enregistrer la demande' });
    await expect(submit).toBeDisabled();
    await page.getByRole('checkbox', { name: 'Je confirme le contenu et le profil choisi.' }).check();
    await submit.click();
    await expect(page.getByRole('heading', { name: 'Demande enregistrée' })).toBeVisible();
    await expect(page.getByText('Déclaration révisée, pièces à réunir.')).toBeVisible();
    await noOverflow(page); await capture(page, 'fiche-' + width);
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Télécharger la fiche PDF' }).click();
    expect((await download).suggestedFilename()).toBe('dossier-7.pdf');
    await go(page, 'Mon compte');
    await expect(page.getByText('Camille Démonstration')).toBeVisible();
    await capture(page, 'compte-' + width);
    await page.getByRole('button', { name: 'Me déconnecter' }).click();
    await page.goto('/app/dossier/7');
    await expect(page.getByRole('button', { name: 'Se connecter' })).toBeVisible();
  });
}


test('keyboard, tablet menu and 200 percent zoom-equivalent layout', async ({ page }) => {
  await page.setViewportSize({ width: 720, height: 450 });
  await installFixtures(page);
  await page.goto('/app/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Aller au contenu' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: '9anounAI' })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Menu' })).toBeFocused();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Contrats' })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Menu' })).toBeFocused();
  await noOverflow(page);
  await capture(page, 'clavier-reflow-720');
});

test('expired session preserves the same account draft and clears consent', async ({ page }) => {
  await installFixtures(page);
  await page.goto('/app/compte/connexion');
  await page.getByLabel('Adresse e-mail').fill('camille@example.com');
  await page.getByLabel('Mot de passe', { exact: true }).fill('exemple-1234');
  await page.getByRole('button', { name: 'Me connecter' }).click();
  await page.getByText('Camille Démonstration').waitFor();
  await go(page, 'Avocats');
  await page.getByRole('button', { name: 'Demander un rendez-vous' }).nth(1).click();
  await page.getByLabel('Question à l’origine du dossier').fill('Je souhaite faire relire mon CDD.');
  await page.getByLabel('Votre déclaration').fill('Une déclaration temporaire à conserver.');
  await page.getByRole('button', { name: 'Relire la demande' }).click();
  await page.route('**/api/matchmaking/request', route => route.fulfill({ status: 401, json: { detail: 'expired' } }), { times: 1 });
  await page.getByRole('checkbox', { name: 'Je confirme le contenu et le profil choisi.' }).check();
  await page.getByRole('button', { name: 'Enregistrer la demande' }).click();
  await expect(page.getByRole('alert')).toContainText('Votre session a expiré');
  await capture(page, 'session-expiree');
  await page.getByLabel('Adresse e-mail').fill('camille@example.com');
  await page.getByLabel('Mot de passe', { exact: true }).fill('exemple-1234');
  await page.getByRole('button', { name: 'Me connecter' }).click();
  await expect(page.getByLabel('Votre déclaration')).toHaveValue('Une déclaration temporaire à conserver.');
  await page.getByRole('button', { name: 'Relire la demande' }).click();
  await expect(page.getByRole('button', { name: 'Enregistrer la demande' })).toBeDisabled();
});
