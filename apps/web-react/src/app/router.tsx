import { Routes, Route, Navigate } from 'react-router-dom';
import { AppShell } from '@/layouts/AppShell';
import { ProjectCenterPage } from '@/features/projects/pages/ProjectCenterPage';
import { DocumentManagerPage } from '@/features/documents/pages/DocumentManagerPage';
import { AIReviewPage } from '@/features/reviews/pages/AIReviewPage';
import { EvaluationDashboardPage } from '@/features/evaluation/pages/EvaluationDashboardPage';
import { WorkOrderListPage } from '@/features/work-orders/pages/WorkOrderListPage';
import { WorkOrderDetailPage } from '@/features/work-orders/pages/WorkOrderDetailPage';
import { HumanReviewTaskPage } from '@/features/work-orders/pages/HumanReviewTaskPage';
import { RequirementRegistryPage } from '@/features/requirements/pages/RequirementRegistryPage';
import { RequirementDetailPage } from '@/features/requirements/pages/RequirementDetailPage';
import { AssistantPage } from '@/features/ai-assistant/pages/AssistantPage';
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
        <Route path="/work-orders" element={<WorkOrderListPage />} />
        <Route path="/work-orders/:workOrderId" element={<WorkOrderDetailPage />} />
        <Route path="/human-reviews" element={<HumanReviewTaskPage />} />
        <Route path="/requirements" element={<RequirementRegistryPage />} />
        <Route path="/requirements/:requirementId" element={<RequirementDetailPage />} />
        <Route path="/ai-assistant" element={<AssistantPage />} />
        <Route path="*" element={<MigrationPlaceholder title="未知页面" />} />
      </Route>
    </Routes>
  );
}
