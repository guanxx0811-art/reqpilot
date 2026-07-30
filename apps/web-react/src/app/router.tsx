import { Routes, Route, Navigate } from 'react-router-dom';
import { AppShell } from '@/layouts/AppShell';
import { ProjectCenterPage } from '@/features/projects/pages/ProjectCenterPage';
import { DocumentManagerPage } from '@/features/documents/pages/DocumentManagerPage';
import { MigrationPlaceholder } from '@/pages/MigrationPlaceholder';

export function AppRouter() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/projects" replace />} />
        <Route path="/projects" element={<ProjectCenterPage />} />
        <Route path="/documents" element={<DocumentManagerPage />} />
        <Route path="/ai-assistant" element={<MigrationPlaceholder title="AI 需求助手" />} />
        <Route path="/work-orders" element={<MigrationPlaceholder title="需求工作单" hasBackendSupport />} />
        <Route path="/ai-reviews" element={<MigrationPlaceholder title="AI 评审记录" />} />
        <Route path="/human-reviews" element={<MigrationPlaceholder title="人工审核任务" />} />
        <Route path="/requirements" element={<MigrationPlaceholder title="需求登记表" />} />
        <Route path="/evaluation" element={<MigrationPlaceholder title="评估看板" hasBackendSupport />} />
        <Route path="*" element={<MigrationPlaceholder title="未知页面" />} />
      </Route>
    </Routes>
  );
}
