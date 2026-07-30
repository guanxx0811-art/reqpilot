import { Routes, Route, Navigate } from 'react-router-dom';
import { AppShell } from '@/layouts/AppShell';
import { ProjectCenterPage } from '@/features/projects/pages/ProjectCenterPage';
import { DocumentManagerPage } from '@/features/documents/pages/DocumentManagerPage';
import { AIReviewPage } from '@/features/reviews/pages/AIReviewPage';
import { EvaluationDashboardPage } from '@/features/evaluation/pages/EvaluationDashboardPage';
import { MigrationPlaceholder } from '@/pages/MigrationPlaceholder';

export function AppRouter() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/projects" replace />} />
        <Route path="/projects" element={<ProjectCenterPage />} />
        <Route path="/documents" element={<DocumentManagerPage />} />
        <Route path="/ai-reviews" element={<AIReviewPage />} />
        <Route path="/evaluation" element={<EvaluationDashboardPage />} />
        <Route path="/ai-assistant" element={<MigrationPlaceholder title="AI 需求助手" />} />
        <Route path="/work-orders" element={<MigrationPlaceholder title="需求工作单" hasBackendSupport />} />
        <Route path="/human-reviews" element={<MigrationPlaceholder title="人工审核任务" />} />
        <Route path="/requirements" element={<MigrationPlaceholder title="需求登记表" />} />
        <Route path="*" element={<MigrationPlaceholder title="未知页面" />} />
      </Route>
    </Routes>
  );
}
