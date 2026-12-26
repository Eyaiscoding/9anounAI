import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, test } from 'vitest';
import { alignedSpan, newDraft } from '../src/model';
import { EvidenceBlock, TextDisclosure } from '../src/ui';

afterEach(cleanup);

describe('workspace components', () => {
  test('retains focus on the control and discloses evidence without icons', () => {
    render(<TextDisclosure label="Afficher" closeLabel="Masquer"><p>Texte complet</p></TextDisclosure>);
    const toggle = screen.getByRole('button', { name: 'Afficher' });
    toggle.focus();
    fireEvent.click(toggle);
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(toggle);
    expect(screen.getByText('Texte complet')).toBeTruthy();
    fireEvent.click(toggle);
    expect(screen.queryByText('Texte complet')).toBeNull();
  });

  test('uses server spans for repeated text and Unicode', () => {
    const clause = { clause_text: 'essai', severity: 'red' as const, explanation: 'Révision', evidence: [],
      start: 8, end: 13 };
    expect(alignedSpan(clause, '𝒜 essai essai')).toEqual([9, 14]);
    expect(alignedSpan({ ...clause, start: 0, end: 5 }, '𝒜 essai essai')).toBeUndefined();
  });

  test('displays date types and suppresses an unsafe link', () => {
    render(<EvidenceBlock visible citation={{
      source: 'Code du travail', article_number: 'Article 6-4', language: 'fr',
      effective_date: 'unknown', instrument_date: '2025-05-21', publication_date: '2025-05-23',
      source_url: 'javascript:alert(1)', excerpt: 'Un passage exact.',
    }} />);
    expect(screen.getByText('Date non établie dans le corpus')).toBeTruthy();
    expect(screen.getByText('Publication au JORT')).toBeTruthy();
    expect(screen.queryByRole('link')).toBeNull();
  });

  test('keeps the contract excerpt out of the saved draft until explicit selection', () => {
    const draft = newDraft(undefined, 'Clause confidentielle');
    expect(draft.sourceExcerpt).toBe('Clause confidentielle');
    expect(draft.review.contract_excerpt).toBeUndefined();
  });
});

