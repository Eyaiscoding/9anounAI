import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, explain } from '../api';
import { useApp, useRequest } from '../state';
import { ActionRow, FormField, PageHeader, ReadingColumn, Status } from '../ui';

export function SignIn({ kind }: { kind: 'login' | 'signup' }) {
  const signup = kind === 'signup';
  const app = useApp();
  const navigate = useNavigate();
  const { begin } = useRequest();
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  return <div className="auth-layout">
    <PageHeader title={signup ? 'Créer un compte' : 'Se connecter'}>
      {app.returnTo ? <p>Connectez-vous pour reprendre votre dossier.</p> : <Link to="/compte">Retour à mon compte</Link>}
    </PageHeader>
    <ReadingColumn className="account-form">
      {app.expired && <Status error>Votre session a expiré. Reconnectez-vous avec le même compte pour retrouver votre brouillon.</Status>}
      <form onSubmit={async event => {
        event.preventDefault(); if (busy) return;
        const values = new FormData(event.currentTarget);
        const signal = begin(); setBusy(true); setError('');
        const password = String(values.get('password') ?? '');
        if (new TextEncoder().encode(password).length > 72) {
          setError('Le mot de passe est trop long.'); setBusy(false); return;
        }
        try {
          const auth = await api.auth(kind, { email: String(values.get('email')), password,
            full_name: signup ? String(values.get('full_name')).trim() : undefined }, signal);
          if (signal.aborted) return;
          const changed = app.signIn({ user: auth.user, token: auth.access_token, expires: Date.now() + auth.expires_in * 1000 });
          navigate(changed ? '/compte' : app.returnTo ?? '/compte', { replace: true });
          app.setReturnTo(undefined);
        } catch (err) { if (!signal.aborted) setError(explain(err)); }
        finally { if (!signal.aborted) setBusy(false); }
      }}>
        {signup && <FormField label="Nom complet">{field => <input {...field} name="full_name" autoComplete="name"
          required minLength={2} maxLength={200} />}</FormField>}
        <FormField label="Adresse e-mail">{field => <input {...field} name="email" type="email" autoComplete="email" required maxLength={200} />}</FormField>
        <FormField label="Mot de passe" hint={signup ? 'Au moins 8 caractères.' : undefined}>{field =>
          <div className="password-field"><input {...field} name="password" type={show ? 'text' : 'password'}
            autoComplete={signup ? 'new-password' : 'current-password'} required minLength={signup ? 8 : undefined} maxLength={72} />
          <button type="button" className="text-button" aria-controls={field.id} aria-pressed={show} onClick={() => setShow(!show)}>
            {show ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
          </button></div>}</FormField>
        <Status error>{error}</Status>
        <Status>{busy ? 'Connexion en cours…' : ''}</Status>
        <ActionRow>
          <button className="button" type="submit" disabled={busy}>{signup ? 'Créer mon compte' : 'Me connecter'}</button>
          <Link to={signup ? '/compte/connexion' : '/compte/inscription'}>{signup ? 'J’ai déjà un compte' : 'Créer un compte'}</Link>
        </ActionRow>
      </form>
    </ReadingColumn>
  </div>;
}

export function Account() {
  const { session, expired, logout } = useApp();
  return <>
    <PageHeader title="Mon compte" />
    <ReadingColumn className="account-form">
      {session ? <>
        <h2>{session.user.full_name}</h2>
        <p>{session.user.email}</p>
        <ActionRow><button className="button" type="button" onClick={logout}>Me déconnecter</button></ActionRow>
      </> : <>
        {expired && <Status error>Votre session a expiré. Reconnectez-vous pour reprendre votre dossier.</Status>}
        <ActionRow><Link className="button" to="/compte/connexion">Se connecter</Link><Link to="/compte/inscription">Créer un compte</Link></ActionRow>
      </>}
    </ReadingColumn>
  </>;
}

