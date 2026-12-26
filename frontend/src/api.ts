import { z } from 'zod';

const textOrNull = z.string().nullish();
const numOrNull = z.number().nullish();
const risk = z.enum(['low', 'medium', 'high']);
const citation = z.object({
  source: z.string(), article_number: z.string(), effective_date: textOrNull,
  language: z.enum(['fr', 'ar']), excerpt: textOrNull, full_text: textOrNull, source_id: textOrNull,
  source_url: textOrNull, instrument: textOrNull, instrument_date: textOrNull,
  publication_date: textOrNull, review_date: textOrNull, version_status: textOrNull,
  page: numOrNull, pdf_page: numOrNull,
});
const brief = z.object({ summary: z.string(), key_facts: z.array(z.string()), legal_areas: z.array(z.string()) });
const chat = z.object({
  answer: z.string(), citations: z.array(citation), risk_level: risk, needs_lawyer: z.boolean(),
  recommended_specialty: textOrNull, case_brief: brief.nullish(), disclaimer: z.string(),
  classification_available: z.boolean().optional(), analysis_ref: textOrNull,
});
const clause = z.object({
  clause_text: z.string(), severity: z.enum(['green', 'yellow', 'red']), explanation: z.string(),
  cited_article: textOrNull, suggested_revision: textOrNull, evidence: z.array(citation).default([]),
  verification_method: z.literal('statutory_check').nullish(),
  clause_id: textOrNull, page: numOrNull, start: numOrNull, end: numOrNull, label: textOrNull, title: textOrNull,
});
const contract = z.object({
  flagged_clauses: z.array(clause), overall_risk: risk, summary: z.string(), disclaimer: z.string(),
  pages: z.array(z.object({ page: z.number(), text: z.string() })).default([]),
  review_status: z.enum(['complete', 'incomplete']).optional(), unreviewed_count: z.number().optional(),
});
const user = z.object({ id: z.number().int(), full_name: z.string(), email: z.string(), role: z.string() });
const auth = z.object({
  user, access_token: z.string().min(1), token_type: z.string().refine(t => t.toLowerCase() === 'bearer'),
  expires_in: z.number().positive(),
});
const lawyer = z.object({
  id: z.number().int(), full_name: z.string(), specialties: z.array(z.string()), city: z.string(),
  is_demo: z.boolean().optional(), years_experience: numOrNull, hourly_rate_tnd: numOrNull,
  address: textOrNull, verified: z.boolean().optional(), accepting_cases: z.boolean().optional(),
});
const review = z.object({
  statement: z.string(), facts: z.string(), missing_dates: z.string(), questions: z.string(),
  documents: z.string(), contract_excerpt: textOrNull,
});
const dossier = z.object({
  id: z.number().int(), user_name: textOrNull, original_question: z.string(), ai_summary: textOrNull,
  reviewed_draft: review.nullish(), cited_articles: z.array(citation).default([]), status: z.string(), risk_level: risk,
});
const match = z.object({ lawyer: lawyer.nullish(), lawyer_id: z.number().int(), status: z.string() });
const health = z.object({
  status: z.string(), indexed_articles: z.number(), database_ready: z.boolean(), version: z.string(),
  ollama_model: textOrNull, embedding_model: textOrNull, last_etl_run: textOrNull,
});

export type Citation = z.infer<typeof citation>;
export type Chat = z.infer<typeof chat>;
export type Contract = z.infer<typeof contract>;
export type Clause = z.infer<typeof clause>;
export type User = z.infer<typeof user>;
export type Lawyer = z.infer<typeof lawyer>;
export type Review = z.infer<typeof review>;
export type Dossier = z.infer<typeof dossier>;
export type Match = z.infer<typeof match>;

const messages: Record<string, string> = {
  pdf_encrypted: 'Ce PDF est protégé par un mot de passe. Essayez une copie non protégée.',
  pdf_corrupt: 'Ce PDF semble endommagé. Essayez une autre copie.',
  pdf_unreadable: 'Le texte de ce PDF est illisible. Essayez une version avec du texte sélectionnable.',
  bad_credentials: 'L’adresse e-mail ou le mot de passe est incorrect.',
  invalid_email: 'Saisissez une adresse e-mail valide.',
  email_exists: 'Cette adresse e-mail est déjà utilisée. Vous pouvez vous connecter.',
  lawyer_unavailable: 'Ce profil est indisponible. Retournez à la liste des avocats.',
  model_busy: 'Une analyse est déjà en cours sur le serveur. Réessayez dans un instant.',
  analysis_unavailable: 'Le service d’analyse est temporairement indisponible. Réessayez après avoir vérifié le service local.',
};
const statusMessages: Record<number, string> = {
  400: 'Vérifiez les données saisies et réessayez.',
  401: 'Votre session a expiré. Connectez-vous pour reprendre.',
  403: 'Votre compte n’a pas accès à cette page.',
  404: 'Cette ressource est introuvable.',
  409: 'Cette demande est en conflit avec une demande existante. Vérifiez les données avant de réessayer.',
  413: 'Le fichier dépasse la limite de 10 Mio.',
  422: 'Vérifiez les données saisies ou le format du fichier.',
  429: 'Trop de demandes. Patientez un instant avant de réessayer.',
};

