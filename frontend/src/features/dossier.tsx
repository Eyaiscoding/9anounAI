import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, explain, type Dossier, type Match, type Review } from '../api';
import { downloadBlob, risks } from '../model';
import { useApp, useRequest } from '../state';
import { ActionRow, Disclaimer, DocumentSheet, EvidenceBlock, FormField, PageHeader, ReadingColumn, Status, TextDisclosure, WorkspaceGrid } from '../ui';
import { LawyerFacts } from './lawyers';

const fields = [
  { key: 'statement', label: 'Votre déclaration', max: 6000, rows: 4 },
  { key: 'facts', label: 'Faits rapportés', max: 6000, rows: 3 },
  { key: 'missing_dates', label: 'Dates à préciser', max: 3000, rows: 2 },
  { key: 'questions', label: 'Questions pour l’avocat', max: 3000, rows: 2 },
  { key: 'documents', label: 'Pièces à préparer', max: 3000, rows: 3 },
] as const;

function SavedFields({ review }: { review: Review }) {
  return <>
    {fields.map(field => review[field.key] && <section className="case-section" key={field.key}>
      <h3>{field.label}</h3><p className="verbatim">{review[field.key]}</p>
    </section>)}
    {review.contract_excerpt && <section className="case-section"><h3>Extrait du contrat</h3><blockquote>{review.contract_excerpt}</blockquote></section>}
  </>;
}

