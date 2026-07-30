import { useQuery } from '@tanstack/react-query';
import { fetchEvaluationBaseline } from './api';

export function useEvaluationBaseline() {
  return useQuery({
    queryKey: ['evaluation', 'phase7', 'baseline'],
    queryFn: fetchEvaluationBaseline,
    staleTime: 60_000,
  });
}
