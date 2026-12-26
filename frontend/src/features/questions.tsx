import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, explain } from '../api';
import { employee, founder, newDraft, risks, type Turn } from '../model';
import { useApp, useRequest } from '../state';
import { ActionRow, Disclaimer, EvidenceBlock, FormField, PageHeader, ReadingColumn, Status, TextDisclosure, WorkspaceGrid } from '../ui';

export function Questions() {
  const app = useApp();
  const navigate = useNavigate();
  const { begin, cancel } = useRequest();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sourceTurn, setSourceTurn] = useState<Turn>();
  const [include, setInclude] = useState(false);
  const questionField = useRef<HTMLTextAreaElement>(null);
  const reply = useRef<HTMLHeadingElement>(null);
  const last = sourceTurn ?? app.turns.at(-1);

  function loadExample(question: string) {
    cancel(); setBusy(false); setError('');
    app.setQuestionContext(undefined); setInclude(false); app.setQuestion(question);
    questionField.current?.focus();
  }

  async function send() {
    const question = app.question.trim();
    if (busy || question.length < 10) return;
    const signal = begin();
    setBusy(true); setError('');
    try {
      const context = include ? app.questionContext : undefined;
      const answer = await api.chat(question, context, signal);
      if (signal.aborted) return;
      const turn = { id: crypto.randomUUID(), question, answer, context };
      app.setTurns(previous => [...previous, turn]); setSourceTurn(turn);
      app.setQuestion(''); setInclude(false); app.setQuestionContext(undefined);
      requestAnimationFrame(() => reply.current?.focus());
    } catch (err) { if (!signal.aborted) setError(explain(err)); }
    finally { if (!signal.aborted) setBusy(false); }
  }

  return <>
    <PageHeader title="Questions juridiques"><p>Posez votre question sur le droit tunisien.</p></PageHeader>
    <WorkspaceGrid className="questions-workspace">
      <ReadingColumn>
        {app.turns.map((turn, index) => <article className="turn" key={turn.id}>
          <h2 className="eyebrow">Votre question</h2>
          <p className="question-text">{turn.question}</p>
          {turn.context && <TextDisclosure label="Lire l’extrait transmis" closeLabel="Masquer l’extrait transmis">
            <p className="verbatim">{turn.context}</p>
          </TextDisclosure>}
          <h3 tabIndex={-1} ref={index === app.turns.length - 1 ? reply : undefined}>Réponse</h3>
          <p className="verbatim">{turn.answer.answer}</p>
          <p className="muted">{turn.answer.classification_available === false
            ? 'Niveau de risque indéterminé' : 'Risque indicatif ' + risks[turn.answer.risk_level].toLowerCase()}</p>
          <Disclaimer>{turn.answer.disclaimer}</Disclaimer>
          {turn.answer.citations.length > 0 && <>
            <TextDisclosure className="phone-only" label="Afficher les sources de cette réponse" closeLabel="Masquer les sources">
              {turn.answer.citations.map((c, i) => <EvidenceBlock key={i} citation={c} visible />)}
            </TextDisclosure>
            <button type="button" className="text-button desktop-only" onClick={() => {
              setSourceTurn(turn);
              requestAnimationFrame(() => document.getElementById('question-sources-title')?.focus());
            }}>Afficher les sources de cette réponse</button>
          </>}
          {(turn.answer.needs_lawyer || turn.answer.risk_level === 'high' || turn.answer.classification_available === false) &&
            <div className="question-escalation">
              <h3>Faire relire ma situation</h3>
              {turn.answer.recommended_specialty && <p>{turn.answer.recommended_specialty}</p>}
              {turn.answer.case_brief && <TextDisclosure label="Lire le résumé proposé" closeLabel="Masquer le résumé proposé">
                <p>{turn.answer.case_brief.summary}</p>
                <ul>{turn.answer.case_brief.key_facts.map((fact, i) => <li key={i}>{fact}</li>)}</ul>
                <p>{turn.answer.case_brief.legal_areas.join(', ')}</p>
              </TextDisclosure>}
              <button type="button" className="button" onClick={() => {
                app.setDraft(newDraft(turn, turn.context)); app.setAttempt(undefined); navigate('/dossier');
              }}>Préparer mon dossier</button>
            </div>}
          <button type="button" className="text-button" onClick={() => {
            app.setQuestion(''); app.setQuestionContext(turn.answer.citations[0]?.excerpt ?? turn.context);
            setInclude(false); questionField.current?.focus();
          }}>Poser une question de suivi</button>
        </article>)}
        <form id="question-form" onSubmit={event => { event.preventDefault(); void send(); }}>
          <FormField label="Votre question" hint={app.turns.length ? 'Pour un suivi, précisez les éléments à reprendre dans votre question.' : undefined}>
            {field => <textarea {...field} ref={questionField} rows={4} minLength={10} maxLength={5000}
              required value={app.question} onChange={event => app.setQuestion(event.target.value)} />}
          </FormField>
          {app.questionContext && <div className="question-context">
            <h2>Extrait proposé</h2>
            <blockquote>{app.questionContext}</blockquote>
            {app.questionContext.length <= 5000 && <label className="check-line"><input type="checkbox" checked={include}
              onChange={event => setInclude(event.target.checked)} />Joindre cet extrait à la question</label>}
            {app.questionContext.length > 5000 && <p>Pour transmettre une partie de cet extrait, copiez les lignes utiles dans la question.</p>}
            <button className="text-button" type="button" onClick={() => { app.setQuestionContext(undefined); setInclude(false); }}>Retirer l’extrait</button>
          </div>}
          <Status error>{error}</Status>
          <Status>{busy ? 'Recherche dans les textes et rédaction de la réponse…' : ''}</Status>
          <ActionRow>
            <button className="button" type="submit" disabled={busy || app.question.trim().length < 10}>Envoyer la question</button>
            {busy && <button className="text-button" type="button" onClick={() => { cancel(); setBusy(false); }}>Arrêter l’attente</button>}
            {(app.question || app.turns.length > 0) && <button className="text-button" type="button" onClick={() => {
              loadExample(''); app.setTurns([]); setSourceTurn(undefined);
            }}>Nouvelle question</button>}
          </ActionRow>
        </form>
      </ReadingColumn>
      <ReadingColumn>
        {last && <section className="desktop-only source-panel">
          <h2 id="question-sources-title" tabIndex={-1}>Sources de la réponse</h2>
          {last.answer.citations.length ? last.answer.citations.map((c, i) => <EvidenceBlock citation={c} key={i} />)
            : <p>La réponse ne contient pas de passage juridique justificatif.</p>}
        </section>}
        <section className="example-questions">
          <h2>Questions d’exemple</h2>
          <ul className="plain-list">
            <li><button type="button" className="text-button" onClick={() => loadExample(founder)}>Recruter en CDD pour un poste permanent</button></li>
            <li><button type="button" className="text-button" onClick={() => loadExample(employee)}>Préparer un dossier après une rupture de CDD</button></li>
          </ul>
        </section>
      </ReadingColumn>
    </WorkspaceGrid>
  </>;
}