export function ReviewPage() {
  const app = useApp();
  const navigate = useNavigate();
  const { begin, cancel } = useRequest();
  const [finalReview, setFinalReview] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const [error, setError] = useState('');
  const draft = app.draft;
  if (!draft) return <>
    <PageHeader title="Préparer mon dossier" />
    <ReadingColumn className="account-form">
      <p>Commencez par une question juridique ou choisissez un avocat.</p>
      <ActionRow><Link className="button" to="/questions">Poser une question</Link><Link to="/avocats">Trouver un avocat</Link></ActionRow>
    </ReadingColumn>
  </>;

  const update = (update: Partial<Review>) => app.setDraft({ ...draft, review: { ...draft.review, ...update } });
  const ready = draft.question.trim().length >= 10 && draft.question.trim().length <= 2000 && !!draft.review.statement.trim();
  function requireSignIn() {
    setFinalReview(false); setConfirm(false);
    app.setReturnTo('/dossier'); navigate('/compte/connexion');
  }

  async function submit() {
    const lawyer = draft?.lawyer;
    if (!draft || !ready || !confirm || !lawyer || submitting.current) return;
    if (!app.session || Date.now() >= app.session.expires) { app.expire(); requireSignIn(); return; }
    const token = app.session.token;
    const body = { question: draft.question.trim(), lawyer_id: lawyer.id, city_preference: draft.city || undefined,
      analysis_ref: draft.analysisRef, draft: draft.review, include_ai_summary: draft.includeAiSummary };
    const serialized = JSON.stringify(body);
    const key = app.attempt?.body === serialized ? app.attempt.key : crypto.randomUUID();
    app.setAttempt({ body: serialized, key });
    submitting.current = true;
    setBusy(true); setError('');
    const signal = begin();
    try {
      const saved = await api.save({ ...body, request_id: key }, token, signal);
      if (!signal.aborted) {
        app.setDraft(undefined); app.setAttempt(undefined); navigate('/dossier/' + saved.case_id);
      }
    } catch (err) {
      if (signal.aborted) return;
      setConfirm(false);
      if (err instanceof ApiError && err.status === 401) { app.expire(); requireSignIn(); }
      else setError(explain(err));
    } finally { submitting.current = false; if (!signal.aborted) setBusy(false); }
  }

  return <>
    <PageHeader title={finalReview ? 'Relire la demande' : 'Préparer mon dossier'}>
      {finalReview ? <p>Vérifiez ce qui sera enregistré avec votre demande.</p> : <p>Relisez ou retirez les informations que vous souhaitez transmettre.</p>}
    </PageHeader>
    <WorkspaceGrid>
      <DocumentSheet>
        {finalReview ? <>
          <h2>Contenu de la demande</h2>
          <section className="case-section"><h3>Question à l’origine du dossier</h3><p className="verbatim">{draft.question}</p></section>
          <SavedFields review={draft.review} />
          <button className="text-button" type="button" disabled={busy} onClick={() => {
            setFinalReview(false); setConfirm(false); setError('');
          }}>Modifier le dossier</button>
        </> : <form id="review-form" onSubmit={event => {
          event.preventDefault(); if (!ready) return;
          if (!draft.lawyer) { navigate('/avocats'); return; }
          if (!app.session || Date.now() >= app.session.expires) { requireSignIn(); return; }
          setFinalReview(true); setConfirm(false); setError('');
          requestAnimationFrame(() => document.querySelector<HTMLElement>('.page-header h1')?.focus());
        }}>
          <h2>Éléments du dossier</h2>
          <FormField label="Question à l’origine du dossier" hint="De 10 à 2 000 caractères. Vous pouvez retirer les informations personnelles.">
            {field => <textarea {...field} required minLength={10} maxLength={2000} rows={3}
              value={draft.question} onChange={event => app.setDraft({ ...draft, question: event.target.value })} />}
          </FormField>
          {fields.map(({ key, label, max, rows }) => <FormField key={key} label={label}>
            {field => <textarea {...field} maxLength={max} rows={rows} required={key === 'statement'}
              value={draft.review[key]} onChange={event => update({ [key]: event.target.value })} />}
          </FormField>)}
          {draft.sourceExcerpt && <section className="case-section">
            <h3>Extrait du contrat</h3>
            <TextDisclosure label="Afficher l’extrait proposé" closeLabel="Masquer l’extrait proposé">
              <blockquote>{draft.sourceExcerpt}</blockquote>
            </TextDisclosure>
            {draft.sourceExcerpt.length <= 5000 ? <label className="check-line">
              <input type="checkbox" checked={!!draft.review.contract_excerpt}
                onChange={event => update({ contract_excerpt: event.target.checked ? draft.sourceExcerpt : null })} />
              Joindre cet extrait au dossier
            </label> : <p>L’extrait dépasse 5 000 caractères. Copiez les lignes utiles dans votre déclaration.</p>}
          </section>}
          <ActionRow className="mobile-review-action">
            <button type="submit" className="button" disabled={!ready}>{draft.lawyer ? 'Relire la demande' : 'Choisir un avocat'}</button>
          </ActionRow>
        </form>}
      </DocumentSheet>
      <ReadingColumn>
        <h2>Avocat choisi</h2>
        {draft.lawyer ? <><h3>{draft.lawyer.full_name}</h3><LawyerFacts lawyer={draft.lawyer} /></>
          : <p>Choisissez un profil dans la spécialité qui vous convient.</p>}
        {!busy && <Link to="/avocats">{draft.lawyer ? 'Changer d’avocat' : 'Rechercher un avocat'}</Link>}
        {draft.aiSummary && <>
          <TextDisclosure label="Lire le résumé de l’analyse" closeLabel="Masquer le résumé de l’analyse">
            <p>{draft.aiSummary}</p>
          </TextDisclosure>
          <label className="check-line">
            <input type="checkbox" checked={draft.includeAiSummary !== false} disabled={busy}
              onChange={event => { app.setDraft({ ...draft, includeAiSummary: event.target.checked }); setConfirm(false); }} />
            Inclure le résumé de l’analyse
          </label>
        </>}
        {draft.sources.length > 0 && <section className="case-section">
          <h3>Passages justificatifs</h3>
          {draft.sources.map((source, index) => <EvidenceBlock key={index} citation={source} />)}
        </section>}
        {finalReview ? <>
          <p className="case-section">La demande sera associée à {app.session?.user.full_name ?? 'votre compte'}{app.session ? " (" + app.session.user.email + ")" : ""}. Son statut sera « En attente ».</p>
          <label className="check-line"><input type="checkbox" checked={confirm} disabled={busy}
            onChange={event => setConfirm(event.target.checked)} />Je confirme le contenu et le profil choisi.</label>
          <Status error>{error}</Status>
          <Status>{busy ? 'Enregistrement de la demande…' : ''}</Status>
          <ActionRow>
            <button className="button" type="button" disabled={!confirm || busy} onClick={() => void submit()}>Enregistrer la demande</button>
            {busy && <button className="text-button" type="button" onClick={() => {
              cancel(); setBusy(false); setConfirm(false);
              setError('Vérification interrompue. Confirmez de nouveau pour retrouver le résultat de cette demande.');
            }}>Arrêter l’attente</button>}
          </ActionRow>
        </> : <ActionRow className="desktop-review-action">
          <button type="submit" form="review-form" className="button" disabled={!ready}>
            {draft.lawyer ? (app.session ? 'Relire la demande' : 'Se connecter pour continuer') : 'Choisir un avocat'}
          </button>
        </ActionRow>}
        <Disclaimer>Information juridique générale. Elle ne remplace pas un avis d’avocat.</Disclaimer>
      </ReadingColumn>
    </WorkspaceGrid>
  </>;
}

