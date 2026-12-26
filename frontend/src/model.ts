import type { Chat, Clause, Contract, Lawyer, Review } from './api';

export const founder = 'En 2026, puis-je recruter un développeur en CDD uniquement pour le tester sur un poste permanent en Tunisie ?';
export const employee = 'Mon employeur a rompu mon CDD pendant la période d’essai. Je conteste cette rupture. Quels documents dois-je préparer pour un avocat ?';
export const risks = { low: 'Faible', medium: 'Modéré', high: 'Élevé' };
export const severity = { green: 'Information', yellow: 'À vérifier', red: 'Risque important' };
export const specialties = ['Droit du Travail', 'Droit Social', 'Droit des Affaires', 'Droit Fiscal',
  'Droit Pénal', 'Droit Civil', 'Droit de la Famille', 'Droit des Sociétés', 'Droit Administratif',
  'Droit des Startups', 'Droit Commercial', 'Droit Bancaire', 'Droit des Chèques', 'Droit Immobilier',
  'Droit de la Propriété', 'Droit Pénal du Travail', 'Droit Douanier', 'Droit de la Propriété Intellectuelle'];

export type Turn = { id: string; question: string; answer: Chat; context?: string };
export type ContractState = { file: File; analysis: Contract };
export type Draft = {
  question: string; review: Review; lawyer?: Lawyer; sources: Chat['citations']; aiSummary?: string;
  specialty?: string; city?: string; analysisRef?: string; sourceExcerpt?: string; includeAiSummary?: boolean;
};

export function newDraft(turn?: Turn, sourceExcerpt?: string, specialty?: string): Draft {
  const dispute = /rupture|rompu|licencie|licencié/i.test(turn?.question ?? "");
  return {
    question: turn?.question ?? '', 
    review: {
      statement: turn?.question ?? '',
      facts: turn?.answer.case_brief?.key_facts.join('\n') ?? '',
      missing_dates: dispute ? 'Date de signature du contrat\nDate et mode de notification de la rupture' : '',
      questions: '', documents: dispute ? 'Contrat et avenants\nNotification de la rupture\nÉchanges avec l’employeur' : '',
    },
    aiSummary: turn?.answer.case_brief?.summary, sources: turn?.answer.citations ?? [],
    analysisRef: turn?.answer.analysis_ref ?? undefined, sourceExcerpt,
    specialty: turn?.answer.recommended_specialty ?? specialty, city: 'Tunis',
  };
}

export function specialtyFilter(specialty?: string) {
  if (!specialty) return '';
  if (/travail|social|emploi/i.test(specialty)) return 'Droit du Travail';
  return specialties.find(s => s.toLowerCase() === specialty.toLowerCase()) ?? specialty;
}

export function alignedSpan(clause: Clause, text: string): [number, number] | undefined {
  if (!Number.isInteger(clause.start) || !Number.isInteger(clause.end)) return;
  const start = clause.start as number;
  const end = clause.end as number;
  const points = Array.from(text);
  if (start < 0 || end <= start || end > points.length || points.slice(start, end).join('') !== clause.clause_text) return;
  return [points.slice(0, start).join('').length, points.slice(0, end).join('').length];
}



export function downloadBlob(data: Blob, name: string) {
  const url = URL.createObjectURL(data);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
