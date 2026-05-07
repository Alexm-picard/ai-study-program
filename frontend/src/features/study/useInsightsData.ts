import { useEffect, useState } from 'react';
import { api } from '../../lib/api';
import type { DifficultyLevel, GapReport } from '../../types';

/**
 * Fetches the two insights-panel feeds once on mount and exposes them
 * as a tuple. Errors are swallowed: the panel is a best-effort read-out
 * and should never block the main chat flow.
 *
 * Extracted from pages/Study.tsx so the page can stay focused on the
 * chat-session state machine.
 */
export function useInsightsData(): {
  gapReport: GapReport | null;
  difficulty: DifficultyLevel | null;
} {
  const [gapReport, setGapReport] = useState<GapReport | null>(null);
  const [difficulty, setDifficulty] = useState<DifficultyLevel | null>(null);

  useEffect(() => {
    api
      .getGapReport()
      .then(setGapReport)
      .catch(() => {});
    api
      .getDifficultyLevel()
      .then(setDifficulty)
      .catch(() => {});
  }, []);

  return { gapReport, difficulty };
}