export function CasePage() {
  const app = useApp();
  const { caseId } = useParams();
  const id = Number(caseId);
  const navigate = useNavigate();
  const { begin } = useRequest();
  const [result, setResult] = useState<{ case: Dossier; matches: Match[] }>();
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [downloaded, setDownloaded] = useState(false);
  const token = app.session?.token;
  const expire = app.expire;

  useEffect(() => {
    setResult(undefined); setError(''); setExporting(false); setDownloaded(false);
    if (!token || !Number.isSafeInteger(id) || id <= 0) return;
    const controller = new AbortController();
    api.case(id, token, controller.signal).then(data => {
      if (!controller.signal.aborted) setResult(data);
    }).catch(err => {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) expire();
      else setError(explain(err));
    });
    return () => controller.abort();
  }, [id, token, expire]);

  async function download() {
    if (!token || exporting) return;
    const signal = begin(); setExporting(true); setError(''); setDownloaded(false);
    try {
      const pdf = await api.pdf(id, token, signal);
      if (signal.aborted) return;
      downloadBlob(pdf, 'dossier-' + id + '.pdf');
      setDownloaded(true);
    } catch (err) {
      if (signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) app.expire();
      else setError(explain(err));
    } finally { if (!signal.aborted) setExporting(false); }
  }

  const matched = result?.matches[0];
  const valid = Number.isSafeInteger(id) && id > 0;
  const status = matched?.status === 'pending' ? 'En attente' : matched?.status === 'accepted' ? 'Acceptée'
    : matched?.status === 'declined' ? 'Refusée' : matched?.status === 'completed' ? 'Terminée' : 'Statut indisponible';
  return <>
    <PageHeader title={result && token ? 'Demande enregistrée' : 'Fiche du dossier'}>
      {result && token && <p>Dossier {result.case.id} · {status}</p>}
    </PageHeader>
    {!valid ? <Status error>Ce numéro de dossier est invalide.</Status> : !token ? <ReadingColumn className="account-form">
      {app.expired && <Status error>Votre session a expiré.</Status>}
      <p>Connectez-vous pour consulter votre dossier.</p>
      <button className="button" type="button" onClick={() => {
        app.setReturnTo('/dossier/' + id); navigate('/compte/connexion');
      }}>Se connecter</button>
    </ReadingColumn> : !result ? <Status error={!!error}>{error || 'Chargement du dossier…'}</Status> : <WorkspaceGrid>
      <DocumentSheet>
        <h2>Fiche du dossier</h2>
        <section className="case-section"><h3>Question à l’origine du dossier</h3><p className="verbatim">{result.case.original_question}</p></section>
        {result.case.reviewed_draft && <SavedFields review={result.case.reviewed_draft} />}
        {result.case.ai_summary && <section className="case-section"><h3>Résumé de l’analyse</h3><p className="verbatim">{result.case.ai_summary}</p></section>}
        <p>Risque indicatif {risks[result.case.risk_level].toLowerCase()}.</p>
        {result.case.cited_articles.length > 0 && <section className="case-section"><h3>Passages justificatifs</h3>
          {result.case.cited_articles.map((citation, index) => <EvidenceBlock citation={citation} key={index} />)}
        </section>}
      </DocumentSheet>
      <ReadingColumn>
        <h2>Suivi de la demande</h2>
        {matched?.lawyer && <><h3>{matched.lawyer.full_name}</h3><LawyerFacts lawyer={matched.lawyer} /></>}
        <p>{status}</p>
        {matched?.status === 'pending' && <p>La demande attend une prise en charge.</p>}
        <Status error>{error}</Status>
        <Status>{exporting ? 'Préparation de la fiche…' : downloaded ? 'Téléchargement lancé.' : ''}</Status>
        <ActionRow><button className="button" type="button" onClick={() => void download()} disabled={exporting}>Télécharger la fiche PDF</button></ActionRow>
        <Disclaimer>Information juridique générale. Elle ne remplace pas un avis d’avocat.</Disclaimer>
      </ReadingColumn>
    </WorkspaceGrid>}
  </>;
}