export class ApiError extends Error {
  constructor(readonly status: number, readonly code?: string, message?: string) {
    super(message ?? (code && messages[code]) ?? statusMessages[status]
      ?? (status >= 500 ? 'Le service est temporairement indisponible.' : 'Une erreur est survenue.'));
  }
}

async function request(path: string, options: RequestInit = {}, token?: string, timeout = 115_000) {
  const headers = new Headers(options.headers);
  if (token) headers.set('Authorization', 'Bearer ' + token);
  let response: Response;
  try {
    const limit = AbortSignal.timeout(timeout);
    const signal = options.signal ? AbortSignal.any([options.signal, limit]) : limit;
    response = await fetch('/api' + path, { ...options, signal, headers, cache: 'no-store' });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    const timeout = error instanceof DOMException && error.name === 'TimeoutError';
    throw new ApiError(0, undefined, timeout
      ? 'Le délai d’attente est dépassé. Le serveur traite peut-être encore la demande.'
      : 'La connexion au serveur a échoué. Vérifiez le service local.');
  }
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const error = z.object({ detail: z.string() }).safeParse(payload);
    throw new ApiError(response.status, error.success ? error.data.detail : undefined);
  }
  return response;
}

async function checked<T>(schema: z.ZodType<T, z.ZodTypeDef, unknown>, url: string, init?: RequestInit, token?: string): Promise<T> {
  const response = await request(url, init, token);
  const result = schema.safeParse(await response.json().catch(() => null));
  if (!result.success) throw new ApiError(0, undefined, 'La réponse du serveur est illisible. Réessayez.');
  return result.data;
}

const json = (value: unknown, signal?: AbortSignal): RequestInit =>
  ({ method: 'POST', body: JSON.stringify(value), headers: { 'Content-Type': 'application/json' }, signal });

export const api = {
  health: (signal?: AbortSignal) => checked(health, '/health', { signal }),
  chat: (question: string, context: string | undefined, signal: AbortSignal) =>
    checked<Chat>(chat, '/chat', json({ question, language: 'fr', context }, signal)),
  contract: (file: File, signal: AbortSignal) => {
    const data = new FormData();
    data.set('file', file);
    return checked<Contract>(contract, '/analyze-contract', { method: 'POST', body: data, signal });
  },
  auth: (kind: 'login' | 'signup', credentials: { email: string; password: string; full_name?: string }, signal: AbortSignal) =>
    checked<z.infer<typeof auth>>(auth, '/auth/' + kind, json(credentials, signal)),
  me: (token: string, signal: AbortSignal) => checked(z.object({ user }), '/auth/me', { signal }, token),
  lawyers: (specialty: string, city: string, signal: AbortSignal) => {
    const params = new URLSearchParams({ limit: '20' });
    if (specialty) params.set('specialty', specialty);
    if (city) params.set('city', city);
    return checked(z.object({ count: z.number(), lawyers: z.array(lawyer),
      filters_applied: z.object({ specialty: textOrNull, city: textOrNull }) }), '/lawyers?' + params, { signal });
  },
  save: (payload: { question: string; lawyer_id: number; city_preference?: string; analysis_ref?: string;
                    request_id: string; draft: Review; include_ai_summary?: boolean }, token: string, signal: AbortSignal) =>
    checked(z.object({ case_id: z.number().int(), case: dossier, match }), '/matchmaking/request', json({ ...payload, language: 'fr' }, signal), token),
  case: (id: number, token: string, signal: AbortSignal) =>
    checked(z.object({ case: dossier, matches: z.array(match) }), '/matchmaking/cases/' + id, { signal }, token),
  pdf: async (id: number, token: string, signal: AbortSignal) => {
    const response = await request('/matchmaking/cases/' + id + '/export-pdf', { signal }, token, 30_000);
    if (response.headers.get('content-type')?.split(';')[0] !== 'application/pdf') throw new ApiError(0, undefined, 'La fiche PDF est illisible.');
    const blob = await response.blob();
    if ((await blob.slice(0, 5).text()) !== '%PDF-') throw new ApiError(0, undefined, 'La fiche PDF est illisible.');
    return blob;
  },
};

export function explain(error: unknown) {
  return error instanceof ApiError ? error.message : 'Une erreur est survenue. Réessayez.';
}

