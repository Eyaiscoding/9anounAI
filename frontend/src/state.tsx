import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { api, ApiError, type User } from './api';
import type { ContractState, Draft, Turn } from './model';

type Session = { user: User; token: string; expires: number };

function useWorkspace() {
  const [contract, setContract] = useState<ContractState>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState('');
  const [questionContext, setQuestionContext] = useState<string>();
  const [draft, setDraft] = useState<Draft>();
  const [session, setSession] = useState<Session>();
  const [lastUser, setLastUser] = useState<number>();
  const [expired, setExpired] = useState(false);
  const [returnTo, setReturnTo] = useState<string>();
  const [attempt, setAttempt] = useState<{ key: string; body: string }>();
  const clear = useCallback(() => {
    setContract(undefined); setTurns([]); setQuestion(''); setQuestionContext(undefined);
    setDraft(undefined); setReturnTo(undefined); setAttempt(undefined);
  }, []);
  function logout() {
    clear(); setSession(undefined); setExpired(false); setLastUser(undefined);
  }
  function signIn(next: Session) {
    const differentUser = lastUser !== undefined && lastUser !== next.user.id;
    if (differentUser) clear();
    setSession(next); setLastUser(next.user.id); setExpired(false);
    return differentUser;
  }
  const expire = useCallback(() => { setExpired(true); setSession(undefined); }, []);

  useEffect(() => {
    if (!session) return;
    const timer = window.setTimeout(expire, Math.max(0, session.expires - Date.now()));
    const controller = new AbortController();
    void api.me(session.token, controller.signal).catch(error => {
      if (error instanceof ApiError && error.status === 401) expire();
    });
    return () => { clearTimeout(timer); controller.abort(); };
  }, [session, expire]);

  return { contract, setContract, turns, setTurns, question, setQuestion, questionContext, setQuestionContext,
    draft, setDraft, returnTo, setReturnTo, session, signIn, logout, expired, expire, attempt, setAttempt };
}

const Context = createContext<ReturnType<typeof useWorkspace> | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  return <Context.Provider value={useWorkspace()}>{children}</Context.Provider>;
}

export function useApp() {
  const context = useContext(Context);
  if (!context) throw new Error('WorkspaceProvider requis');
  return context;
}

export function useRequest() {
  const current = useRef<AbortController>(null);
  const cancel = useCallback(() => { current.current?.abort(); current.current = null; }, []);
  useEffect(() => cancel, [cancel]);
  const begin = () => { cancel(); const next = new AbortController(); current.current = next; return next.signal; };
  return { begin, cancel };
}

