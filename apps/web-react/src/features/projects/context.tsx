import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
} from 'react';
import type { ProjectInfo } from './schemas';
import { fetchProject } from './api';

const STORAGE_KEY = 'reqpilot_current_project_id';

interface ProjectContextValue {
  currentProject: ProjectInfo | null;
  selectProject: (project: ProjectInfo) => void;
  clearProject: () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [currentProject, setCurrentProject] = useState<ProjectInfo | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(() => {
    try {
      return localStorage.getItem(STORAGE_KEY);
    } catch {
      return null;
    }
  });

  // On mount, try to restore from localStorage
  useEffect(() => {
    if (!pendingId) return;

    let cancelled = false;

    fetchProject(pendingId)
      .then((project) => {
        if (cancelled) return;
        setCurrentProject(project);
        setPendingId(null);
      })
      .catch(() => {
        if (cancelled) return;
        // Project no longer exists — clear stale id
        try {
          localStorage.removeItem(STORAGE_KEY);
        } catch {
          /* noop */
        }
        setPendingId(null);
      });

    return () => {
      cancelled = true;
    };
  }, [pendingId]);

  const selectProject = useCallback((project: ProjectInfo) => {
    setCurrentProject(project);
    try {
      localStorage.setItem(STORAGE_KEY, project.id);
    } catch {
      /* noop */
    }
  }, []);

  const clearProject = useCallback(() => {
    setCurrentProject(null);
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* noop */
    }
  }, []);

  return (
    <ProjectContext.Provider value={{ currentProject, selectProject, clearProject }}>
      {children}
    </ProjectContext.Provider>
  );
}

export function useProjectContext(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) {
    throw new Error('useProjectContext must be used within ProjectProvider');
  }
  return ctx;
}
