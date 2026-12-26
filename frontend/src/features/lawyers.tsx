import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, explain, type Lawyer } from '../api';
import { newDraft, specialties, specialtyFilter } from '../model';
import { useApp } from '../state';
import { ActionRow, FormField, PageHeader, ReadingColumn, Status, TextDisclosure, WorkspaceGrid } from '../ui';

export function LawyerFacts({ lawyer }: { lawyer: Lawyer }) {
  return <>
    <p>{lawyer.specialties.join(', ')}</p>
    <p className="muted">{lawyer.city}{lawyer.years_experience != null ? ' · ' + lawyer.years_experience + ' ans d’expérience' : ''}</p>
    {lawyer.is_demo && <p className="profile-note">Profil d’exemple</p>}
  </>;
}

export function Lawyers() {
  const app = useApp();
  const navigate = useNavigate();
  const initial = { specialty: specialtyFilter(app.draft?.specialty), city: app.draft?.city ?? 'Tunis' };
  const [filters, setFilters] = useState(initial);
  const [query, setQuery] = useState(initial);
  const [items, setItems] = useState<Lawyer[]>([]);
  const [selected, setSelected] = useState<Lawyer>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    api.lawyers(query.specialty, query.city, controller.signal).then(result => {
      if (!controller.signal.aborted) { setItems(result.lawyers); setBusy(false); }
    }).catch(err => {
      if (!controller.signal.aborted) { setError(explain(err)); setBusy(false); }
    });
    return () => controller.abort();
  }, [query]);
  function search(next = filters) {
    setBusy(true); setError(''); setSelected(undefined); setItems([]);
    setQuery({ specialty: next.specialty, city: next.city.trim() });
  }
  function choose(lawyer: Lawyer) {
    const draft = app.draft ?? newDraft();
    app.setDraft({ ...draft, lawyer, city: query.city });
    app.setAttempt(undefined); navigate('/dossier');
  }
  const options = filters.specialty && !specialties.includes(filters.specialty)
    ? [...specialties, filters.specialty] : specialties;

  function profile(lawyer: Lawyer) {
    return <li key={lawyer.id} className="lawyer-row">
      <h3>{lawyer.full_name}</h3>
      <LawyerFacts lawyer={lawyer} />
      <ActionRow>
        <button className="text-button" aria-expanded={selected?.id === lawyer.id} aria-controls="lawyer-details"
          type="button" onClick={() => setSelected(selected?.id === lawyer.id ? undefined : lawyer)}>
          {selected?.id === lawyer.id ? 'Masquer le profil' : 'Voir le profil'}
        </button>
        <button className="text-button" type="button" onClick={() => choose(lawyer)}>Demander un rendez-vous</button>
      </ActionRow>
    </li>;
  }

  return <>
    <PageHeader title="Trouver un avocat">{app.draft?.question ? <Link to="/dossier">Retour au dossier</Link>
      : <p>Recherchez un profil par spécialité et par ville.</p>}</PageHeader>
    <WorkspaceGrid>
      <ReadingColumn>
        <form className="filter-form" onSubmit={event => { event.preventDefault(); search(); }}>
          <FormField label="Spécialité">{field => <select {...field} value={filters.specialty}
            onChange={event => setFilters({ ...filters, specialty: event.target.value })}>
            <option value="">Toutes les spécialités</option>{options.map(value => <option key={value}>{value}</option>)}
          </select>}</FormField>
          <FormField label="Ville">{field => <input {...field} placeholder="Toutes les villes" maxLength={100}
            value={filters.city} onChange={event => setFilters({ ...filters, city: event.target.value })} />}</FormField>
          <ActionRow><button type="submit" className="button" disabled={busy}>Rechercher</button></ActionRow>
        </form>
        {query.city && <button type="button" className="text-button expand-city" onClick={() => {
          const wider = { specialty: query.specialty, city: '' };
          setFilters(wider); search(wider);
        }}>Étendre la recherche à toutes les villes</button>}
        <h2>Profils disponibles</h2>
        <Status>{busy ? 'Recherche des avocats…' : ''}</Status>
        <Status error>{error}</Status>
        {!busy && !error && !items.length && <p>Aucun profil ne correspond à ces filtres.</p>}
        <ul className="plain-list">{items.slice(0, 3).map(profile)}</ul>
        {items.length > 3 && <TextDisclosure label="Afficher les autres profils" closeLabel="Masquer les autres profils">
          <ul className="plain-list">{items.slice(3).map(profile)}</ul>
        </TextDisclosure>}
      </ReadingColumn>
      <ReadingColumn>
        <div id="lawyer-details">
          {selected ? <>
            <h2>{selected.full_name}</h2>
            <LawyerFacts lawyer={selected} />
            {selected.address && <p>{selected.address}</p>}
            {selected.hourly_rate_tnd != null && <p>Tarif indicatif&nbsp;: {selected.hourly_rate_tnd} TND par heure</p>}
            <button className="button" type="button" onClick={() => choose(selected)}>Demander un rendez-vous</button>
          </> : <>
            <h2>Préparer la demande</h2>
            <p>Choisissez un profil, puis relisez les éléments du dossier avant d’enregistrer votre demande.</p>
            <p>La demande reste en attente de prise en charge.</p>
          </>}
        </div>
      </ReadingColumn>
    </WorkspaceGrid>
  </>;
}

