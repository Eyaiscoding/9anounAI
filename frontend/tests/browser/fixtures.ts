import type { Page, Route } from '@playwright/test';
import { employee, founder } from '../../src/model';

export const citation = {
  source: 'Code du travail', article_number: 'Article 6-4', effective_date: 'unknown', language: 'fr',
  excerpt: "Il n'est pas permis de prévoir une période d'essai dans un contrat de travail à durée déterminée.",
  full_text: "Il est interdit la conclusion d’un contrat de travail à durée déterminée, sauf dans les cas exceptionnels.\nIl n'est pas permis de prévoir une période d'essai dans un contrat de travail à durée déterminée.",
  instrument: 'Loi n° 2025-9', instrument_date: '2025-05-21', publication_date: '2025-05-23',
  page: 1296, pdf_page: 2, source_id: 'fixture-6-4',
  source_url: 'https://lake.jort.tn/journal-officiel/fr/2025/061.pdf#page=2',
};
const trial = 'Une période d’essai de trente jours est prévue.';
const document = 'Contrat à durée déterminée\n\nArticle 1. Objet\nRemplacement temporaire d’une salariée absente.\n\nArticle 2. Durée\nDu 1er février au 30 avril 2027.\n\nArticle 3. Période d’essai\n' + trial;
export const flag = {
  clause_id: '1-3', page: 1, start: document.indexOf(trial), end: document.length, title: 'Période d’essai',
  label: 'Article 3', clause_text: trial, severity: 'red', explanation: 'Le Code du travail exclut la période d’essai en CDD.',
  cited_article: 'Code du travail, article 6-4', suggested_revision: 'Supprimer la période d’essai après relecture.', evidence: [citation],
};
const disclaimer = 'Information juridique générale. Elle ne remplace pas un avis d’avocat.';
export const contract = { flagged_clauses: [flag], overall_risk: 'medium', summary: 'Une clause à examiner.',
  disclaimer, pages: [{ page: 1, text: document }], review_status: 'complete' };
const longClause = 'La durée du remplacement et ses conditions figurent au contrat. '.repeat(12);
export const longContract = {
  ...contract, pages: [...contract.pages, { page: 2, text: 'Article 4. Autres conditions\n' + longClause }],
  flagged_clauses: [flag, { ...flag, clause_id: '2-1', page: 2, start: 29, end: 29 + longClause.length,
    title: 'Autres conditions', label: 'Article 4', clause_text: longClause, severity: 'yellow' }],
  review_status: 'incomplete', unreviewed_count: 1,
};
export const twoLawyers = [
  { id: 41, full_name: 'Maître Salma Ben Amara', specialties: ['Droit du Travail', 'Droit Social'], city: 'Tunis', is_demo: true, years_experience: 13 },
  { id: 52, full_name: 'Maître Youssef Trabelsi', specialties: ['Droit du Travail'], city: 'Tunis', is_demo: true, years_experience: 11 },
];
const user = { id: 1, full_name: 'Camille Démonstration', email: 'camille@example.com', role: 'client' };
let draft: Record<string, unknown> | undefined;
export async function installFixtures(page: Page) {
  draft = undefined;
  const fulfilled = (route: Route, json: unknown, status = 200) => route.fulfill({ json, status });
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const body = route.request().method() === 'POST' && !path.endsWith('analyze-contract') ? route.request().postDataJSON() : {};
    if (path.endsWith('analyze-contract')) {
      if (route.request().postData()?.includes('Examen_long.pdf')) return fulfilled(route, longContract);
      return fulfilled(route, contract);
    }
    if (path.endsWith('/chat')) {
      const dispute = body.question === employee;
      if (!dispute && body.question !== founder) return fulfilled(route, { detail: 'analysis_unavailable' }, 503);
      return fulfilled(route, {
        answer: dispute ? 'Réunissez le contrat, la notification écrite de la rupture et vos échanges avec l’employeur. Un avocat pourra examiner vos dates et la clause d’essai.'
          : 'Un poste permanent relève en principe du CDI. Un CDD est réservé aux exceptions prévues par le Code du travail.',
        citations: [citation], risk_level: dispute ? 'high' : 'low', needs_lawyer: dispute,
        recommended_specialty: dispute ? 'Droit Social' : null, disclaimer, analysis_ref: 'fixture',
        classification_available: true, case_brief: dispute ? {
          summary: 'Une salariée conteste la rupture de son CDD pendant la période d’essai.',
          key_facts: ['Contrat à durée déterminée', 'Rupture pendant la période d’essai'],
          legal_areas: ['Droit du Travail'],
        } : null,
      });
    }
    if (path.endsWith('/lawyers')) {
      const city = url.searchParams.get('city');
      const lawyers = city && city !== 'Tunis' ? [] : twoLawyers;
      return fulfilled(route, { count: lawyers.length, lawyers, filters_applied: { city, specialty: url.searchParams.get('specialty') } });
    }
    if (path.endsWith('/login') || path.endsWith('/signup')) {
      return body.password === 'invalide' ? fulfilled(route, { detail: 'bad_credentials' }, 401)
        : fulfilled(route, { user, access_token: 'fixture-token', token_type: 'bearer', expires_in: 3600 });
    }
    if (path.endsWith('/me')) return fulfilled(route, { user });
    if (path.endsWith('/export-pdf')) {
      if (route.request().headers().authorization !== 'Bearer fixture-token') return fulfilled(route, {}, 401);
      const response = await page.request.get('/app/Contrat_exemple.pdf');
      return route.fulfill({ contentType: 'application/pdf', body: await response.body() });
    }
    const selected = twoLawyers[1];
    if (path.endsWith('/request')) {
      if (body.lawyer_id !== selected.id || !route.request().headers().authorization) return fulfilled(route, {}, 422);
      draft = body.draft;
    }
    const dossier = { id: 7, original_question: employee, reviewed_draft: draft, ai_summary: 'Résumé de l’analyse.',
      cited_articles: [citation], status: 'matched', risk_level: 'high' };
    const match = { lawyer_id: selected.id, lawyer: selected, status: 'pending' };
    if (path.endsWith('/request')) return fulfilled(route, { case_id: 7, case: dossier, match });
    if (path.endsWith('/cases/7')) return fulfilled(route, { case: dossier, matches: [match] });
    return fulfilled(route, { detail: 'fixture_inconnue' }, 404);
  });
}

export async function uploadReference(page: Page) {
  await page.locator('input[type=file]').setInputFiles({
    name: 'Contrat_CDD.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.6 visual fixture'),
  });
  await page.getByRole('button', { name: 'Analyser le contrat' }).click();
}

