import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom';
import { WorkspaceProvider } from './state';
import { AppShell, PageHeader, ReadingColumn } from './ui';
import { Contracts } from './features/contracts';
import { Questions } from './features/questions';
import { Lawyers } from './features/lawyers';
import { Account, SignIn } from './features/account';
import { CasePage, ReviewPage } from './features/dossier';
import './styles.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter basename="/app"><WorkspaceProvider><Routes>
    <Route element={<AppShell />}>
      <Route index element={<Contracts />} />
      <Route path="questions" element={<Questions />} />
      <Route path="avocats" element={<Lawyers />} />
      <Route path="dossier" element={<ReviewPage />} />
      <Route path="dossier/:caseId" element={<CasePage />} />
      <Route path="compte" element={<Account />} />
      <Route path="compte/connexion" element={<SignIn key="login" kind="login" />} />
      <Route path="compte/inscription" element={<SignIn key="signup" kind="signup" />} />
      <Route path="*" element={<><PageHeader title="Page introuvable" /><ReadingColumn><Link to="/">Revenir aux contrats</Link></ReadingColumn></>} />
    </Route>
  </Routes></WorkspaceProvider></BrowserRouter></StrictMode>,
);

