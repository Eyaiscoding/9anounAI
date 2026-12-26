import { useRef, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, explain, type Clause, type Contract } from '../api';
import { alignedSpan, downloadBlob, newDraft, risks, severity } from '../model';
import { useApp, useRequest } from '../state';
import { ActionRow, Disclaimer, DocumentSheet, EvidenceBlock, PageHeader, ReadingColumn, Status, TextDisclosure, WorkspaceGrid } from '../ui';

const maxSize = 10 * 1024 * 1024;
const fileSize = (size: number) => Intl.NumberFormat('fr', { maximumFractionDigits: 1 }).format(size / 1024) + ' Kio';

export function Contracts() {
  const app = useApp();
  const navigate = useNavigate();
  const { begin, cancel } = useRequest();
  const [file, setFile] = useState<File>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [exampleBusy, setExampleBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function select(next?: File) {
    cancel();
    setBusy(false); setExampleBusy(false); setError('');
    app.setContract(undefined);
    app.setQuestionContext(undefined);
    setFile(undefined);
    if (!next) return;
    if (!/\.pdf$/i.test(next.name) || (next.type && next.type !== 'application/pdf')) {
      setError('Choisissez un fichier PDF.');
    } else if (!next.size) {
      setError('Ce fichier PDF est vide.');
    } else if (next.size > maxSize) {
      setError('Le fichier dépasse la limite de 10 Mio.');
    } else {
      setFile(next);
    }
  }

  async function example() {
    const signal = begin();
    setError(''); setExampleBusy(true);
    try {
      const response = await fetch(import.meta.env.BASE_URL + 'Contrat_exemple.pdf', { signal });
      if (!response.ok) throw new Error('PDF absent');
      const blob = await response.blob();
      if (!signal.aborted) select(new File([blob], 'Contrat_exemple.pdf', { type: 'application/pdf' }));
    } catch {
      if (!signal.aborted) setError('Le contrat d’exemple est temporairement indisponible.');
    } finally { if (!signal.aborted) setExampleBusy(false); }
  }

  async function analyze() {
    if (!file || busy) return;
    const signal = begin();
    setBusy(true); setError('');
    try {
      if (await file.slice(0, 5).text() !== '%PDF-') {
        if (!signal.aborted) setError('Ce fichier ne contient pas un PDF lisible.');
        return;
      }
      const analysis = await api.contract(file, signal);
      if (!signal.aborted) {
        app.setContract({ file, analysis });
        requestAnimationFrame(() => document.querySelector<HTMLElement>('.page-header h1')?.focus());
      }
    } catch (err) { if (!signal.aborted) setError(explain(err)); }
    finally { if (!signal.aborted) setBusy(false); }
  }

  if (app.contract) {
    return <ContractResult file={app.contract.file} data={app.contract.analysis}
      replace={() => { select(); requestAnimationFrame(() => input.current?.focus()); }}
      ask={clause => {
        const cdd = app.contract?.analysis.pages.some(page => /\\bCDD\\b|à durée déterminée/i.test(page.text));
        app.setQuestion(cdd
          ? 'Cette clause est-elle compatible avec un contrat à durée déterminée en Tunisie ?'
          : 'Que signifie cette clause pour mon contrat de travail ?');
        app.setQuestionContext(clause.clause_text);
        navigate('/questions');
      }}
      lawyer={clause => {
        app.setDraft(newDraft(undefined, clause?.clause_text, 'Droit du Travail'));
        navigate('/avocats');
      }} />;
  }

  return <>
    <PageHeader title="Vérifier un contrat de travail"><p>Sélectionnez un contrat de travail en PDF.</p></PageHeader>
    <WorkspaceGrid>
      <DocumentSheet>
        <section className="file-selection" onDragOver={event => event.preventDefault()} onDrop={event => {
          event.preventDefault(); select(event.dataTransfer.files[0]);
        }} aria-label="Sélection du PDF">
          <h2>Contrat à examiner</h2>
          <input ref={input} id="contract-file" type="file" accept=".pdf,application/pdf" className="visually-hidden file-input"
            aria-label="Choisir un PDF" aria-describedby={error ? 'file-error' : undefined}
            onChange={event => { select(event.currentTarget.files?.[0]); event.currentTarget.value = ''; }} />
          {file && <p className="filename"><strong>{file.name}</strong><span>{fileSize(file.size)}</span></p>}
          <ActionRow className="file-actions">
            <label className="button secondary" htmlFor="contract-file">{file ? 'Remplacer le PDF' : 'Choisir un PDF'}</label>
            {file && <button type="button" className="text-button" onClick={() => select()}>Retirer le fichier</button>}
          </ActionRow>
          <p className="muted compact">Vous pouvez aussi déposer le PDF ici.</p>
          <button className="text-button" type="button" onClick={example} disabled={busy || exampleBusy}>
            Utiliser le contrat d’exemple
          </button>
        </section>
        <div id="file-error"><Status error>{error}</Status></div>
        <Status>{exampleBusy ? 'Chargement de l’exemple…' : busy ? 'Lecture du contrat et vérification des sources en cours…' : ''}</Status>
        <ActionRow>
          <button className="button" type="button" onClick={analyze} disabled={!file || busy || exampleBusy}>Analyser le contrat</button>
          {busy && <button className="text-button" type="button" onClick={() => { cancel(); setBusy(false); }}>Arrêter l’attente</button>}
        </ActionRow>
      </DocumentSheet>
      <ReadingColumn>
        <h2>Le traitement du PDF</h2>
        <p>Le fichier est envoyé au serveur pour en extraire le texte et analyser les clauses. Le PDF et le texte extrait ne sont pas enregistrés par cette analyse.</p>
        <p>Format PDF, jusqu’à 10 Mio. Préférez un document dont le texte peut être sélectionné.</p>
        <Disclaimer>Information juridique générale. Elle ne remplace pas un avis d’avocat.</Disclaimer>
      </ReadingColumn>
    </WorkspaceGrid>
  </>;
}

function ContractResult({ file, data, replace, ask, lawyer }: {
  file: File; data: Contract; replace: () => void; ask: (clause: Clause) => void; lawyer: (clause?: Clause) => void;
}) {
  const [selection, setSelection] = useState(0);
  const [showDocument, setShowDocument] = useState(false);
  const finding = data.flagged_clauses[selection];
  const paperRef = useRef<HTMLDivElement>(null);
  const findingRef = useRef<HTMLHeadingElement>(null);
  const viewRef = useRef<HTMLButtonElement>(null);
  const readingPosition = useRef(0);
  const matched = finding && data.pages.some(page => page.page === finding.page && alignedSpan(finding, page.text));
  const title = (clause: Clause) => clause.title || (clause.label ? 'Clause de l’' + clause.label.toLowerCase() : 'Clause à vérifier');

  function jumpToDocument(index = selection) {
    if (!showDocument) readingPosition.current = window.scrollY;
    setSelection(index); setShowDocument(true);
    requestAnimationFrame(() => {
      const location = document.getElementById('passage-' + index) ?? paperRef.current;
      location?.focus({ preventScroll: true });
      location?.scrollIntoView({ block: 'nearest' });
    });
  }
  return <>
    <PageHeader title="Analyse du contrat">
      <p className="filename result-filename">{file.name}</p>
      <button type="button" className="text-button replace" onClick={replace}>Remplacer<span className="visually-hidden"> le contrat</span></button>
    </PageHeader>
    <WorkspaceGrid className="contract-result">
      <div ref={paperRef} tabIndex={-1} className={'contract-document' + (showDocument || !finding ? ' document-visible' : '')} id="document-original">
        <DocumentSheet className="contract-paper">
          {finding && <button className="text-button document-return" type="button" onClick={() => {
            setShowDocument(false);
            requestAnimationFrame(() => { viewRef.current?.focus({ preventScroll: true }); window.scrollTo(0, readingPosition.current); });
          }}>Retour à la clause</button>}
          {data.pages.length ? data.pages.map((page, index) => <OriginalPage key={page.page} page={page}
            first={index === 0} findings={data.flagged_clauses} selected={selection} onSelect={number => {
              setSelection(number);
              requestAnimationFrame(() => { findingRef.current?.focus({ preventScroll: true }); findingRef.current?.scrollIntoView({ block: 'nearest' }); });
            }} />) : <><h2>Document original</h2><p>Le texte du PDF n’est pas disponible dans cette réponse.</p></>}
        </DocumentSheet>
      </div>
      <ReadingColumn className="findings-panel">
        {finding ? <>
          <p className="eyebrow desktop-only">Clause à vérifier</p>
          <p className="eyebrow phone-only">{finding.label ? finding.label + ' du contrat' : 'Clause à vérifier'}</p>
          <h2 ref={findingRef} tabIndex={-1} className="finding-title">{title(finding)}</h2>
          <blockquote className={'selected-quote ' + (matched ? 'phone-only' : '')}>{finding.clause_text}</blockquote>
          {matched && <button className="text-button view-passage phone-only" ref={viewRef} type="button"
            aria-expanded={showDocument} aria-controls="document-original" onClick={() => jumpToDocument()}>Voir dans le contrat</button>}
          {!matched && <>
            <p className="muted">Extrait séparé. Position dans le contrat indisponible.</p>
            {data.pages.length > 0 && <button className="text-button phone-only" ref={viewRef} type="button"
              aria-expanded={showDocument} aria-controls="document-original"
              onClick={() => jumpToDocument()}>Afficher le contrat complet</button>}
          </>}
          {data.review_status === 'incomplete' && <Status error>
            Analyse incomplète. {data.unreviewed_count ?? 0} passage(s) restent à examiner.
          </Status>}
          <p className="finding-explanation">{finding.explanation}</p>
          <div className="finding-evidence">
            {finding.evidence.length ? finding.evidence.map((citation, index) =>
              <EvidenceBlock key={citation.source_id ?? index} citation={citation} />)
              : <p className="muted">Passage justificatif indisponible{finding.cited_article ? ' pour ' + finding.cited_article : ''}.</p>}
          </div>
          <ActionRow className="finding-actions">
            <button className="button" type="button" onClick={() => ask(finding)}>Poser une question<span className="visually-hidden"> sur cette clause</span></button>
            <button className="text-button" type="button" onClick={() => lawyer(finding)}>Trouver un avocat</button>
          </ActionRow>
          <div className="finding-details">
            <p><strong>{severity[finding.severity]}</strong> · Risque du contrat {risks[data.overall_risk].toLowerCase()}</p>
            {finding.verification_method === 'statutory_check' && <p>Vérification directe du passage au regard de l’article cité.</p>}
            <Disclaimer>{data.disclaimer}</Disclaimer>
            <button type="button" className="text-button" onClick={() => downloadBlob(file, file.name)}>Télécharger le PDF original</button>
            {finding.suggested_revision && <TextDisclosure label="Lire la proposition de modification" closeLabel="Masquer la proposition de modification">
              <p className="verbatim">{finding.suggested_revision}</p><p className="muted">Proposition à faire vérifier.</p>
            </TextDisclosure>}
            {data.flagged_clauses.length > 1 && <TextDisclosure label="Voir les autres clauses" closeLabel="Masquer les autres clauses">
              <ul className="plain-list">{data.flagged_clauses.map((clause, index) => <li key={clause.clause_id ?? index}>
                <button type="button" className="text-button" aria-current={selection === index ? 'true' : undefined} onClick={() => {
                  setSelection(index); findingRef.current?.focus();
                }}>{title(clause)} · {severity[clause.severity]}</button>
                {data.pages.some(page => page.page === clause.page && alignedSpan(clause, page.text)) &&
                  <button type="button" className="text-button" onClick={() => jumpToDocument(index)}>Voir le passage</button>}
              </li>)}</ul>
            </TextDisclosure>}
          </div>
        </> : <>
          <h2>{data.review_status === 'incomplete' ? 'Analyse incomplète' : 'Résultat de la lecture'}</h2>
          {data.review_status === 'incomplete' && <Status error>Certains passages restent à examiner. Réessayez ou demandez une relecture professionnelle.</Status>}
          <p>{data.summary} Une relecture peut rester nécessaire.</p>
          <p>Risque indicatif {risks[data.overall_risk].toLowerCase()}.</p>
          <Disclaimer>{data.disclaimer}</Disclaimer>
          <ActionRow>
            <button className="text-button" type="button" onClick={() => lawyer()}>Trouver un avocat</button>
            <button type="button" className="text-button" onClick={() => downloadBlob(file, file.name)}>Télécharger le PDF original</button>
          </ActionRow>
        </>}
      </ReadingColumn>
    </WorkspaceGrid>
  </>;
}

function OriginalPage({ page, first, findings, selected, onSelect }: {
  page: Contract['pages'][number]; first: boolean; findings: Clause[]; selected: number; onSelect: (i: number) => void;
}) {
  const headings = [...page.text.matchAll(/^[ \t]*(?:article|art\.|clause)\s+\d+[^\n]*/gim)];
  const sections: { title?: string; start: number; end: number }[] = [];
  const introduction = page.text.slice(0, headings[0]?.index ?? page.text.length);
  const firstLineEnd = introduction.indexOf('\n');
  const title = first && introduction.trim() ? introduction.slice(0, firstLineEnd < 0 ? undefined : firstLineEnd).trim() : undefined;
  const titleEnd = title ? (firstLineEnd < 0 ? introduction.length : firstLineEnd) : 0;
  if (titleEnd < introduction.length) sections.push({ start: titleEnd, end: introduction.length });
  headings.forEach((heading, i) => {
    const next = headings[i + 1]?.index ?? page.text.length;
    const offset = heading.index ?? 0;
    const containsFinding = findings.some(f => f.page === page.page && f.start === offset);
    sections.push({ title: containsFinding ? undefined : heading[0], start: offset + (containsFinding ? 0 : heading[0].length), end: next });
  });
  const spans = findings.flatMap((clause, index) => {
    const range = clause.page === page.page && alignedSpan(clause, page.text);
    return range ? [{ start: range[0], end: range[1], index }] : [];
  }).sort((a, b) => a.start - b.start);
  function passage(start: number, end: number) {
    const nodes: ReactNode[] = [];
    let cursor = start;
    for (const span of spans) {
      if (span.start < cursor || span.end > end) continue;
      const preceding = page.text.slice(cursor, span.start);
      nodes.push(preceding, <button type="button" className={'passage' + (span.index === selected ? ' selected' : '')}
        key={span.index} id={'passage-' + span.index} aria-pressed={span.index === selected}
        onClick={() => onSelect(span.index)}>{page.text.slice(span.start, span.end)}</button>);
      cursor = span.end;
    }
    nodes.push(page.text.slice(cursor, end));
    if (typeof nodes[0] === 'string') nodes[0] = nodes[0].trimStart();
    const last = nodes.length - 1;
    if (typeof nodes[last] === 'string') nodes[last] = (nodes[last] as string).trimEnd();
    return nodes;
  }
  return <section className="original-page" aria-label={'Page ' + page.page}>
    {title ? <h2>{title}</h2> : <h2 className="paper-page-title">Page {page.page}</h2>}
    {!page.text && <p>Le texte de cette page n’a pas pu être extrait.</p>}
    {sections.map(section => <section className="document-article" key={section.start}>
      {section.title && <h3>{section.title}</h3>}
      {page.text.slice(section.start, section.end).trim() && <div className="original-text">{passage(section.start, section.end)}</div>}
    </section>)}
  </section>;
}

