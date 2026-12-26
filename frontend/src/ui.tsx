import { useId, useState } from 'react';
import type { ReactNode } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { useEffect, useRef } from 'react';
import type { Citation } from './api';

export function AppShell() {
  const [menu, setMenu] = useState(false);
  const location = useLocation();
  const previous = useRef(location.pathname);
  const menuButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (previous.current !== location.pathname) {
      previous.current = location.pathname;
      const heading = document.querySelector<HTMLElement>('main h1');
      heading?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }, [location.pathname]);
  const close = () => setMenu(false);
  const activeLawyers = location.pathname.startsWith('/dossier');
  return <div className="shell">
    <a className="skip" href="#contenu">Aller au contenu</a>
    <header className="site-header">
      <Link className="wordmark" to="/" onClick={close}>9anounAI</Link>
      <button className="menu-toggle" ref={menuButton} type="button" aria-expanded={menu} aria-controls="navigation"
        onClick={() => setMenu(!menu)}>{menu ? 'Fermer' : 'Menu'}</button>
      <nav id="navigation" className={menu ? 'nav open' : 'nav'} aria-label="Navigation principale"
        onKeyDown={event => {
          if (event.key === 'Escape' && menu) { close(); menuButton.current?.focus(); }
        }}>
        <NavLink to="/" end onClick={close}>Contrats</NavLink>
        <NavLink to="/questions" onClick={close}>Questions</NavLink>
        <NavLink to="/avocats" className={activeLawyers ? 'route-active' : undefined} onClick={close}>Avocats</NavLink>
        <NavLink to="/compte" className="account-nav" onClick={close}>Mon compte</NavLink>
      </nav>
    </header>
    <main id="contenu" tabIndex={-1}><Outlet /></main>
  </div>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  useEffect(() => { document.title = title + ' | 9anounAI'; }, [title]);
  return <header className="page-header">
    <h1 tabIndex={-1}>{title}</h1>
    {children && <div className="context-row">{children}</div>}
  </header>;
}

export function WorkspaceGrid({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={'workspace ' + className}>{children}</div>;
}

export function DocumentSheet({ children, className = '', id }: { children: ReactNode; className?: string; id?: string }) {
  return <section id={id} className={'paper ' + className}>{children}</section>;
}

export function ReadingColumn({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={'reading-column ' + className}>{children}</section>;
}

export function ActionRow({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={'actions ' + className}>{children}</div>;
}

export function TextDisclosure({ label, closeLabel, children, meta, className = '' }:
  { label: string; closeLabel: string; children: ReactNode; meta?: ReactNode; className?: string }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return <div className={'disclosure ' + className}>
    <button type="button" className="text-button" aria-expanded={open} aria-controls={id}
      onClick={() => setOpen(!open)}>{open ? closeLabel : label}</button>
    {meta}
    <div className="disclosure-body" id={id} hidden={!open}>{open && children}</div>
  </div>;
}

export function LegalDate({ date }: { date: string }) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || Number.isNaN(Date.parse(date))) return <>{date}</>;
  return <time dateTime={date}>{new Intl.DateTimeFormat('fr-TN', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(date))}</time>;
}

function sourceUrl(value?: string | null) {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' ? url.href : undefined;
  } catch { return undefined; }
}

export function EvidenceBlock({ citation, visible = false }: { citation: Citation; visible?: boolean }) {
  const title = citation.source + ', ' + citation.article_number.replace(/^Article/i, 'article');
  const link = sourceUrl(citation.source_url);
  const validDate = (value?: string | null): value is string => !!value && value !== 'unknown';
  const detail = <>
    {citation.excerpt && <blockquote>{citation.excerpt}</blockquote>}
    <dl className="source-data">
      {citation.instrument && citation.instrument !== citation.source && <><dt>Texte d’origine</dt><dd>{citation.instrument}</dd></>}
      {validDate(citation.publication_date) && <><dt>Publication au JORT</dt><dd><LegalDate date={citation.publication_date} /></dd></>}
      <dt>Entrée en vigueur</dt><dd>{validDate(citation.effective_date)
        ? <LegalDate date={citation.effective_date} /> : 'Date non établie dans le corpus'}</dd>
      {(citation.page || citation.pdf_page) && <><dt>Page</dt><dd>{citation.page ? citation.page + ' du JORT' : citation.pdf_page + ' du PDF'}</dd></>}
      <dt>Relecture juridique</dt><dd>{validDate(citation.review_date) ? <LegalDate date={citation.review_date} /> : 'Non documentée'}</dd>
      {citation.version_status === 'historical' && <><dt>Version</dt><dd>Édition de 2005. Applicabilité actuelle non établie.</dd></>}
      {citation.version_status === 'unknown' && <><dt>Version applicable</dt><dd>À confirmer selon les dates du dossier</dd></>}
    </dl>
    {link && <a href={link} target="_blank" rel="noreferrer">Ouvrir la source officielle</a>}
    {citation.full_text && <TextDisclosure label="Afficher le texte de l’article" closeLabel="Masquer le texte de l’article">
      <p className="verbatim">{citation.full_text}</p>
    </TextDisclosure>}
  </>;
  const date = validDate(citation.instrument_date) ? <p className="evidence-date">Loi du <LegalDate date={citation.instrument_date} /></p>
    : validDate(citation.publication_date) ? <p className="evidence-date">Publication le <LegalDate date={citation.publication_date} /></p> : null;
  return <div className="evidence">
    {visible ? <><h3>{title}</h3>{date}{detail}</>
      : <TextDisclosure label={title} closeLabel="Masquer la source" meta={date}>{detail}</TextDisclosure>}
  </div>;
}

export function Status({ children, error = false }: { children?: ReactNode; error?: boolean }) {
  return children ? <p className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>{children}</p> : null;
}

export function FormField({ label, hint, children }: { label: string; hint?: string;
  children: (field: { id: string; 'aria-describedby'?: string }) => ReactNode }) {
  const id = useId();
  return <div className="field">
    <label htmlFor={id}>{label}</label>
    {hint && <small id={id + '-hint'}>{hint}</small>}
    {children({ id, 'aria-describedby': hint ? id + '-hint' : undefined })}
  </div>;
}

export function Disclaimer({ children }: { children: ReactNode }) {
  return <p className="disclaimer">{children}</p>;
}

